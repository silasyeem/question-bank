"""Native, inline Word drawings for the paper bank's two SVG dialects."""

from collections.abc import Iterator
from pathlib import Path
import json
import re
from xml.sax.saxutils import escape, quoteattr

from docx.oxml.ns import nsdecls
from lxml import etree as ET
import objects

WPG = "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
EMU = 12700
RECT = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'


def _simplify(ring):
    """Keep the traced outlines within 0.35 of a source pixel (10 SVG units)."""
    if len(ring) < 6:
        return ring
    points = ring + [ring[0]]
    keep = {0}
    pending = [(0, len(ring))]
    while pending:
        start, end = pending.pop()
        ax, ay = points[start]
        bx, by = points[end]
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        farthest = 0
        threshold = 3.5**2 * max(1, length2)
        for i in range(start + 1, end):
            x, y = points[i]
            u, v = x - ax, y - ay
            along = u * dx + v * dy
            if along <= 0:
                d2 = (u * u + v * v) * max(1, length2)
            elif along >= length2:
                d2 = ((x - bx) ** 2 + (y - by) ** 2) * length2
            else:
                d2 = (u * dy - v * dx) ** 2
            if d2 > threshold:
                farthest, threshold = i, d2
        if farthest:
            keep.add(farthest)
            pending.extend(((start, farthest), (farthest, end)))
    return [points[i] for i in sorted(keep)] if len(keep) >= 3 else ring


def _contours(data):
    # One compound path per shade keeps holes in lettering and closed outlines.
    for chunk in data.strip().rstrip("Z").split("Z"):
        parts = re.split("([lhv])", chunk.strip().removeprefix("M"))
        x, y = map(int, parts[0].split())
        ring = [(x, y)]
        for cmd, coords in zip(parts[1::2], parts[2::2]):
            values = iter(map(int, coords.split()))
            for n in values:
                if cmd == "v":
                    y += n
                else:
                    x += n
                    if cmd == "l":
                        y += next(values)
                ring.append((x, y))
        ring = _simplify(ring)
        yield "moveTo", [ring[0]]
        for point in ring[1:]:
            yield "lnTo", [point]
        yield "close", []


def _vectors(data):
    commands = {"M": "moveTo", "L": "lnTo", "C": "cubicBezTo", "Z": "close"}
    for group in re.finditer(r"([A-Za-z])([^A-Za-z]*)", data):
        cmd, values = group.groups()
        coords = iter(map(float, values.replace(",", " ").split()))
        points = list(zip(coords, coords))
        if cmd == "Z":
            yield "close", []
        elif cmd == "C":
            for i in range(0, len(points), 3):
                yield commands[cmd], points[i : i + 3]
        else:
            for point in points:
                yield commands[cmd], [point]
                cmd = "L"


def _path(node, traced):
    factor = 1 if traced else 100
    commands = list((_contours if traced else _vectors)(node.get("d")))
    xs, ys = zip(*(p for _, points in commands for p in points))
    x, y = min(xs), min(ys)
    w, h = max(xs) - x, max(ys) - y
    segments = []
    for cmd, points in commands:
        if cmd == "close":
            segments.append("<a:close/>")
            continue
        pts = "".join(
            f'<a:pt x="{round((u - x) * factor)}" y="{round((v - y) * factor)}"/>' for u, v in points
        )
        segments.append(f"<a:{cmd}>{pts}</a:{cmd}>")
    fill = "none" if node.get("fill") == "none" else "norm"
    stroke = int(node.get("stroke", "none") != "none")
    geom = f"""<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>
<a:rect l="l" t="t" r="r" b="b"/><a:pathLst>
<a:path w="{max(1, round(w * factor))}" h="{max(1, round(h * factor))}" fill="{fill}" stroke="{stroke}">
{"".join(segments)}</a:path></a:pathLst></a:custGeom>"""
    return (x, y, w, h), geom


def _paint(colour):
    if colour == "none":
        return "<a:noFill/>"
    if colour.startswith("url(#pattern-"):
        return '<a:pattFill prst="pct10"><a:fgClr><a:srgbClr val="000000"/></a:fgClr><a:bgClr><a:srgbClr val="FFFFFF"/></a:bgClr></a:pattFill>'
    rgb = colour.lstrip("#").upper()
    if len(rgb) == 3:
        rgb = "".join(c * 2 for c in rgb)
    if not re.fullmatch("[0-9A-F]{6}", rgb):
        raise ValueError(f"Unknown SVG colour {colour}")
    return f'<a:solidFill><a:srgbClr val="{rgb}"/></a:solidFill>'


def _line(node, scale):
    stroke = node.get("stroke", "none")
    if stroke == "none":
        return "<a:ln><a:noFill/></a:ln>"
    width = float(node.get("stroke-width", "1"))
    dash = '<a:prstDash val="solid"/>'
    if node.get("stroke-dasharray"):
        d, sp = [round(100000 * float(n) / width) for n in node.get("stroke-dasharray").split()]
        dash = f'<a:custDash><a:ds d="{d}" sp="{sp}"/></a:custDash>'
    joint = "<a:round/>" if node.get("stroke-linejoin") == "round" else '<a:miter lim="400000"/>'
    return f'<a:ln w="{round(width * scale)}" cap="flat">{_paint(stroke)}{dash}{joint}</a:ln>'


def _label(node, scale):
    text = "".join(node.itertext())
    x, y = float(node.get("x")), float(node.get("y"))
    size = float(node.get("font-size"))
    font = "Times New Roman" if "Times New Roman" in node.get("font-family", "") else "Arial"
    half_points = max(2, round(size * scale * 2 / EMU))
    bold = "<w:b/>" if node.get("font-weight") == "bold" else ""
    italic = "<w:i/>" if node.get("font-style") == "italic" else ""
    box = f"""<wps:txbx><w:txbxContent><w:p>
<w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="left"/></w:pPr>
<w:r><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>{bold}{italic}
<w:color w:val="000000"/><w:sz w:val="{half_points}"/></w:rPr>
<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p></w:txbxContent></wps:txbx>"""
    return (x, y - size * 1.08, max(1.4, 0.64 * len(text) + 0.5) * size, size * 1.45), box


def drawing(
    path: Path, width_pt: float, ids: Iterator[int], *, fit_labels=False, anchor_x=None
) -> ET._Element:
    """Return a Word inline drawing with a shared document-wide shape ID allocator."""
    if path.suffix == ".json":
        spec = json.loads(path.read_text(encoding="utf-8"))
        gid = next(ids)
        cx, cy, shapes = objects.make_shapes(spec, width_pt, ids)
        return group(path.stem, spec.get("title", path.stem), gid, cx, cy, shapes, anchor_x)
    svg = ET.parse(str(path), ET.XMLParser(resolve_entities=False, no_network=True)).getroot()
    left, top, width, height = map(float, svg.get("viewBox").split())
    scale = width_pt * EMU / width
    if fit_labels:
        # A label extending outside the group makes print renderers rescale its paths.
        bottom = top + height
        for text in svg.findall("{*}text"):
            (_, y, _, h), _ = _label(text, scale)
            top = min(top, y - 1)
            bottom = max(bottom, y + h + 1)
        height = bottom - top
    cx, cy = round(width * scale), round(height * scale)
    title = svg.findtext("{*}title") or path.stem
    gid = next(ids)
    # Some Word readers stretch a group's ink to the inline bounds. Include the SVG margins.
    shapes = [
        f"""<wps:wsp><wps:cNvPr id="{next(ids)}" name="Diagram bounds"/><wps:cNvSpPr/>
<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
{RECT}<a:noFill/><a:ln><a:noFill/></a:ln></wps:spPr><wps:bodyPr/></wps:wsp>"""
    ]
    for node in svg:
        if not isinstance(node.tag, str):
            continue
        tag = ET.QName(node).localname
        if tag == "title":
            continue
        sid = next(ids)
        label = ""
        textbox = ""
        name = f"{path.stem} part {sid}"
        if tag == "text":
            bounds, label = _label(node, scale)
            geom = RECT
            fill = _paint("none")
            name = "Label " + "".join(node.itertext())
            textbox = ' txBox="1"'
        elif tag == "path":
            bounds, geom = _path(node, svg.get("fill-rule") == "evenodd")
            fill = _paint(node.get("fill", "#000"))
        elif tag == "rect":
            bounds = tuple(float(node.get(k, 0)) for k in ("x", "y", "width", "height"))
            geom = RECT
            fill = _paint(node.get("fill", "#000"))
        else:
            raise ValueError(f"{path}: unsupported element {tag}")
        x, y, w, h = bounds
        if label:
            w = min(w, left + width - x)
        shapes.append(f"""<wps:wsp><wps:cNvPr id="{sid}" name={quoteattr(name)}/><wps:cNvSpPr{textbox}/>
<wps:spPr><a:xfrm><a:off x="{round((x - left) * scale)}" y="{round((y - top) * scale)}"/>
<a:ext cx="{max(1, round(w * scale))}" cy="{max(1, round(h * scale))}"/></a:xfrm>
{geom}{fill}{_line(node, scale)}</wps:spPr>{label}
<wps:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></wps:bodyPr></wps:wsp>""")
    if len(shapes) == 1:
        raise ValueError(f"{path}: diagram has no visible objects")
    return group(path.stem, title, gid, cx, cy, shapes)


def group(name, title, gid, cx, cy, shapes, anchor_x=None):
    wrapper = "inline"
    position = wrap = ""
    if anchor_x is not None:
        wrapper = "anchor"
        position = f''' simplePos="0" relativeHeight="{gid}" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1"'''
        wrap = "<wp:wrapNone/>"
    layout = (
        ""
        if anchor_x is None
        else f"""<wp:simplePos x="0" y="0"/>
<wp:positionH relativeFrom="column"><wp:posOffset>{round(EMU * anchor_x)}</wp:posOffset></wp:positionH>
<wp:positionV relativeFrom="paragraph"><wp:posOffset>0</wp:posOffset></wp:positionV>"""
    )
    return ET.fromstring(f"""<w:drawing {nsdecls("w", "a", "wp")} xmlns:wpg="{WPG}" xmlns:wps="{WPS}">
<wp:{wrapper} distT="0" distB="0" distL="0" distR="0"{position}>{layout}
<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>
{wrap}<wp:docPr id="{gid}" name={quoteattr(name)} descr={quoteattr(title)}/>
<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>
<a:graphic><a:graphicData uri="{WPG}"><wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr>
<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/>
<a:chOff x="0" y="0"/><a:chExt cx="{cx}" cy="{cy}"/></a:xfrm>
</wpg:grpSpPr>{"".join(shapes)}</wpg:wgp></a:graphicData></a:graphic></wp:{wrapper}></w:drawing>""")
