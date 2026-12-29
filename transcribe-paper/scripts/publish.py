"""Compile one set of reviewed sections into browser previews and Word fragments."""

import base64
from io import BytesIO
from itertools import count
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from lxml import etree
import numpy as np
from PIL import Image
import pymupdf as fitz

import layout
from objects import primitives
from proof import compare, render
from sections import TAGS, digest, notes, pieces, read, validate, write
import word

ASSETS = Path(__file__).resolve().parents[1] / "assets"
BROWSER_FILES = ("index.html", "app.js", "style.css", "jszip.min.js", "LICENSE.txt")


def extract(folder, plan):
    result = layout.extract(folder, plan)
    with fitz.open(folder / "source.pdf") as doc:
        for name, piece in pieces(plan):
            segment = result["pieces"][name]
            artwork = [b for b in segment["blocks"] if b["type"] == "art"]
            figures = piece.get("figures", {})
            unused = set(figures) - {str(i) for i in range(1, len(artwork) + 1)}
            if unused:
                raise ValueError(f"{name} has no figure numbered {sorted(unused)}.")
            for index, block in enumerate(artwork, 1):
                if str(index) in figures:
                    block["word"] = f"word-art/{name}-figure-{index}.json"
                    figure = figures[str(index)]
                    block["textboxes"] = sum(obj["type"] == "text" for obj in primitives(figure))
                    write(folder / block["word"], figure)
                else:
                    page = doc[piece["page"] - 1]
                    page.set_rotation(0)
                    word.prepare_art(folder, page, piece["rect"], block)
    write(folder / "layout.json", result)
    return result


def question(folder, plan, q, layouts, ids, report):
    slug = plan["id"]
    prefix = f"papers/{slug}/"
    output = dict(
        n=q["n"],
        id=f"{slug}/{q['n']}",
        title=q.get("title") or f"Question {q['n']}",
        stem=q.get("stem", ""),
        choices=q.get("choices", {}),
        parts=[],
        **notes(q),
    )
    output.update({key: q.get(key, []) for key in TAGS})
    structured = any(p["letter"] for p in q["parts"])
    if structured and any(q.get(field) for field in ("answer", "explanation", "key", "distractors")):
        raise ValueError(
            f"Q{q['n']} has selectable parts. Put each answer, key and explanation on its own part."
        )
    if not structured and not output["answer"]:
        output["warnings"].append("Answer pending review.")
    proposal = "Proposed solution. No printed key recorded."
    if output["answer"] and not q.get("key") and not q.get("reviewed"):
        output["warnings"].append(proposal)
    checks = list(output["warnings"])
    for i, part in enumerate(q["parts"], 1):
        letter = part["letter"]
        meta = notes(part)
        if letter and not meta["answer"]:
            meta["warnings"].append("Answer pending review.")
        if meta["answer"] and not part.get("key") and not (part.get("reviewed") or q.get("reviewed")):
            meta["warnings"].append(proposal)
        data = dict(letter=letter, pieces=[], **meta)
        if "applies" in part:
            data["applies"] = part["applies"]
        for j, piece in enumerate(part["pieces"], 1):
            name = f"q{q['n']}-{i}-{j}"
            segment = layouts[name]
            xml = word.piece_xml(folder, segment, ids, piece.get("after", 0))
            blocks = []
            for block in segment["blocks"]:
                if block["type"] == "art":
                    block = {**block, "svg": prefix + block["svg"]}
                blocks.append(block)
            data["pieces"].append(
                dict(
                    page=piece["page"],
                    png=prefix + segment["png"],
                    width=segment["width"],
                    height=segment["height"],
                    transcript=segment["transcript"],
                    blocks=blocks,
                    xml=xml,
                    fragment=name,
                )
            )
            meta["warnings"].extend(segment.get("issues", []))
        if letter:
            meta["answer"] = f"({letter}) " + (meta["answer"] or "Pending review")
        for note in meta["warnings"]:
            checks.append(f"({letter}) {note}" if letter else note)
        data["teacher"] = word.teacher_xml(meta)
        output["parts"].append(data)
    if checks:
        report.append(dict(id=output["id"], warnings=list(dict.fromkeys(checks))))
    output["teacher"] = word.teacher_xml(output)
    return output


def papers(root):
    folders = sorted(
        p.parent for p in (root / "papers").glob("*/sections.json") if not p.parent.name.startswith(".")
    )
    manifest = root / "manifest.json"
    if manifest.exists():
        missing = set(read(manifest)["proofs"]) - {f.name for f in folders}
        if missing:
            raise ValueError(f"Restore missing sections.json before rebuilding: {sorted(missing)}")
    return folders


def pack_word(folder, items):
    archive = BytesIO()
    with ZipFile(archive, "w") as parts:
        for q in items:
            for part in q["parts"]:
                for piece in part["pieces"]:
                    parts.writestr(ZipInfo(piece["fragment"]), piece.pop("xml"), compress_type=ZIP_DEFLATED)
    data = base64.b64encode(archive.getvalue()).decode("ascii")
    path = folder / "word.js.tmp"
    path.write_text(f'window.wordParts.set("{folder.name}","{data}");\n', encoding="ascii")
    return digest(path)


def build(root, fresh=None):
    bundle = word.template()
    with ZipFile(BytesIO(bundle)) as doc:
        frame = doc.read("word/document.xml").decode()
    bank = dict(template=base64.b64encode(bundle).decode("ascii"), papers=[])
    pending, ids, archives = [], count(1), {}
    folders = papers(root)
    if fresh:
        folders.append(fresh)
        folders.sort(key=lambda p: p.name)
    for folder in folders:
        plan = read(folder / "sections.json")
        validate(plan, folder / "source.pdf")
        if plan["id"] != folder.name:
            raise ValueError(f"Keep the paper ID equal to its folder name {folder.name}.")
        if fresh is None:
            material = extract(folder, plan)
        elif folder == fresh:
            material = read(folder / "layout.json")
        else:
            previous = read(folder / "proof.json")
            if previous["sections"] != digest(folder / "sections.json") or previous["layout"] != digest(
                folder / "layout.json"
            ):
                raise ValueError(f"Run build to incorporate edits to {folder.name} before adding papers.")
            material = read(folder / "layout.json")
        items = [question(folder, plan, q, material["pieces"], ids, pending) for q in plan["questions"]]
        for q in items:
            fragments = [v["xml"] for part in q["parts"] for v in part["pieces"]]
            fragments += [q["teacher"]] + [part["teacher"] for part in q["parts"]]
            etree.fromstring(frame.replace("__CONTENT__", "".join(fragments)).encode())
        archives[folder.name] = pack_word(folder, items)
        bank["papers"].append(dict(id=plan["id"], title=plan["title"], questions=items))
        if fresh is None or folder == fresh:
            proof = measure(folder, material)
            write(folder / "proof.json", proof)
    if not bank["papers"]:
        raise ValueError("Import a PDF before building the bank.")
    if fresh:
        (root / "papers").mkdir(exist_ok=True)
        fresh.rename(root / "papers" / fresh.name)
    for folder in papers(root):
        (folder / "word.js.tmp").replace(folder / "word.js")
    for name in BROWSER_FILES:
        shutil.copyfile(ASSETS / name, root / name)
    script = root / "bank.js.tmp"
    with script.open("w", encoding="utf-8") as f:
        f.write("window.BANK=")
        json.dump(bank, f, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        f.write(";\n")
    script.replace(root / "bank.js")
    write(root / "review.json", pending)
    write(
        root / "manifest.json",
        {
            "bank": digest(root / "bank.js"),
            "archives": archives,
            "proofs": {p.name: digest(p / "proof.json") for p in papers(root)},
        },
    )
    print(
        f"{root / 'index.html'} • {len(bank['papers'])} paper(s), "
        f"{sum(len(p['questions']) for p in bank['papers'])} question(s), {len(pending)} flagged"
    )


def measure(folder, material):
    hashes, scores = {}, {}
    for segment in material["pieces"].values():
        hashes[segment["png"]] = digest(folder / segment["png"])
        for art in segment["blocks"]:
            if art["type"] != "art":
                continue
            svg = folder / art["svg"]
            png = folder / "original-diagrams" / (svg.stem + ".png")
            for path in (svg, png, folder / art["word"]):
                hashes[path.relative_to(folder).as_posix()] = digest(path)
            with Image.open(png) as img:
                original = np.array(img.convert("L"))
            actual = render(svg.read_bytes(), original.shape[1], original.shape[0])
            scores[art["svg"]] = compare(original, actual)
    return dict(
        source=digest(folder / "source.pdf"),
        sections=digest(folder / "sections.json"),
        layout=digest(folder / "layout.json"),
        files=hashes,
        coverage=scores,
    )


def verify(root):
    manifest = read(root / "manifest.json")
    if manifest["bank"] != digest(root / "bank.js") or set(manifest["proofs"]) != {
        p.name for p in papers(root)
    }:
        raise ValueError("The offline bank changed. Rebuild and check the export.")
    for name in BROWSER_FILES:
        if not (root / name).is_file() or digest(ASSETS / name) != digest(root / name):
            raise ValueError(f"Rebuild to update {name}.")
    failed = []
    for folder in papers(root):
        proof = folder / "proof.json"
        if digest(folder / "word.js") != manifest["archives"][folder.name]:
            raise ValueError(f"{folder.name} Word archive changed. Rebuild.")
        if digest(proof) != manifest["proofs"][folder.name]:
            raise ValueError(f"{folder.name} proof changed. Rebuild.")
        material = read(folder / "layout.json")
        current = measure(folder, material)
        if current != read(proof):
            raise ValueError(f"{folder.name} inputs or outputs changed. Run build again.")
        for path, scores in current["coverage"].items():
            if min(scores) < 98:
                failed.append(f"{folder.name}/{path} {scores}")
        print(f"{folder.name} • {len(material['pieces'])} crops, {len(current['coverage'])} SVG comparisons")
    if failed:
        raise ValueError("Below 98% ink coverage in one or both directions\n" + "\n".join(failed))
    print("Checked source and asset hashes and rendered every SVG. Inspect the Word copies separately.")
