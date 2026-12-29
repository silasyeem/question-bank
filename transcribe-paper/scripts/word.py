"""Portable worksheet fragments for the offline Word exporter."""

from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from docx.oxml.ns import nsdecls
from lxml import etree as ET
import pymupdf

from native import piece_xml as piece_xml

FONT = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"


def template() -> bytes:
    """A4. The app inserts whole paragraphs and tables at the single body marker."""
    parts = {
        "[Content_Types].xml": f"""<Types xmlns="{PACKAGE}/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
</Types>""",
        "_rels/.rels": f"""<Relationships xmlns="{PACKAGE}/relationships">
<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>
</Relationships>""",
        "word/_rels/document.xml.rels": f"""<Relationships xmlns="{PACKAGE}/relationships">
<Relationship Id="rId1" Type="{REL}/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="{REL}/settings" Target="settings.xml"/>
</Relationships>""",
        "word/styles.xml": f"""<w:styles {nsdecls("w")}>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal">
<w:name w:val="Normal"/><w:qFormat/>
<w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>
<w:rPr>{FONT}<w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:style>
</w:styles>""",
        "word/settings.xml": f"""<w:settings {nsdecls("w")}>
<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
</w:settings>""",
        "word/document.xml": f"""<w:document {nsdecls("w", "r", "m")}>
<w:body>__CONTENT__<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>
<w:pgMar w:top="1300" w:right="1380" w:bottom="1300" w:left="1380" w:header="720" w:footer="720" w:gutter="0"/>
</w:sectPr></w:body></w:document>""",
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w") as doc:
        for name, data in parts.items():
            doc.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def teacher_xml(meta: dict) -> str:
    """Keep the answer and all its notes in one editable, shaded table cell."""
    lines = []

    def line(value, heading=False, warning=False):
        if not value:
            return
        text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", "", str(value))
        value = '</w:t><w:br/><w:t xml:space="preserve">'.join(map(escape, text.splitlines()))
        color = "873B12" if warning else ("105D50" if heading else "1D3634")
        lines.append(f"""<w:p><w:pPr><w:spacing w:before="{60 if lines else 0}" w:after="0"/></w:pPr>
<w:r><w:rPr>{FONT}{"<w:b/>" if heading else ""}<w:color w:val="{color}"/><w:sz w:val="{22 if heading else 20}"/></w:rPr>
<w:t xml:space="preserve">{value}</w:t></w:r></w:p>""")

    if meta.get("answer"):
        line("Answer " + str(meta["answer"]), heading=True)
    line(meta.get("explanation"))
    if meta.get("distractors"):
        line("Possible errors", heading=True)
        for choice, reason in sorted(meta["distractors"].items()):
            line(f"{choice}   {reason}")
    for warning in meta.get("warnings", []):
        line("Check   " + warning, warning=True)
    if not lines:
        return ""
    edges = ("top", "left", "bottom", "right")
    borders = "".join(f'<w:{edge} w:val="single" w:sz="5" w:color="86B8AB"/>' for edge in edges)
    padding = "".join(
        f'<w:{edge} w:w="{pad}" w:type="dxa"/>' for edge, pad in zip(edges, (150, 200, 150, 200))
    )
    return f"""<w:tbl><w:tblPr><w:tblW w:w="8500" w:type="dxa"/><w:tblInd w:w="500" w:type="dxa"/>
<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="8500"/></w:tblGrid>
<w:tr><w:trPr><w:cantSplit/></w:trPr><w:tc><w:tcPr><w:tcW w:w="8500" w:type="dxa"/>
<w:tcBorders>{borders}</w:tcBorders><w:shd w:val="clear" w:fill="F1F8F5"/>
<w:tcMar>{padding}</w:tcMar></w:tcPr>{"".join(lines)}</w:tc></w:tr></w:tbl>
<w:p><w:pPr><w:spacing w:after="180" w:line="20" w:lineRule="exact"/></w:pPr></w:p>"""


def _divisions(objects):
    """Name only regularly spaced strokes with a repeated, heavier division."""
    from statistics import median

    for axis in (0, 1):
        rows = {}
        for obj in objects:
            if obj["type"] != "line" or obj.get("dash"):
                continue
            pts = obj["points"]
            if abs(pts[axis] - pts[axis + 2]) > 0.6:
                continue
            a, b = sorted([pts[1 - axis], pts[3 - axis]])
            if b - a >= 40:
                rows.setdefault((round(a / 3), round(b / 3)), []).append(obj)
        for lines in rows.values():
            if len(lines) < 7:
                continue
            lines.sort(key=lambda o: o["points"][axis])
            coords = [o["points"][axis] for o in lines]
            step = (coords[-1] - coords[0]) / (len(coords) - 1)
            if step < 3 or max(abs(c - coords[0] - i * step) for i, c in enumerate(coords)) > 1.8:
                continue
            weights = [o["width"] * (255 - int(o["color"][:2], 16)) for o in lines]
            cutoff = 1.35 * median(weights)
            heavy = [i for i, ink in enumerate(weights) if ink > cutoff]
            if len(heavy) < 2:
                continue
            period = heavy[1] - heavy[0]
            if period < 2 or period > 10 or heavy != list(range(heavy[0] % period, len(lines), period)):
                continue
            for i, obj in enumerate(lines):
                level = "major" if i in heavy else "minor"
                obj["name"] = f"{level.title()} grid {'xy'[axis]} {i}"


def prepare_art(folder: Path, page: pymupdf.Page, rect: list[float], block: dict) -> None:
    """Use PDF or scan geometry only if it accounts for the SVG's unlabelled ink."""
    from PIL import Image
    import numpy as np
    import pdf_shapes
    import raster_shapes
    from figure_ink import recover
    from proof import render

    path = (folder / block["word"]).resolve()
    if path.suffix != ".svg" or not path.is_relative_to(folder.resolve()):
        return
    original = folder / "original-diagrams" / (path.stem + ".png")
    if not original.is_file():
        return
    svg = ET.parse(str(path), ET.XMLParser(resolve_entities=False, no_network=True)).getroot()
    with Image.open(original) as image:
        pixels = np.asarray(image.convert("L"))
    h, w = pixels.shape
    left, top, width, height = map(float, svg.get("viewBox").split())
    labels = []
    for node in svg.findall("{*}text"):
        x = (float(node.get("x")) - left) * w / width
        y = (float(node.get("y")) - top) * h / height
        labels.append(
            dict(
                type="text",
                text="".join(node.itertext()),
                at=[x, y],
                size=float(node.get("font-size")) * h / height,
                italic=node.get("font-style") == "italic",
                bold=node.get("font-weight") == "bold",
            )
        )
        svg.remove(node)
    graphics = render(ET.tostring(svg), w, h) if labels else pixels
    origin = tuple(round(coord * 3) + round(block[key] * 3) for coord, key in zip(rect, ("x", "y")))
    objects = recover(graphics, pdf_shapes.extract(page.get_drawings(), origin, graphics))
    if not objects:
        objects = recover(graphics, raster_shapes.extract(graphics))
        if not objects:
            return
    _divisions(objects)
    recipe = dict(
        title=svg.findtext("{*}title") or path.stem, size=[w, h], fitted=True, objects=objects + labels
    )
    dest = path.with_suffix(".json")
    dest.write_text(json.dumps(recipe, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    block["word"] = dest.relative_to(folder.resolve()).as_posix()
