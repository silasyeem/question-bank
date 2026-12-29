"""Separate editable prose from figures within each independent source crop."""

import itertools
import re
import unicodedata

import numpy as np
import pymupdf as fitz

from segment import S, gray
from vectorize import make

SYMBOL = dict(zip("abgdezhqiklmnxoprstufcywDGQLPSFW", "αβγδεζηθικλμνξοπρστυφχψωΔΓΘΛΠΣΦΩ"))
SYMBOL.update(
    {
        "´": "×",
        "°": "°",
        "±": "±",
        "-": "−",
        "£": "≤",
        "³": "≥",
        "¸": "÷",
        "¥": "∞",
        "¹": "≠",
        "®": "→",
        "·": "·",
        "Ö": "√",
        "µ": "∝",
        "×": "⋅",
        "á": "⟨",
        "ñ": "⟩",
        "¼": "…",
        "¬": "←",
        "«": "↔",
        "¢": "′",
        "Ð": "∠",
        "¶": "∂",
        "ò": "∫",
        "²": "″",
    }
)

PUBLIC = str.maketrans(
    "\uf0e6\uf0e7\uf0e8\uf0f6\uf0f7\uf0f8\uf8eb\uf8ec\uf8ed\uf8f6\uf8f7\uf8f8\uf8e7\uf0ec", "⎛⎜⎝⎞⎟⎠⎛⎜⎝⎞⎟⎠─μ"
)
SUP = str.maketrans("0123456789+-−()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾")
SUB = str.maketrans("0123456789+-−()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₍₎")


def clean(text):
    result = []
    for c in text:
        if 0xF020 <= ord(c) <= 0xF0FF:
            k = chr(ord(c) - 0xF000)
            c = SYMBOL.get(k, k if k.isascii() else c)
        if "MATHEMATICAL" in unicodedata.name(c, ""):
            c = unicodedata.normalize("NFKC", c)
        result.append(c)
    return "".join(result).replace("\xa0", " ").replace("\ufffe", "").replace("\u200b", "")


def rowgroups(runs):
    groups = []
    for r in sorted(runs, key=lambda a: (a["y"], a["x"])):
        if not groups or r["y"] - groups[-1][0]["y"] > 5.55:
            groups.append([])
        groups[-1].append(r)
    for row in groups:
        row.sort(key=lambda a: a["x"])
    return groups


def rowparts(row):
    base = max(r["size"] for r in row)
    y = float(np.median([r["y"] for r in row if r["size"] >= base - 0.6]))
    cols = []
    last = None
    for r in row:
        s = re.sub("\\s+", " ", r["text"])
        if not s.strip():
            continue
        marks = ""
        if r["bold"]:
            marks += "b"
        if r["italic"]:
            marks += "i"
        if r["size"] < base * 0.84:
            marks += "^" if r["y"] < y - 1 else "_"
        gap = r["x"] - last["bbox"][2] if last else 0
        if last is None or gap > 8 or (gap > 4 and re.fullmatch("[A-Z][.)]?", last["text"])):
            cols.append(dict(x=round(r["x"], 2), runs=[]))
        elif gap > 1.35 and s[0] not in ",.)]":
            s = " " + s
        cols[-1]["runs"].append([s, marks])
        last = r
    return dict(y=round(y, 2), size=round(base, 2), cols=cols)


def plain(row):

    def display(txt, marks):
        txt = txt.translate(PUBLIC)
        if "^" in marks:
            return txt.translate(SUP)
        if "_" in marks:
            return txt.translate(SUB)
        return txt

    return "\t".join("".join(display(*run) for run in col["runs"]) for col in row["cols"])


def ranges(mask):
    d = np.diff(np.r_[0, mask.astype("int8"), 0])
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def page_layers(page):
    page.set_rotation(0)
    spans = []
    for block in page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                spans.append((span, line["dir"][0] < 0.98))
    pixels = gray(page)
    if not spans:
        return pixels, pixels, spans
    with fitz.open() as scratch:
        scratch.insert_pdf(page.parent, from_page=page.number, to_page=page.number, annots=False)
        duplicate = scratch[0]
        duplicate.add_redact_annot(duplicate.rect, fill=False)
        duplicate.apply_redactions(images=0, graphics=0, text=0)
        return pixels, gray(duplicate), spans


def piece_runs(spans, bounds, marker):
    left, top, right, bottom = [v / S for v in bounds]
    for span, rotated in spans:
        x0, y0, x1, y1 = span["bbox"]
        if y1 < top or y0 > bottom or x1 < left or x0 > right:
            continue
        letters = []
        for char in span["chars"]:
            a, b, c, d = char["bbox"]
            x, y = (a + c) / 2, (b + d) / 2
            if left <= x < right and top <= y < bottom:
                if marker and marker[0] <= x <= marker[2] and marker[1] <= y <= marker[3]:
                    continue
                letters.append(char)
        raw = "".join(c["c"] for c in letters)
        for match in re.finditer(r"\S+(?:\s{1,2}\S+)*", raw):
            group = letters[match.start() : match.end()]
            text = clean(match.group())
            if not text.strip():
                continue
            x, y = group[0]["origin"]
            x0 = min(c["bbox"][0] for c in group)
            x1 = max(c["bbox"][2] for c in group)
            unknown = any(unicodedata.category(c) in ("Co", "Cc", "Cn") or c == "�" for c in text)
            yield dict(
                x=x - left,
                y=y - top,
                text=text,
                size=span["size"],
                bbox=(x0 - left, y0 - top, x1 - left, y1 - top),
                bold=bool(span["flags"] & 16),
                italic=bool(span["flags"] & 2),
                serif="Times" in span["font"],
                complex=rotated or unknown,
            )


def automatic(img, graphics, runs):
    visible = []
    for run in runs:
        x, _, xx, _ = run["bbox"]
        xl = max(0, int(x * S))
        xr = round(xx * S) + 1
        top = max(0, round((run["y"] - run["size"] * 0.76) * S))
        bottom = min(len(img), round((run["y"] + run["size"] * 0.18) * S))
        a = img[top:bottom, xl:xr]
        b = graphics[top:bottom, xl:xr]
        if not a.size or (
            np.count_nonzero(a != b) == 0
            and (np.count_nonzero(a < 185) < 0.02 * a.size or not run["complex"])
        ):
            continue
        tolerance = 3 if len(run["text"]) > 4 else 0.6
        duplicate = next(
            (
                p
                for p in visible[-12:]
                if run["text"] == p["text"]
                and abs(p["x"] - run["x"]) < tolerance
                and abs(p["y"] - run["y"]) < 1
            ),
            None,
        )
        if duplicate:
            duplicate["complex"] = True
            continue
        visible.append(run)
    for r in visible:
        if not re.fullmatch(r"[A-Z][.)]?", r["text"]) or r["x"] > 64:
            continue
        above = [u for u in visible if 5.5 < r["y"] - u["y"] < 7.2 and len(u["text"]) > 22 and (u["x"] < 108)]
        if above and (not np.any(graphics[max(0, round((r["y"] - 16) * S)) : round((r["y"] + 8) * S)] < 200)):
            r["y"] = above[0]["y"]
    rows = rowgroups(visible)
    h, w = img.shape
    active = np.any(img < 213, axis=1)
    for row in rows:
        for r in row:
            p = r["y"] * S
            sz = r["size"] * S
            active[max(0, int(p - 0.75 * sz)) : min(h, round(p + 0.14 * sz))] = True
    groups = []
    for top, bottom in ranges(active):
        if groups and top - groups[-1][1] < 4:
            groups[-1][1] = bottom
        else:
            groups.append([top, bottom])
    parts = []
    for top, bottom in groups:
        text = [r for r in visible if top <= (r["y"] - 0.31 * r["size"]) * S < bottom]
        ink = np.count_nonzero(graphics[top:bottom] < 210)
        if not text and np.count_nonzero(img[top:bottom] < 213) < 3:
            continue
        mode = "art" if not text or ink > 12 or any(r["complex"] for r in text) else "text"
        if mode == "text":
            ordered = rowgroups(text)
            columns = [rowparts(row) for row in ordered]
            overlap = any(a["bbox"][2] - b["x"] > 1.2 for row in ordered for a, b in itertools.pairwise(row))
            crowded = any(b["y"] - a["y"] < 9 for a, b in itertools.pairwise(columns))
            if overlap or crowded or any(len(row["cols"]) > 10 for row in columns):
                mode = "art"
        if parts and parts[-1][0] == mode and (mode == "art") and (top - parts[-1][2] < S * 42):
            parts[-1][2] = bottom
            parts[-1][3] += text
        else:
            parts.append([mode, top, bottom, text])

    def short(part):
        return part[0] == "text" and sum((len(t["text"]) for t in part[3])) < 22

    for i, part in enumerate(parts):
        if part[0] != "art":
            continue
        for j in [i - 1, i + 1]:
            if not 0 <= j < len(parts) or not short(parts[j]):
                continue
            adjacent = parts[j]
            gap = max(part[1], adjacent[1]) - min(part[2], adjacent[2])
            if gap <= S * (24 if part[2] - part[1] < S * 12 else 7):
                adjacent[0] = "art"
    aligned = []
    for part in parts:
        if aligned and part[0] == "art" and (aligned[-1][0] == "art") and (part[1] - aligned[-1][2] < S * 42):
            aligned[-1][2] = part[2]
            aligned[-1][3] += part[3]
        else:
            aligned.append(part)
    blocks = []
    for mode, top, bottom, text in aligned:
        if mode == "text":
            for row in rowgroups(text):
                blocks.append(dict(type="row", **rowparts(row)))
            continue
        ink = np.flatnonzero(np.any(img[top:bottom] < 224, axis=0))
        if not len(ink):
            continue
        x = max(0, int(ink[0]) - 4)
        right = min(w, int(ink[-1]) + 5)
        top = max(0, top - 2)
        bottom = min(h, bottom + 2)
        blocks.append(dict(type="art", x=x / S, y=top / S, width=(right - x) / S, height=(bottom - top) / S))
    return blocks, [rowparts(row) for row in rows], visible


def cut(folder, name, piece, layers, bounds):
    l, t, r, b = bounds
    pixels, background, spans = layers
    img = pixels[t:b, l:r].copy()
    graphics = background[t:b, l:r].copy()
    graphics[img == 255] = 255
    marker = piece.get("marker")
    if marker:
        left, top, right, bottom = [round(v * S) for v in marker]
        area = np.s_[max(0, top - t) : max(0, bottom - t), max(0, left - l) : max(0, right - l)]
        img[area] = 255
        graphics[area] = 255
    h, w = img.shape
    if "blocks" in piece:
        blocks = piece["blocks"]
        rows = [block for block in blocks if block["type"] == "row"]
        runs = list(piece_runs(spans, bounds, marker))
    else:
        blocks, rows, runs = automatic(img, graphics, piece_runs(spans, bounds, marker))
    if not blocks:
        raise ValueError(f"{name} has no content. Check its rectangle and marker.")
    output, issues = [], []
    for i, block in enumerate(blocks, 1):
        if block["type"] == "row":
            output.append(block)
            continue
        x = round(block["x"] * S)
        y = round(block["y"] * S)
        right = min(w, round((block["x"] + block["width"]) * S))
        bottom = min(h, round((block["y"] + block["height"]) * S))
        area = np.s_[y:bottom, x:right]
        if x < 0 or y < 0 or not img[area].size:
            raise ValueError(f"Invalid figure in {name} block {i}")
        labels = [run for run in runs if x <= run["x"] * S < right and y <= run["y"] * S < bottom]
        art = make(folder, f"{name}-{i}", img[area], graphics[area], labels, x, y)
        if min(art["coverage"]) < 98:
            issues.append(f"{name} figure {i} needs review. Ink coverage {art['coverage']}")
        output.append(dict(type="art", x=round(x / S, 2), y=round(y / S, 2), **art))
    if not rows and "blocks" not in piece:
        issues.append(f"{name} has no visible text layer. Check for a scan and supply manual blocks.")
    return dict(
        width=round(w / S, 2),
        height=round(h / S, 2),
        blocks=output,
        transcript="\n".join(map(plain, rows)),
        issues=issues,
    )
