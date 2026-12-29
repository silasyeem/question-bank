"""Inspect the two actual browser downloads from checkout.cjs."""

from pathlib import Path
import sys
from zipfile import ZipFile

from docx import Document
from lxml import etree

folder = Path(sys.argv[1])
for name in ("student", "teacher"):
    path = folder / f"{name}.docx"
    with ZipFile(path) as doc:
        assert doc.testzip() is None
        for member in doc.namelist():
            if member.endswith((".xml", ".rels")):
                etree.fromstring(doc.read(member))
        xml = doc.read("word/document.xml").decode()
        assert "__CONTENT__" not in xml and "__NUMERAL__" not in xml and "__NEWPAGE__" not in xml
        assert not any(s.startswith("word/media/") for s in doc.namelist())
    root = Document(path)._element
    text = " ".join(root.xpath("//w:t/text()"))
    assert "Motion & graphs <test>" in text
    assert text.index("A trolley") < text.index("distance travelled") < text.index("A cyclist")
    assert "(ii)" in text and "acceleration" not in text and "instrument" not in text
    assert "speed / m/s" in text and "time / s" in text
    assert xml.count("<wps:wsp>") >= 42 and xml.count("<wps:txbx>") == 9
    assert all(code in xml for code in ("606060", "AFAFAF", 'w="7620"', 'w="3810"'))
    ids = [x.get("id") for x in root.iter() if etree.QName(x).localname in ("docPr", "cNvPr")]
    assert len(set(ids)) == len(ids)
    for note in ("Answer B", "16 m.", "Possible errors", "Reversing the ratio", "Proposed solution"):
        assert (note in text) == (name == "teacher"), note
    print(name, "• mixed-paper order, selected parts, editable graph and answer separation passed")
