"""Render recovered geometry for comparison with the source before exporting it."""

import math
import cv2
import numpy as np
from proof import compare, render


def dashed_curve(points, dash):
    offsets = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]

    def point(u):
        return " ".join(f"{np.interp(u, offsets, coord):.3f}" for coord in xy)

    xy = np.asarray(points).T
    output = []
    for start in np.arange(0, offsets[-1], max(0.1, sum(dash))):
        end = min(start + dash[0], offsets[-1])
        output.append("M" + point(start))
        lo = np.searchsorted(offsets, start, side="right")
        hi = np.searchsorted(offsets, end)
        output.extend(f"L{x} {y}" for x, y in points[lo:hi])
        output.append("L" + point(end))
    return "".join(output)


def segments(o):
    a, b, c, d = o["points"]
    dash = o.get("dash")
    if not isinstance(dash, list):
        return f"M{a} {b}L{c} {d}"
    n = math.hypot(c - a, d - b)
    if not n:
        return ""

    def at(t):
        return f"{a + (c - a) * t / n:.3f} {b + (d - b) * t / n:.3f}"

    return "".join("M" + at(t) + "L" + at(min(n, t + dash[0])) for t in np.arange(0, n, max(0.1, sum(dash))))


def path(points):
    return "M" + "L".join(f"{x} {y}" for x, y in points)


def element(o):
    t = o["type"]
    stroke = "#" + o.get("color", "111111") if o.get("width", 2) else "none"
    paint = o.get("fill", "none")
    fill = "#" + paint if paint != "none" else "none"
    style = f'fill="{fill}" stroke="{stroke}" stroke-width="{o.get("width", 2)}" stroke-linejoin="round"'
    if t in ("rect", "ellipse"):
        a, b, c, d = o["box"]
        if t == "rect":
            return (
                f'<rect x="{min(a, c)}" y="{min(b, d)}" width="{abs(c - a)}" height="{abs(d - b)}" {style}/>'
            )
        return f'<ellipse cx="{(c + a) / 2}" cy="{(b + d) / 2}" rx="{abs(c - a) / 2}" ry="{abs(d - b) / 2}" {style}/>'
    if t == "path":
        data = "".join(path(r) + "Z" for r in o["rings"])
    elif t == "line":
        data = segments(o)
    elif t == "plot":
        data = dashed_curve(o["points"], o["dash"]) if o.get("dash") else path(o["points"])
    else:
        raise ValueError(t)
    return f'<path d="{data}" {style}/>' if data else ""


def raster(items, w, h):
    if not items:
        return np.full((h, w), 255, "uint8")
    data = "".join(element(o) for o in items)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{data}</svg>'
    )
    return render(svg.encode(), w, h)


def freeforms(plane):
    # One Word object per connected component. Its holes stay in the same path.
    if plane.min() >= 239:
        return []
    out = []
    solid = cv2.erode(plane, np.ones((4, 4), "uint8"))
    gray = plane[(solid > 25) & (plane < 241) & (cv2.subtract(plane, solid) < 10)]
    layers = []
    if (gray >= 191).sum() > 25:
        layers.append((235, "DEDEDE"))
    if ((gray >= 128) & (gray < 191)).sum() > 25:
        layers.append((191, "AAAAAA"))
    if ((gray >= 48) & (gray < 121)).sum() > 25:
        layers.append((120, "666666"))
    layers.append((115 if len(layers) >= 2 else 156, "151515"))
    if plane.min() >= layers[0][0]:
        layers = [(236, "888888")]
    for level, fill in layers:
        # Two samples per source pixel retain thin dotted rules.
        binary = cv2.resize(plane, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR) < level
        rings, tree = cv2.findContours(binary.astype("uint8"), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        if tree is None:
            continue
        tree = tree[0].tolist()

        def contour(i):
            curve = cv2.approxPolyDP(rings[i], 0.73, True)[:, 0, :]
            return ((curve + 0.5) * 0.5).tolist()

        details = []
        for i, (_, __, child, parent) in enumerate(tree):
            if parent != -1:
                continue
            x, y, w, h = cv2.boundingRect(rings[i])
            if max(w, h) < 3:
                continue
            if len(rings) > 500 and max(w, h) < 13 and min(w, h) < 4:
                continue
            outer = contour(i)
            if len(outer) < 3:
                continue
            if fill != "151515" and max(w, h) < 100:
                crop = plane[y // 2 : (y + h + 1) // 2, x // 2 : (x + w + 1) // 2]
                lower = {"DEDEDE": 191, "AAAAAA": 121, "666666": 38}.get(fill, 0)
                if not np.any((crop >= lower) & (crop < level)):
                    continue
            group = [outer]
            while child >= 0:
                inner = contour(child)
                if len(inner) > 2:
                    group.append(inner)
                child = tree[child][0]
            if (max(w, h) < 9 and len(rings) > 12) or (len(rings) > 200 and max(w, h) < 30):
                details.extend(group)
            else:
                out.append(
                    dict(type="path", name="Contour " + str(len(out) + 1), width=0, fill=fill, rings=group)
                )
        if details:
            out.append(
                dict(type="path", name="Fine detail " + str(len(out) + 1), width=0, fill=fill, rings=details)
            )
    return out


def recover(graphics, objects):
    if not objects or len(objects) > 1500:
        return
    height, width = graphics.shape
    painted = raster(objects, width, height)
    if compare(graphics, painted, threshold=230)[1] < 98.5:
        return
    # Preserve symbols, lettering, and any curves the geometry pass could not recover.
    shadow = cv2.erode(painted, np.ones((3, 3), "uint8"))
    residual = np.where((shadow < 245) & (cv2.subtract(shadow, graphics) < 65), 255, graphics)
    details = freeforms(residual)
    if details:
        painted = np.minimum(painted, raster(details, width, height))
    if all(min(compare(graphics, painted, threshold=t)) >= 98.5 for t in (190, 230)):
        return objects + details
