"""Recover editable components from PDF paths, in the crop's 216 dpi coordinates."""

from collections import defaultdict
from functools import lru_cache
from math import ceil, dist, hypot, sqrt
import re

import cv2
import numpy as np
import pymupdf as fitz


@lru_cache(maxsize=1024)
def _ink(rgb, opacity):
    if not rgb or opacity == 0:
        return
    # Match the same colour transform used to rasterise the source PNG.
    colour = bytes(max(0, min(255, round(255 * c))) for c in rgb)
    sample = fitz.Pixmap(fitz.csRGB, 1, 1, colour, False)
    value = fitz.Pixmap(fitz.csGRAY, sample).samples[0]
    gray = round(255 - (255 - value) * (opacity or 1))
    if 0 <= gray < 246:
        return f"{gray:02x}" * 3


def _coordinates(items, origin):
    ox, oy = origin

    def point(p):
        return [round(p[0] * 3 - ox, 3), round(p[1] * 3 - oy, 3)]

    runs = []
    current = []
    for cmd, *data in items:
        if cmd in ("re", "qu"):
            box = data[0]
            corners = [box.tl, box.tr, box.br, box.bl] if cmd == "re" else [box.ul, box.ur, box.lr, box.ll]
            if cmd == "re" and data[1] < 0:
                corners.reverse()
            runs.append([point(p) for p in corners + [corners[0]]])
            current = []
            continue
        p, *controls, q = map(point, data)
        if not current or current[-1] != p:
            current = [p]
            runs.append(current)
        if cmd == "c":
            b, c = controls
            # The second differences bound the error of linear interpolation.
            curvature = max(
                hypot(a[0] - 2 * m[0] + z[0], a[1] - 2 * m[1] + z[1]) for a, m, z in ((p, b, c), (b, c, q))
            )
            count = max(2, min(256, ceil(sqrt(curvature * 4))))
            for i in range(1, count):
                t = i / count
                u = 1 - t
                current.append(
                    [
                        round(u**3 * p[j] + 3 * u * u * t * b[j] + 3 * u * t * t * c[j] + t**3 * q[j], 3)
                        for j in (0, 1)
                    ]
                )
        if current[-1] != q:
            current.append(q)
    return [run for run in runs if len(run) >= 2]


def _ellipse(items):
    if len(items) != 4 or any(it[0] != "c" for it in items):
        return False
    for _, a, b, c, d in items:
        if abs(a.x - b.x) + abs(c.y - d.y) > 0.05 and abs(a.y - b.y) + abs(c.x - d.x) > 0.05:
            return False
        if min(abs(a.x - d.x), abs(a.y - d.y)) < 0.1:
            return False
    return dist(items[0][1], items[-1][-1]) < 0.05


def _as_line(points, fill):
    a, b, c, d = points[:4]
    if dist(a, b) < dist(b, c):
        a, b, c, d = b, c, d, a
    width = (dist(a, d) + dist(b, c)) / 2
    if not (0.1 < width <= min(14, dist(a, b) / 3)):
        return
    if abs(dist(a, d) - dist(b, c)) > 0.3 or abs(dist(a, b) - dist(d, c)) > 0.3:
        return
    if abs(dist(a, c) - dist(b, d)) > 0.3:
        return
    mid = [round((p[i] + q[i]) / 2, 3) for p, q in ((a, d), (b, c)) for i in range(2)]
    return dict(type="line", points=mid, color=fill, width=round(width, 3))


def _objects(d, origin, rect):
    fill = _ink(d["fill"], d["fill_opacity"])
    stroke = _ink(d["color"], d["stroke_opacity"])
    if not fill and not stroke:
        return
    if stroke and d["fill"] and not fill and d["fill_opacity"]:
        fill = "ffffff"
    style = dict(width=0)
    if stroke:
        style.update(width=round(max(0.25, 3 * d["width"]), 3), color=stroke)
        dash = re.search(r"\[([^]]+)\]", d["dashes"] or "")
        if dash:
            values = [round(float(s) * 3, 3) for s in dash[1].split()]
            if values and sum(values[:2]) > 0:
                style["dash"] = (values * 2)[:2]
    if fill:
        style["fill"] = fill

    items = d["items"]
    if len(items) == 1 and items[0][0] == "re":
        x, y, r, b = rect
        dx, dy = r - x, b - y
        if fill and not stroke and min(dx, dy) <= min(14, max(dx, dy) / 3):
            if min(dx, dy) >= 0.1:
                pts = [x, (y + b) / 2, r, (y + b) / 2] if dx > dy else [(x + r) / 2, y, (x + r) / 2, b]
                yield dict(type="line", points=pts, color=fill, width=round(min(dx, dy), 3))
        elif min(dx, dy) > 0:
            yield dict(type="rect", box=rect, **style)
        return
    if _ellipse(items):
        yield dict(type="ellipse", box=rect, **style)
        return

    parts = _coordinates(items, origin)
    if fill:
        rings = [p[:-1] if p[0] == p[-1] else p for p in parts if len(p) > 2]
        if not rings:
            return
        if not stroke and len(rings) == 1 and len(rings[0]) == 4:
            line = _as_line(rings[0], fill)
            if line:
                yield line
                return
        name = "Freeform"
        if len(rings) in (2, 3) and len(rings[0]) == 4 and all(len(t) == 3 for t in rings[1:]):
            name = "Arrow" if len(rings) == 2 else "Double arrow"
            # Nonzero winding in Word must preserve ink where a tip overlaps its shaft.
            for ring in rings:
                if cv2.contourArea(np.array(ring, np.float32), oriented=True) < 0:
                    ring.reverse()
        if len(rings) == 1 and len(rings[0]) == 3:
            name = "Triangle"
        yield dict(type="path", rings=rings, name=name, **style)
        return
    for points in parts:
        if len(points) == 2:
            a, b = points
            dash = style.get("dash")
            line = style.copy()
            if dash and not dash[0] and dash[1] > 0:
                # Illustrator's zero-length dashes rely on round caps. Word uses flat caps.
                width = style["width"]
                if width >= dash[1]:
                    width = round(dash[1] * 0.785, 3)
                length = dist(a, b)
                dx, dy = ((b[i] - a[i]) * width / (2 * length) for i in range(2))
                a, b = [a[0] - dx, a[1] - dy], [b[0] + dx, b[1] + dy]
                line["dash"] = [width, round(dash[1] - width, 3)]
            yield dict(type="line", points=a + b, **line)
        else:
            if d["closePath"] and points[-1] != points[0]:
                points.append(points[0])
            yield dict(type="plot", points=points, **style)


def _dotted(squares):
    for row in squares.values():
        row.sort(key=lambda obj: obj["box"][0])
        start = 0
        while start < len(row):
            first = row[start]
            x, y, r, b = first["box"]
            end = start + 1
            period = row[end]["box"][0] - x if end < len(row) else 0
            if r - x + 0.3 < period <= 15:
                while end < len(row):
                    a, t, c, u = row[end]["box"]
                    if abs(a - x - period * (end - start)) > 0.75 or abs(c - a - (r - x)) > 0.45:
                        break
                    end += 1
            if end - start >= 5:
                last = row[end - 1]["box"]
                pitch = (last[0] - x) / (end - start - 1)
                yield dict(
                    type="line",
                    points=[x, (y + b) / 2, last[2], (y + b) / 2],
                    width=round(b - y, 3),
                    dash=[round(r - x, 3), round(pitch - (r - x), 4)],
                    color=first["fill"],
                )
            else:
                yield from row[start:end]
            start = end


def _visible(obj, source):
    h, w = source.shape
    kind = obj["type"]
    if kind == "line":
        x, y, a, b = obj["points"]
        if min(x, a, y, b) < 0 or max(x, a) > w or max(y, b) > h:
            inside, p, q = cv2.clipLine(
                (0, 0, 100 * w + 1, 100 * h + 1),
                (round(100 * x), round(100 * y)),
                (round(100 * a), round(100 * b)),
            )
            if not inside:
                return False
            x, y, a, b = obj["points"] = [v / 100 for v in p + q]
        length = hypot(a - x, b - y)
        if length < 0.25:
            return False
        dash = obj.get("dash")
        if dash:
            on, off = dash
            t = np.arange(min(on, length) / 2, length, max(0.1, on + off)) / length
        else:
            t = np.linspace(0, 1, ceil(length) + 1)
        xs = np.clip((x + (a - x) * t).astype(int), 0, w - 1)
        ys = np.clip((y + (b - y) * t).astype(int), 0, h - 1)
        visible = source[ys, xs] < 245
        if visible.all():
            return True
        indices = np.flatnonzero(visible)
        if not len(indices):
            return False
        first, last = indices[0], indices[-1]
        if len(indices) < 0.975 * (last - first + 1):
            return False
        # get_drawings() includes tails hidden by the PDF clipping path.
        begin = max(0, t[first] - on / 2 / length) if dash else t[first]
        end = min(1, t[last] + on / 2 / length) if dash else t[last]
        if (end - begin) * length < min(8, length * 0.75):
            return False
        obj["points"] = [round(float(v), 3) for f in (begin, end) for v in (x + (a - x) * f, y + (b - y) * f)]
        return True

    if kind in ("rect", "ellipse"):
        x, y, a, b = obj["box"]
    else:
        data = obj["rings"] if kind == "path" else [obj["points"]]
        xs, ys = zip(*(p for run in data for p in run))
        x, y, a, b = min(xs), min(ys), max(xs), max(ys)
    if min(x, y) < 0 or a > w or b > h:
        return False
    left, top = int(x), int(y)
    plane = source[top : int(b) + 1, left : int(a) + 1]
    mask = np.zeros_like(plane)
    thick = -1 if obj.get("fill") and obj["fill"] != "ffffff" else 1
    if kind == "rect":
        cv2.rectangle(mask, (0, 0), (plane.shape[1] - 1, plane.shape[0] - 1), 1, thick)
    elif kind == "ellipse":
        cv2.ellipse(mask, (((x + a) / 2 - left, (y + b) / 2 - top), (a - x, b - y), 0), 1, thick)
    else:
        pts = [(np.asarray(run) - (left, top)).astype(np.int32) for run in data]
        if thick < 0:
            cv2.fillPoly(mask, pts, 1)
        elif kind == "plot" and "dash" in obj:
            samples = np.asarray(obj["points"])
            distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(samples, axis=0), axis=1))]
            on, off = obj["dash"]
            steps = np.arange(on / 2, distances[-1], max(0.1, on + off))
            xs, ys = (np.interp(steps, distances, v).astype(int) for v in samples.T)
            return bool(
                len(steps) and np.mean(source[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)] < 245) >= 0.95
            )
        else:
            cv2.polylines(mask, pts, kind == "path", 1, 1)
    ink = plane[mask != 0]
    return ink.size and np.mean(ink < 245) >= 0.975


def extract(drawings, origin, pixels):
    """Return visible Word shapes, leaving raster illustrations to the image pass."""
    h, w = pixels.shape
    x, y = origin
    source = cv2.erode(pixels, np.ones((3, 3), np.uint8))
    result = []
    squares = defaultdict(list)
    seen = set()
    for d in drawings:
        a, b, c, e = d["rect"]
        if a * 3 > x + w or b * 3 > y + h or c * 3 < x or e * 3 < y:
            continue
        box = [round(v * 3 - off, 3) for v, off in zip((a, b, c, e), (x, y, x, y))]
        for obj in _objects(d, origin, box):
            token = repr(obj)
            if token in seen:
                continue
            seen.add(token)
            if obj["type"] == "rect" and not obj["width"] and max(box[2] - box[0], box[3] - box[1]) <= 5:
                squares[round(box[1], 1), round(box[3], 1), obj["fill"]].append(obj)
            elif _visible(obj, source):
                result.append(obj)
    result.extend(o for o in _dotted(squares) if _visible(o, source))
    for i, obj in enumerate(result, 1):
        name = obj.get("name") or ("Dashed line" if "dash" in obj else obj["type"].title())
        obj["name"] = f"{name} {i}"
    return result
