"""Draw a JSON figure as individually editable and named Word shapes."""

import math
import re
from xml.sax.saxutils import escape, quoteattr

import pymupdf as fitz

EMU = 12700
FONTS = {face: fitz.Font(face) for face in ("helv", "hebo", "heit", "hebi")}


def grid(g):
    left, top, right, bottom = g["box"]
    for axis, (a, b, count, period, offset) in enumerate(
        zip(
            [left, top],
            [right, bottom],
            g["steps"],
            g.get("major", [5, 5]),
            g.get("majorOffset", [0, 0]),
            strict=True,
        )
    ):
        if b <= a or not 0 < count <= 500 or period < 1:
            raise ValueError(g)
        for i in range(count + 1):
            v = a + (b - a) * i / count
            level = "major" if (i - offset) % period == 0 else "minor"
            width = g.get(level + "Width", 2 if level == "major" else 1)
            if not width:
                continue
            yield dict(
                type="line",
                points=[left, v, right, v] if axis else [v, top, v, bottom],
                width=width,
                dash=g.get(level + "Dash", g.get("dash", "solid")),
                division=level,
                color=g.get(level + "Color", "333333" if level == "major" else "999999"),
                name=f"{level.title()} grid {'y' if axis else 'x'} {i}",
            )


def primitives(spec):
    for obj in spec["objects"]:
        kind = obj["type"]
        if kind == "grid":
            yield from grid(obj)
        elif kind == "ticks":
            at = obj["at"]
            x = obj["axis"] == "x"
            for i, v in enumerate(obj["positions"]):
                a = at + obj["from"]
                b = at + obj["to"]
                yield {
                    **obj,
                    "type": "line",
                    "points": [v, a, v, b] if x else [a, v, b, v],
                    "name": obj.get("name", obj["axis"] + " tick") + " " + str(i + 1),
                }
        elif kind == "labels":
            for i, (v, s) in enumerate(zip(obj["positions"], obj["values"], strict=True)):
                at = [v, obj["at"]] if obj["axis"] == "x" else [obj["at"], v]
                yield {
                    **obj,
                    "type": "text",
                    "at": at,
                    "text": str(s),
                    "name": obj["axis"] + " label " + str(s),
                }
        else:
            yield obj


def fill(color):
    if not color or color == "none":
        return "<a:noFill/>"
    color = color.lstrip("#")
    if not re.fullmatch("[0-9a-fA-F]{6}", color):
        raise ValueError(color)
    return f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'


GRID_INK = {"major": (0.60, "606060"), "minor": (0.30, "AFAFAF")}


def pen(obj, unit):
    width = obj.get("width", 2)
    if obj["type"] == "text" or not width:
        return "<a:ln><a:noFill/></a:ln>"
    dash = obj.get("dash") or "solid"
    color = obj.get("color", "111111")
    if obj.get("division"):
        points, color = GRID_INK[obj["division"]]
        width = points * EMU / unit
    style = fill(color)
    if isinstance(dash, list):
        on, off = (round(100000 * x / width) for x in dash)
        style += f'<a:custDash><a:ds d="{on}" sp="{off}"/></a:custDash>'
    else:
        if dash not in ("solid", "dot", "dash", "lgDash", "sysDot", "sysDash", "dashDot"):
            raise ValueError(dash)
        style += f'<a:prstDash val="{dash}"/>'
    style += "<a:round/>" if obj["type"] == "plot" else '<a:miter lim="800000"/>'
    for end, key in (("headEnd", "start"), ("tailEnd", "end")):
        if key in obj:
            tip = obj[key]
            if any(obj.get(k, "med") not in ("sm", "med", "lg") for k in ("tipLength", "tipWidth")):
                raise ValueError("Invalid arrow tip dimensions")
            if tip not in ("triangle", "arrow", "stealth", "oval", "diamond", "none"):
                raise ValueError(tip)
            style += f'<a:{end} type="{tip}" w="{obj.get("tipWidth", "med")}" len="{obj.get("tipLength", "med")}"/>'
    return f'<a:ln w="{max(1, round(width * unit))}" cap="flat">{style}</a:ln>'


def label(obj, width, unit):
    x, y = obj["at"]
    s = obj["text"]
    half = max(2, round(obj["size"] * unit * 2 / EMU))
    size = half * 0.5 * EMU / unit
    align = obj.get("align", "left")
    face = (
        ("hebi" if obj.get("italic") else "hebo")
        if obj.get("bold")
        else ("heit" if obj.get("italic") else "helv")
    )
    length = FONTS[face].text_length(s, fontsize=size)
    if obj.get("fitted") and any(c in s for c in " -/"):
        # A box ending at the crop edge can wrap its last word below the figure.
        while half > 2 and length + size * 0.09 > width - x:
            half -= 1
            size = half * 0.5 * EMU / unit
            length = FONTS[face].text_length(s, fontsize=size)
    w = max(size * 0.9, length + 0.30 * size)
    left = x - w * {"left": 0, "center": 0.5, "right": 1}[align]
    # Room on each side keeps the glyphs inside the outer group's bounds.
    if not obj.get("rotate"):
        if left < 0 and align == "right":
            w = max(length, x)
            left = x - w
        if left + w > width and align == "left":
            w = max(length, width - left)
        if align == "center":
            w = max(length, min(w, 2 * x, 2 * (width - x)))
            left = x - w / 2
    h = 1.39 * size
    top = y - size * 1.05
    prop = ("<w:b/>" if obj.get("bold") else "") + ("<w:i/>" if obj.get("italic") else "")
    color = obj.get("color", "111111").lstrip("#")
    if not re.fullmatch("[0-9a-fA-F]{6}", color):
        raise ValueError(color)
    cut = obj.get("italicPrefix", 0)
    runs = []
    lo, hi = obj.get("subscript", (0, 0))
    breaks = sorted({0, cut, lo, hi, len(s)})
    for left_i, right_i in zip(breaks, breaks[1:]):
        part = s[left_i:right_i]
        ital = "<w:i/>" if left_i < cut else ""
        align_run = '<w:vertAlign w:val="subscript"/>' if lo <= left_i < hi else ""
        if part:
            runs.append(f"""<w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>{prop}{ital}
<w:color w:val="{color}"/><w:sz w:val="{half}"/>{align_run}</w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>""")
    text = f"""<wps:txbx><w:txbxContent><w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>
<w:jc w:val="{align}"/><w:rPr><w:sz w:val="{half}"/></w:rPr></w:pPr>{"".join(runs)}</w:p></w:txbxContent></wps:txbx>"""
    return [left, top, left + w, top + h], text


def freeform(obj):
    closed = obj["type"] == "path"
    rings = obj["rings"] if closed else [obj["points"]]
    xs, ys = zip(*(pt for ring in rings for pt in ring))
    x, y = max(xs), max(ys)
    a, b = min(xs), min(ys)
    w = max(1, round((x - a) * 1000))
    h = max(1, round((y - b) * 1000))
    path = []
    for ring in rings:
        for i, (px, py) in enumerate(ring):
            cmd = "lnTo" if i else "moveTo"
            path.append(
                f'<a:{cmd}><a:pt x="{round((px - a) * 1000)}" y="{round((py - b) * 1000)}"/></a:{cmd}>'
            )
        if closed:
            path.append("<a:close/>")
    paint = "norm" if closed else "none"
    stroke = int(bool(obj.get("width", 2)))
    geom = f"""<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="l" t="t" r="r" b="b"/>
<a:pathLst><a:path w="{w}" h="{h}" fill="{paint}" stroke="{stroke}">{"".join(path)}</a:path></a:pathLst></a:custGeom>"""
    return [a, b, x, y], geom


def component(obj, width, unit):
    typ = obj["type"]
    content = ""
    preset = "rect" if typ == "text" else typ
    geom = f'<a:prstGeom prst="{preset}"><a:avLst/></a:prstGeom>'
    if typ == "line":
        box = obj["points"]
    elif typ in ("plot", "path"):
        box, geom = freeform(obj)
    elif typ == "text":
        box, content = label(obj, width, unit)
    elif typ in ("rect", "ellipse", "triangle", "rtTriangle", "diamond", "arc"):
        box = obj["box"]
    else:
        raise ValueError("Unknown shape " + typ)
    if not all(map(math.isfinite, box)):
        raise ValueError(box)
    x, y, x2, y2 = box
    flags = (' flipH="1"' if (x2 < x) ^ obj.get("flipH", False) else "") + (
        ' flipV="1"' if (y2 < y) ^ obj.get("flipV", False) else ""
    )
    rotated = obj.get("rotate", 0)
    if rotated:
        flags += f' rot="{round(rotated * 60000)}"'
    return min(x, x2), min(y, y2), abs(x2 - x), abs(y2 - y), flags, geom, content


def make_shapes(spec, width_pt, ids):
    w, h = spec["size"]
    if not all(math.isfinite(d) and d > 0 for d in (w, h, width_pt)):
        raise ValueError("Diagram dimensions must be positive")
    unit = width_pt * EMU / w
    parts = primitives(spec)
    if spec.get("fitted"):
        parts = (
            {**o, "fitted": True}
            if o["type"] == "text" and o.get("align", "left") == "left" and not o.get("rotate")
            else o
            for o in parts
        )
    items = [(o, component(o, w, unit)) for o in parts]
    if not items:
        raise ValueError("A Word diagram must contain at least one object")
    top = min(0, min(b[1] for o, b in items))
    bottom = max(h, max(b[1] + b[3] for o, b in items))
    shapes = []
    # A vertical line as the first child can rotate the entire group in print.
    # Set the reference frame before the grid or first vertical stroke.
    if items[0][0]["type"] == "line" or spec.get("fitted"):
        canvas = dict(type="rect", name="Diagram bounds", box=[0, top, w, bottom], width=0)
        items.insert(0, (canvas, component(canvas, w, unit)))
    for i, (o, (x, y, dx, dy, flags, geom, content)) in enumerate(items):
        sid = next(ids)
        name = o.get("name") or ("Label " + o["text"] if content else o["type"].title() + " " + str(i + 1))
        textbox = ' txBox="1"' if content else ""
        paint = fill(o.get("fill"))
        if o.get("pattern") == "pct10":
            paint = '<a:pattFill prst="pct10"><a:fgClr><a:srgbClr val="111111"/></a:fgClr><a:bgClr><a:srgbClr val="FFFFFF"/></a:bgClr></a:pattFill>'
        shapes.append(f"""<wps:wsp><wps:cNvPr id="{sid}" name={quoteattr(name)}/><wps:cNvSpPr{textbox}/>
<wps:spPr><a:xfrm{flags}><a:off x="{round(x * unit)}" y="{round((y - top) * unit)}"/>
<a:ext cx="{max(1, round(dx * unit))}" cy="{max(1, round(dy * unit))}"/></a:xfrm>
{geom}{paint}{pen(o, unit)}</wps:spPr>{content}
<wps:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></wps:bodyPr></wps:wsp>""")
    return round(w * unit), round((bottom - top) * unit), shapes
