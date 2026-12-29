"""Word paragraphs, tab stops and native drawings in the printed order of each source slice."""

import math
import re
from html import escape
from lxml import etree as ET
import pymupdf as fitz
from drawings import drawing

FACES = {k: fitz.Font(k) for k in ("helv", "hebo")}
TEXT_RIGHT = 451  # Keep 6 pt clear of the template's right margin.


def tw(v):
    return str(round(v * 20))


def row_sizes(blocks, scale):
    """Use one font size per passage, in Word's half-point units."""
    sizes = {}
    previous = None
    for i, b in enumerate(blocks):
        if b["type"] != "row":
            previous = None
            continue
        nominal = round(b["size"] * scale * 2)
        if previous is None or b["y"] - previous["y"] > 1.65 * b["size"]:
            first = i
            limit = nominal
        limit = min(limit, nominal)
        for j, col in enumerate(b["cols"]):
            right = b["cols"][j + 1]["x"] * scale - 1 if j + 1 < len(b["cols"]) else TEXT_RIGHT
            room = right - col["x"] * scale
            length = sum(
                FACES["hebo" if "b" in m else "helv"].text_length(
                    t, fontsize=0.73 if "^" in m or "_" in m else 1
                )
                for t, m in col["runs"]
            )
            if length:
                limit = min(limit, math.floor(2 * room / length))
        if first == i or limit < sizes[i - 1]:
            for k in range(first, i):
                sizes[k] = max(14, limit)
        sizes[i] = max(14, limit)
        previous = b
    return sizes


def text_row(b, scale, half_points):
    tabs = []
    runs = []
    for i, col in enumerate(b["cols"]):
        if i:
            tabs.append(f'<w:tab w:val="left" w:pos="{tw(col["x"] * scale)}"/>')
            runs.append("<w:r><w:tab/></w:r>")
        for text, marks in col["runs"]:
            styles = ("<w:b/>" if "b" in marks else "") + ("<w:i/>" if "i" in marks else "")
            styles += f'<w:sz w:val="{half_points}"/>'
            if "^" in marks:
                styles += '<w:vertAlign w:val="superscript"/>'
            if "_" in marks:
                styles += '<w:vertAlign w:val="subscript"/>'
            text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", "", text)
            runs.append(
                '<w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/>'
                + styles
                + '</w:rPr><w:t xml:space="preserve">'
                + escape(text)
                + "</w:t></w:r>"
            )
    return "".join(tabs), "".join(runs)


def piece_xml(folder, layout, ids, after=0):
    width = layout["width"]
    scale = min(0.964, 447 / width, 682 / (layout["height"] + after))
    sizes = row_sizes(layout["blocks"], scale)
    out = []
    bottom = 0
    for i, b in enumerate(layout["blocks"]):
        first = i == 0
        end = i == len(layout["blocks"]) - 1
        if b["type"] == "row":
            x = b["cols"][0]["x"] * scale
            size = max(7, b["size"] * scale)
            y = b["y"] * scale - size * 0.94
            height = size * 1.18
            tabs, content = text_row(b, scale, sizes[i])
        else:
            x = b["x"] * scale
            y = b["y"] * scale
            available = 451 - max(x, 16 if first else 0)
            path = (folder / b["word"]).resolve()
            if not path.is_relative_to(folder.resolve()) or path.suffix not in (".json", ".svg"):
                raise ValueError(f"Expected a paper-relative JSON recipe or SVG, got {b['word']}")
            art = drawing(
                path,
                min(available, b["width"] * scale),
                ids,
                fit_labels=True,
                anchor_x=max(x, 16 if first else 0),
            )
            height = int(art.find(".//{*}extent").get("cy")) / 12700 + 2.8
            tabs = ""
            content = (
                '<w:r><w:rPr><w:sz w:val="2"/></w:rPr>' + ET.tostring(art, encoding="unicode") + "</w:r>"
            )
        x = max(0, x)
        gap = max(0, y - bottom)
        if first:
            gap = 0
            x = max(16, x)
            tabs = f'<w:tab w:val="left" w:pos="{tw(x)}"/>' + tabs
        bottom += gap + height
        margin = max(0, min(692 - bottom, after * scale)) if end else 0
        props = ("<w:keepNext/>" if not end else "") + "<w:keepLines/>"
        if first:
            props += "__NEWPAGE__"
        if tabs:
            props += "<w:tabs>" + tabs + "</w:tabs>"
        # Inline groups must set their own baseline. Exact text leading lifts a
        # group into the preceding sentence in some Word print engines.
        leading = (
            'w:line="240" w:lineRule="auto"'
            if b["type"] == "art" and art.find("{*}inline") is not None
            else f'w:line="{tw(height)}" w:lineRule="exact"'
        )
        props += f'<w:spacing w:before="{tw(gap)}" w:after="{tw(margin)}" {leading}/>'
        hanging = ' w:hanging="' + tw(x) + '"' if first else ""
        props += f'<w:ind w:left="{tw(x)}"{hanging}/><w:rPr><w:sz w:val="2"/></w:rPr>'
        if first:
            content = "__NUMERAL__<w:r><w:tab/></w:r>" + content
        out.append("<w:p><w:pPr>" + props + "</w:pPr>" + content + "</w:p>")
    return "".join(out)
