"""Find separately editable strokes in the image layer of a 216 dpi crop."""

import cv2
import numpy as np


def _colour(level):
    # DeviceGray rounds light RGB greys down when printing.
    shade = int(np.ceil(255 - level))
    if 128 <= shade < 255:
        shade += 1
    return f"{shade:02X}" * 3


def _bands(ink, gap):
    # A long opening keeps crossings while the perpendicular one removes fills.
    closed = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, gap + 1), "uint8"))
    length = 45 if gap == 2 else 87
    strokes = cv2.morphologyEx(closed, cv2.MORPH_OPEN, np.ones((1, length), "uint8"))
    strokes = cv2.morphologyEx(strokes, cv2.MORPH_TOPHAT, np.ones((13, 1), "uint8"))
    mask = cv2.compare(strokes, 27 if gap == 2 else 76, cv2.CMP_GT)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    for x, y, w, h, area in stats[1:].tolist():
        if w < length or h > 11 or w < h * 8 or area < w * 0.85:
            continue
        profile = np.median(strokes[y : y + h, x : x + w], axis=1)
        peak = float(profile.max())
        if peak < 28:
            continue
        weight = float(profile.sum())
        centre = float(y + 0.5 + profile @ np.arange(h) / weight)
        width = weight / peak
        row = ink[y : y + h, x : x + w].max(axis=0)
        if gap == 2:
            centre_row = ink[min(ink.shape[0] - 1, int(centre)), x : x + w]
            if np.mean(centre_row >= peak * 0.52) < 0.96:
                continue
            full = np.flatnonzero(row > max(20, peak * 0.4))
            if len(full) < w * 0.95:
                continue
            if width > 5:
                # A plotted plateau may sit directly on a thinner rule.
                dark = (ink[y : y + h, x : x + w] > peak * 0.48).sum(axis=0)
                if np.mean(dark < width * 0.68) > 0.02:
                    changes = np.diff(np.r_[0, dark >= width * 0.68, 0])
                    first, last = np.flatnonzero(changes > 0), np.flatnonzero(changes < 0)
                    for lo, hi in zip(first, last):
                        if hi - lo >= length:
                            yield x + int(lo), x + int(hi), centre, width, peak, None
                    continue
            yield x + int(full[0]), x + int(full[-1]) + 1, centre, width, peak, None
        else:
            marks = np.diff(np.r_[0, row > 0.5 * peak, 0])
            starts, ends = np.flatnonzero(marks > 0), np.flatnonzero(marks < 0)
            if not 4 <= len(starts) <= w / 5:
                continue
            step = (starts[-1] - starts[0]) / (len(starts) - 1)
            on = float(np.median(ends - starts))
            if on < 2 or step - on < 2 or on > 4 * (step - on):
                continue
            if np.max(abs(starts - starts[0] - np.arange(len(starts)) * step)) > 1.3:
                continue
            if np.max(abs(ends - starts - on)) > 2:
                continue
            yield (
                x + int(starts[0]),
                x + int(ends[-1]),
                centre,
                width,
                peak,
                [round(on, 2), round(float(step - on), 3)],
            )


def _straight(ink):
    for axis, data in [("horizontal", ink), ("vertical", ink.T.copy())]:
        for gap in (2, 14):
            for a, b, v, width, level, dash in _bands(data, gap):
                v = round(v, 2)
                points = [a, v, b, v] if axis == "horizontal" else [v, a, v, b]
                obj = dict(type="line", points=points, width=round(width, 2), color=_colour(level))
                if dash:
                    obj["dash"] = dash
                yield obj


def _ellipses(ink):
    contours, _ = cv2.findContours(cv2.compare(ink, 83, cv2.CMP_GT), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    samples = np.linspace(0, np.pi * 2, 96, endpoint=False)
    dx, dy = np.sin(samples)[:, None], np.cos(samples)[:, None]
    radii = np.arange(-10, 10)
    circles = []
    for points in contours:
        x, y, w, h = cv2.boundingRect(points)
        if min(w, h) < 8 or min(w, h) < 0.28 * max(w, h) or len(points) < 8:
            continue
        area = cv2.contourArea(points)
        if abs(area / ((w - 1) * (h - 1)) - np.pi / 4) > 0.13:
            continue
        u, v = x + w / 2, y + h / 2
        a, b = w / 2, h / 2
        r = ((points[:, 0, 0] + 0.5 - u) / (a - 0.5)) ** 2 + ((points[:, 0, 1] + 0.5 - v) / (b - 0.5)) ** 2
        if np.max(np.abs(r - 1)) > max(0.042, 4.6 / min(w, h)):
            continue
        left = max(-10, int(-min(a, b) + 1))
        offsets = radii[radii >= left]
        xx = (u + (a + offsets) * dx).astype("int32")
        yy = (v + (b + offsets) * dy).astype("int32")
        levels = ink[np.clip(yy, 0, len(ink) - 1), np.clip(xx, 0, ink.shape[1] - 1)]
        profile = np.median(levels, axis=0)
        peak = float(profile.max())
        if peak < 88:
            continue
        ratios = np.linspace(0.21, 0.82, 6)
        interior = ink[(v + dy * b * ratios).astype("int32"), (u + dx * a * ratios).astype("int32")]
        solid = float(np.median(interior))
        filled = solid > 65 and np.mean(np.abs(interior - solid) < 36) > 0.92
        border_only = filled and solid < 0.85 * peak
        minimum = 0.5 * (peak + solid) if border_only else max(45, 0.5 * peak)
        mask = profile > minimum
        if not np.any(mask) or mask[-1]:
            continue
        dists = offsets[mask]
        outer = float(dists[-1] + 0.5)
        inner = float(dists[0] - 0.5)
        if filled and not border_only:
            if abs(outer) > 1.8:
                continue
            width = 0
            delta = outer
        elif min(w, h) < 25 or len(dists) > 9 or dists[-1] - dists[0] + 1 != len(dists) or mask[0]:
            continue
        else:
            width = outer - inner
            delta = (outer + inner) / 2
        a += delta
        b += delta
        if min(a, b) < 3 or u < a - 1 or v < b - 1 or u + a > ink.shape[1] + 1 or v + b > ink.shape[0] + 1:
            continue
        if np.mean(levels[:, mask].max(axis=1) > peak * 0.35) < 0.965:
            continue
        if any(max(abs(u - U), abs(v - V), abs(a - A), abs(b - B)) <= 2.5 for U, V, A, B in circles):
            continue
        circles.append((u, v, a, b))
        obj = dict(type="ellipse", box=[u - a, v - b, u + a, v + b], width=width, color=_colour(peak))
        if filled:
            obj["fill"] = _colour(solid)
        yield obj


def _curves(ink, lines):
    # Removing just the grid leaves a plot crossing the same pixels intact.
    image = ink.copy()
    for obj in lines:
        x, y, u, v = obj["points"]
        width = obj["width"] / 2
        level = 255 - int(obj["color"][:2], 16)
        if y == v:
            region = image[max(0, int(y - width - 0.7)) : int(y + width + 1.7), x:u]
        else:
            region = image[y:v, max(0, int(x - width - 0.7)) : int(x + width + 1.7)]
        region[region <= level + 35] = 0
    mask = cv2.compare(image, 88, cv2.CMP_GT)
    if cv2.countNonZero(mask) < 45:
        return
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    for i, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if max(w, h) < 70 or min(w, h) < 5 or area > 11 * max(w, h):
            continue
        yy, xx = np.nonzero(labels[y : y + h, x : x + w] == i)
        vertical = h > w
        row, col, n = (xx, yy, h) if vertical else (yy, xx, w)
        peaks = np.zeros(n, np.uint8)
        levels = image[y + yy, x + xx]
        np.maximum.at(peaks, col, levels)
        density = np.bincount(col, weights=levels)
        mid = np.bincount(col, weights=row * levels) / density
        slope = np.gradient(mid)
        if np.max(abs(slope)) > 8:
            continue
        dist = abs(mid[col] - row) / np.hypot(1, slope[col])
        if np.mean(dist > 5) > 0.03:
            continue
        points = np.stack([np.arange(n), mid], axis=1)
        if vertical:
            points = points[:, ::-1]
        points = (points + [x + 0.5, y + 0.5]).astype(np.float32)
        curve = cv2.approxPolyDP(points, 0.95, False).reshape(-1, 2)
        if len(curve) > n / 6:
            continue
        length = cv2.arcLength(curve, False)
        peak = float(np.median(peaks))
        width = density.sum() / peak / length
        if width < 0.75 or width > 8.5:
            continue
        if np.mean(dist > width * 0.65 + 0.5) > 0.035:
            continue
        attrs = dict(width=round(float(width), 2), color=_colour(peak))
        coords = [[round(float(px), 2), round(float(py), 2)] for px, py in curve]
        if len(curve) == 2:
            yield dict(type="line", points=coords[0] + coords[1], **attrs)
        else:
            yield dict(type="plot", points=coords, **attrs)


def _regular_rows(data):
    signal = cv2.reduce(cv2.compare(data, 20, cv2.CMP_GT), 1, cv2.REDUCE_AVG, dtype=cv2.CV_32F).ravel()
    mask = signal > max(80, np.median(signal) + 32)
    changes = np.diff(np.r_[0, mask, 0])
    starts, ends = np.flatnonzero(changes > 0), np.flatnonzero(changes < 0)
    centres = ((starts + ends) / 2)[ends - starts <= 10]
    if len(centres) < 9:
        return []
    spans = np.diff(centres)
    period = float(np.median(spans))
    if period < 8 or np.mean(abs(spans - period) < 2.2) < 0.55:
        return []
    # Reject the isolated ticks and labels surrounding a regular grid.
    candidates = np.flatnonzero(abs(spans - period) < 2.2)
    a, b = candidates[0], candidates[-1] + 1
    if centres[b] - centres[a] < 0.52 * len(data):
        return []
    aligned = np.unique(np.r_[candidates, candidates + 1])
    return centres[aligned]


def _grid(ink, lines):
    horizontal = _regular_rows(ink)
    if not len(horizontal):
        return
    vertical = _regular_rows(ink.T)
    if not len(vertical):
        return
    for axis, rows, cols, image in [(0, horizontal, vertical, ink), (1, vertical, horizontal, ink.T)]:
        start, end = round(cols[0]), round(cols[-1])
        existing = [o["points"][1 - axis] for o in lines if o["points"][1 - axis] == o["points"][3 - axis]]
        for centre in rows:
            if any(abs(centre - v) < 4 for v in existing):
                continue
            lo, hi = max(0, int(centre) - 4), min(len(image), int(centre) + 5)
            samples = image[lo:hi, start:end]
            profile = np.median(samples, axis=1)
            peak = float(profile.max())
            if peak < 23:
                continue
            weights = np.maximum(0, profile - 0.7 * min(profile[0], profile[-1]))
            width = float(weights.sum() / peak)
            if width < 0.9 or width > 5.5:
                continue
            centre = round(float(lo + 0.5 + np.arange(hi - lo) @ weights / weights.sum()), 2)
            strength = samples.max(axis=0)
            # Downsampling graph paper can turn one stroke into many faint dots.
            # Never bridge a wide gap or draw through a knockout label.
            active = np.flatnonzero(strength > max(8, 0.32 * peak))
            if len(active) < 0.6 * (end - start) or np.diff(np.r_[0, active, end - start]).max() > 7:
                continue
            if peak > 65:
                visible = np.flatnonzero(strength > 65)
                if np.diff(np.r_[0, visible, end - start]).max() > 6:
                    continue
            pts = [start, centre, end, centre] if not axis else [centre, start, centre, end]
            yield dict(type="line", points=pts, width=round(width, 2), color=_colour(peak))


def extract(pixels):
    if not pixels.size or pixels.min() >= 225:
        return []
    ink = cv2.subtract(255, pixels)
    shapes = list(_straight(ink))
    shapes.extend(_grid(ink, shapes.copy()))
    for i, obj in enumerate(shapes, 1):
        x, y, u, v = obj["points"]
        axis = "Horizontal" if y == v else "Vertical"
        obj["name"] = f"{axis} {'guide' if obj.get('dash') else 'line'} {i}"
    for i, obj in enumerate(_curves(ink, shapes.copy()), 1):
        obj["name"] = f"Curve {i}" if obj["type"] == "plot" else f"Sloping line {i}"
        shapes.append(obj)
    for i, obj in enumerate(_ellipses(ink), 1):
        obj["name"] = f"Ellipse {i}"
        shapes.append(obj)
    return shapes
