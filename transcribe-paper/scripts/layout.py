"""Turn a paper's reviewed sections into source crops and editable layouts."""

from pathlib import Path

from PIL import Image
import pymupdf as fitz

from extract import cut, page_layers
from segment import S, suggest

__all__ = ["suggest", "extract"]


def extract(folder: Path, sections: dict) -> dict:
    for subdir in ("crops", "diagrams", "original-diagrams", "word-art"):
        (folder / subdir).mkdir(exist_ok=True)
    output = {}
    current = None
    with fitz.open(folder / "source.pdf") as book:
        for q in sections["questions"]:
            for i, part in enumerate(q["parts"], 1):
                for j, piece in enumerate(part["pieces"], 1):
                    name = f"q{q['n']}-{i}-{j}"
                    page = piece["page"]
                    if current != page:
                        layers = page_layers(book[page - 1])
                        current = page
                    bounds = [round(v * S) for v in piece["rect"]]
                    l, t, r, b = bounds
                    original = layers[0][t:b, l:r]
                    if not original.size or not (original < 220).any():
                        raise ValueError(f"Empty crop for {name} on page {page}. Check the rectangle.")
                    png = f"crops/{name}.png"
                    Image.fromarray(original).save(folder / png, compress_level=3)
                    output[name] = dict(png=png, **cut(folder, name, piece, layers, bounds))
    return {"pieces": output}
