"""Trace source contours, prove the SVG against ink and restore live Word labels."""

from html import escape
import cv2
import numpy as np
from PIL import Image
import pymupdf as fitz
from proof import render, compare
from segment import S

FONTS = {s: fitz.Font(s) for s in ("helv", "hebo", "tiro", "tibo")}


def isolated(run, runs):
    a, _, b, _ = run["bbox"]
    size = run["size"]
    y = run["y"]
    for other in runs:
        if other is run:
            continue
        c, _, d, _ = other["bbox"]
        overlap = min(b, d) - max(a, c)
        if overlap < 0.3:
            continue
        v = other["y"]
        height = other["size"]
        if min(y + 0.19 * size, v + 0.19 * height) - max(y - 0.8 * size, v - 0.8 * height) > 0.3:
            return False
    face = ("tibo" if run["bold"] else "tiro") if run["serif"] else "hebo" if run["bold"] else "helv"
    expected = FONTS[face].text_length(run["text"], fontsize=size)
    return abs(b - a - expected) < max(1.45, 0.025 * (b - a))


def layer(pixels, threshold, colour, mag=3):
    enlarged = cv2.resize(pixels, None, fx=mag, fy=mag, interpolation=cv2.INTER_LINEAR)
    binary = cv2.threshold(enlarged, threshold, 255, cv2.THRESH_BINARY_INV)[1]
    rings, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    paths = []
    for ring in rings:
        curve = cv2.approxPolyDP(ring, mag * 0.24, True)[:, 0, :]
        if len(curve) < 3:
            continue
        coords = " ".join((f"{int(x) + 1} {int(y) + 1}" for x, y in curve))
        paths.append("M" + coords + "Z")
    if not paths:
        return ""
    return '<path fill="' + colour + '" d="' + "".join(paths) + '"/>'


def paths(a):
    layers = []
    interior = cv2.erode(a, np.ones((4, 4), np.uint8))
    solid = (interior > 26) & (a < 242) & (cv2.absdiff(interior, a) < 9)
    if solid.sum() > 24:
        levels = a[solid]
        if (levels >= 193).sum() > 22:
            layers.append(layer(a, 235, "#dedede"))
        if ((levels >= 128) & (levels < 190)).sum() > 22:
            layers.append(layer(a, 189, "#aaaaaa"))
        elif (levels == 190).sum() > 22:
            layers.append(layer(a, 190, "#bebebe"))
        if ((levels >= 48) & (levels < 128)).sum() > 22:
            layers.append(layer(a, 132, "#666666"))
    layers.append(layer(a, 147 if len(layers) < 2 else 100, "#151515"))
    if not any(layers) and np.min(a) < 240:
        layers.append(layer(a, 223, "#aaaaaa"))
    return "".join(layers)


def label(run, left, top):
    x, y, size = (run["x"] * S - left, run["y"] * S - top, run["size"] * S)
    style = (' font-weight="bold"' if run["bold"] else "") + (' font-style="italic"' if run["italic"] else "")
    font = "Times New Roman" if run.get("serif") else "Arial"
    return f'''<text x="{x * 3:.2f}" y="{y * 3:.2f}" font-size="{size * 3:.2f}" font-family="{font}"{style}>{escape(run["text"])}</text>'''


def make(folder, name, pixels, graphics, runs, x, y):
    h, w = pixels.shape
    title = name
    body = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w / S:.3f}" height="{h / S:.3f}" viewBox="0 0 {w * 3} {h * 3}"><title>{escape(title)}</title>'
    art = paths(pixels)
    svg = (body + art + "</svg>").encode()
    drawn = render(svg, w, h)
    prec = compare(pixels, drawn)
    extra = 0
    for threshold in [177, 189, 197, 206]:
        if min(prec) >= 99.5:
            break
        trial = (body + layer(pixels, threshold, "#828282") + art + "</svg>").encode()
        score = compare(pixels, render(trial, w, h))
        if min(score) > min(prec):
            svg = trial
            prec = score
            extra = threshold
    restore_fine = prec[0] < 99
    if restore_fine:

        def fine(original, vector):
            faint = (original < 190) & (cv2.erode(vector, np.ones((3, 3), np.uint8)) >= 190)
            return layer(np.where(faint, 0, 255).astype("uint8"), 193, "#909090")

        trial = (svg.decode().split("</svg>")[0] + fine(pixels, render(svg, w, h)) + "</svg>").encode()
        score = compare(pixels, render(trial, w, h))
        if min(score) > min(prec):
            svg = trial
            prec = score
    if b"<path" not in svg:
        raise ValueError(f"No vectors for {name}")
    original = folder / "original-diagrams" / f"{name}.png"
    Image.fromarray(pixels).save(original, compress_level=2)
    (folder / "diagrams" / f"{name}.svg").write_bytes(svg)
    word = svg
    count = 0
    if runs:
        residual = pixels.copy()
        boxes = []
        for r in runs:
            if r.get("complex") or not r["text"].strip() or (not isolated(r, runs)):
                continue
            if len(r["text"]) > 23:
                continue
            a, b, c, d = r["bbox"]
            xa = max(0, round(a * S) - x - 1)
            xb = min(w, round(c * S) - x + 1)
            ya = max(0, round((r["y"] - 0.83 * r["size"]) * S) - y - 1)
            yb = min(h, round((r["y"] + 0.23 * r["size"]) * S) - y + 1)
            if xa >= xb or ya >= yb:
                continue
            if c * S - x > w + 1:
                continue
            old = pixels[ya:yb, xa:xb]
            bg = graphics[ya:yb, xa:xb]
            change = cv2.absdiff(old, bg) > 75
            if len(r["text"]) > 2:
                active = np.flatnonzero(change.any(axis=0))
                if not active.size or np.max(np.diff(active), initial=0) > 0.78 * r["size"] * S:
                    continue
            if change.sum() < max(6, len(r["text"]) * 3):
                continue
            if np.mean(bg < 170) > 0.045:
                continue
            if any(
                (
                    min(xb, XB) - max(xa, XA) > 3 and min(yb, YB) - max(ya, YA) > 3
                    for XA, YA, XB, YB, _ in boxes
                )
            ):
                continue
            if len(r["text"]) > 1 and r["size"] < 8.5:
                continue
            boxes.append((xa, ya, xb, yb, r))
        if boxes:
            texts = []
            for xa, ya, xb, yb, r in boxes:
                residual[ya:yb, xa:xb] = graphics[ya:yb, xa:xb]
                texts.append(label(r, x, y))
            count = len(texts)
            under = layer(residual, extra, "#828282") if extra > 0 else ""
            shapes = body + under + paths(residual)
            if restore_fine:
                shapes += fine(residual, render((shapes + "</svg>").encode(), w, h))
            word = (shapes + "".join(texts) + "</svg>").encode()
    (folder / "word-art" / f"{name}.svg").write_bytes(word)
    return dict(
        svg=f"diagrams/{name}.svg",
        word=f"word-art/{name}.svg",
        width=round(w / S, 2),
        height=round(h / S, 2),
        coverage=prec,
        textboxes=count,
    )
