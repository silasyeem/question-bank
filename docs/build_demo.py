"""Build a public preview using only the original sample generator."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "transcribe-paper/scripts/bank.py"
SITE = ROOT / "output/site"

INTRO = """<section class="demo wrap" aria-label="Try Question bank">
  <p><strong>Try the demo</strong> Pick questions from two sample papers and download both Word copies.</p>
  <a href="https://github.com/silasyeem/question-bank#1-set-up-once">Use your own papers ↗</a>
</section>"""
STYLE = """
.demo{display:flex;align-items:center;flex-wrap:wrap;gap:8px 20px;margin-bottom:20px;font-size:15px}
.demo strong{margin-right:8px;color:var(--accent)}
.demo a{margin-left:auto;text-decoration:underline;text-underline-offset:3px;color:var(--accent)}
@media(max-width:820px){.demo{font-size:14px}.demo a{margin-left:0}}
"""


def build():
    with tempfile.TemporaryDirectory() as scratch:
        bank = Path(scratch) / "example"
        subprocess.run([sys.executable, SCRIPT, "demo", "--out", bank], check=True)
        # Never publish a working bank, the PDF sources or review files.
        SITE.mkdir(parents=True, exist_ok=False)
        for pattern in (
            "LICENSE.txt", "app.js", "bank.js", "jszip.min.js",
            "papers/*/word.js", "papers/*/crops/*.png", "papers/*/diagrams/*.svg",
        ):
            for asset in bank.glob(pattern):
                dest = SITE / asset.relative_to(bank)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(asset, dest)
        html = (bank / "index.html").read_text(encoding="utf-8")
        if html.count("</header>") != 1:
            raise ValueError("Expected a single page header for the demo introduction.")
        html = html.replace("</header>", "</header>\n" + INTRO)
        html = html.replace("<title>Question bank</title>", "<title>Question bank · Teacher demo</title>")
        (SITE / "index.html").write_text(html, encoding="utf-8")
        css = (bank / "style.css").read_text(encoding="utf-8")
        (SITE / "style.css").write_text(css + STYLE, encoding="utf-8")


if __name__ == "__main__":
    build()
