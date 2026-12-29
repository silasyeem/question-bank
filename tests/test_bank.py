"""Run the bundled CLI from a separate working directory against original PDFs."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pymupdf as fitz

SCRIPTS = Path(__file__).resolve().parents[1] / "transcribe-paper" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import sample


class BankTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.out = self.folder / "My bank"
        sample.choices(self.folder / "speed.pdf")
        sample.graph(self.folder / "graph.pdf")

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, SCRIPTS / "bank.py", *args, "--out", self.out],
            cwd=self.folder,
            capture_output=True,
            text=True,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result.stdout + result.stderr

    def test_two_papers(self):
        self.cli("import", "speed.pdf")
        self.cli("import", "graph.pdf")
        self.cli("verify")
        self.assertEqual((self.out / "LICENSE.txt").read_bytes(), (SCRIPTS.parents[1] / "LICENSE").read_bytes())
        papers = self.out / "papers"
        items = json.loads((papers / "speed/layout.json").read_text())["pieces"]
        self.assertEqual(len(items), 2)
        self.assertIn("D\t2400 m/s", items["q1-1-1"]["transcript"])
        file = papers / "graph/sections.json"
        plan = json.loads(file.read_text())
        self.assertEqual(len(plan["questions"]), 1)
        parts = plan["questions"][0]["parts"]
        self.assertEqual([p["letter"] for p in parts], ["", "a", "b"])
        layout = json.loads((papers / "graph/layout.json").read_text())["pieces"]
        graph = next(b for b in layout["q1-1-1"]["blocks"] if b["type"] == "art")
        self.assertEqual(graph["textboxes"], 9)
        self.assertIn("\t[2]", layout["q1-2-1"]["transcript"])
        self.assertIn("(ii)", layout["q1-3-1"]["transcript"])
        self.assertGreaterEqual(min(graph["coverage"]), 98)
        with fitz.open(self.folder / "graph.pdf") as book:
            r = fitz.Rect(parts[0]["pieces"][0]["rect"])
            original = book[0].get_pixmap(clip=r, matrix=fitz.Matrix(3, 3), colorspace=fitz.csGRAY)
            saved = fitz.Pixmap(str(papers / "graph" / layout["q1-1-1"]["png"]))
            self.assertEqual(saved.samples, original.samples)
        parts[1].update(key="Incorrect key for a", answer="2 m/s²")
        parts[2].update(answer="16 m")
        file.write_text(json.dumps(plan))
        self.cli("build")
        data = json.loads((self.out / "bank.js").read_text().removeprefix("window.BANK=").strip().rstrip(";"))
        graph_q = data["papers"][0]["questions"][0]
        self.assertIn("Incorrect key for a", graph_q["parts"][1]["teacher"])
        self.assertNotIn("Incorrect key for a", graph_q["teacher"] + graph_q["parts"][2]["teacher"])
        self.assertIn("Incorrect key for a", (self.out / "review.json").read_text())
        path = papers / "graph" / graph["svg"]
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12"/>')
        self.cli("verify", ok=False)

    def test_invalid_edits_preserve_bank(self):
        self.cli("import", "speed.pdf")
        data = (self.out / "bank.js").read_bytes()
        self.cli("import", "speed.pdf", ok=False)
        file = self.out / "papers/speed/sections.json"
        original = file.read_text()
        file.write_text(original + "\n")
        self.cli("import", "graph.pdf", ok=False)
        self.assertFalse((self.out / "papers/graph").exists())
        file.write_text(original)
        self.cli("import", "graph.pdf")
        self.assertNotEqual(data, (self.out / "bank.js").read_bytes())
        saved = (self.out / "bank.js").read_bytes()
        file.rename(file.with_suffix(".backup"))
        self.cli("build", ok=False)
        self.assertEqual(saved, (self.out / "bank.js").read_bytes())

    def test_scan_with_manual_transcription(self):
        with fitz.open(self.folder / "speed.pdf") as source, fitz.open() as scan:
            page = scan.new_page()
            page.insert_image(page.rect, stream=source[0].get_pixmap().tobytes())
            scan.save(self.folder / "scan.pdf")
        piece = dict(
            page=1,
            rect=[40, 62, 530, 130],
            blocks=[
                dict(
                    type="row",
                    y=20,
                    size=11,
                    cols=[
                        dict(x=36, runs=[["A cyclist rides 120 m in 20 s. What is the average speed?", ""]])
                    ],
                ),
                dict(
                    type="row",
                    y=54,
                    size=11,
                    cols=[
                        dict(x=36 + i * 114, runs=[[s, ""]])
                        for i, s in enumerate(["A  0.17 m/s", "B  6 m/s", "C  100 m/s", "D  2400 m/s"])
                    ],
                ),
            ],
        )
        plan = dict(
            schema=1,
            id="scan",
            title="Scan test",
            questions=[dict(n=1, parts=[dict(letter="", pieces=[piece])])],
        )
        (self.folder / "scan.json").write_text(json.dumps(plan))
        self.cli("import", "scan.pdf", "--plan", "scan.json")
        self.cli("verify")
        saved = json.loads((self.out / "papers/scan/layout.json").read_text())
        self.assertIn("B  6 m/s", saved["pieces"]["q1-1-1"]["transcript"])


if __name__ == "__main__":
    unittest.main()
