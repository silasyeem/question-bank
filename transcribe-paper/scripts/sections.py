"""The editable plan is the source of truth for boundaries, corrections and notes."""

import hashlib
import json
import math
from pathlib import Path
import re

import pymupdf as fitz

TAGS = ("chapters", "subtopics", "concepts", "skills")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def valid_id(slug):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Choose an ID with lowercase letters, digits and single hyphens.")
    return slug


def pages_of(spec, count):
    if not spec:
        return list(range(1, count + 1))
    pages = []
    for item in spec.split(","):
        first, _, last = item.partition("-")
        start, stop = int(first), int(last or first)
        if not 1 <= start <= stop <= count:
            raise ValueError(f"Page range {item} falls outside pages 1–{count}.")
        pages.extend(range(start, stop + 1))
    if sorted(set(pages)) != pages:
        raise ValueError("List pages once, in ascending order.")
    return pages


def pieces(plan):
    for q in plan["questions"]:
        for i, part in enumerate(q["parts"], 1):
            for j, piece in enumerate(part["pieces"], 1):
                yield f"q{q['n']}-{i}-{j}", piece


def check_metadata(item, context):
    for key in (*TAGS, "warnings"):
        value = item.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError(f"{context} needs a list of strings for {key}.")
    for key in ("answer", "explanation", "title", "key", "stem"):
        if not isinstance(item.get(key, ""), str):
            raise ValueError(f"{context} needs a string for {key}.")
    for key in ("distractors", "choices"):
        mapping = item.get(key, {})
        if not isinstance(mapping, dict) or not all(isinstance(v, str) for v in mapping.values()):
            raise ValueError(f"{context} needs an object of letter and text pairs for {key}.")


def validate(plan, pdf: Path):
    if plan.get("schema") != 1 or not plan.get("questions"):
        raise ValueError("Set schema to 1 and supply question rectangles. See references/sections.md.")
    valid_id(plan["id"])
    if not plan["title"].strip():
        raise ValueError("A paper title is required.")
    if plan.get("source_sha256") and digest(pdf) != plan["source_sha256"]:
        raise ValueError("The PDF has changed. Check the source before using this plan.")
    numbers = set()
    for q in plan["questions"]:
        n = q["n"]
        if type(n) is not int or n <= 0 or n in numbers:
            raise ValueError(f"Use unique positive integer question numbers. Check {n}.")
        numbers.add(n)
        check_metadata(q, f"Q{n}")
        letters = [p["letter"] for p in q["parts"] if p["letter"]]
        if not q["parts"] or len(letters) != len(set(letters)):
            raise ValueError(f"Q{n} needs parts with distinct letters. Use one blank letter for an MCQ.")
        for part in q["parts"]:
            check_metadata(part, f"Q{n} {part['letter']}")
            if not re.fullmatch("[a-z]?", part["letter"]) or not part["pieces"]:
                raise ValueError(f"Check Q{n} part letters and pieces.")
            if "applies" in part and (
                part["letter"]
                or not isinstance(part["applies"], list)
                or not part["applies"]
                or not set(part["applies"]) <= set(letters)
            ):
                raise ValueError(f"Q{n} has invalid 'applies' letters.")
    with fitz.open(pdf) as doc:
        for name, piece in pieces(plan):
            pg = piece["page"]
            if type(pg) is not int or pg not in range(1, len(doc) + 1):
                raise ValueError(f"{name} references missing page {pg}.")
            page = doc[pg - 1]
            bounds = page.rect * page.derotation_matrix
            rect = fitz.Rect(piece["rect"])
            if rect.is_empty or not (bounds + (-0.1, -0.1, 0.1, 0.1)).contains(rect):
                raise ValueError(f"{name} rectangle {list(rect)} is outside page {pg} {list(bounds)}.")
            if "marker" in piece and len(piece["marker"]) != 4:
                raise ValueError(f"Check the marker rectangle in {name}.")
            after = piece.get("after", 0)
            if not math.isfinite(after) or after < 0:
                raise ValueError(f"Use a non-negative answer space for {name}.")


def notes(item):
    warnings = list(item.get("warnings", []))
    key, answer = item.get("key", "").strip(), item.get("answer", "").strip()
    if key and answer and key != answer:
        warnings.append(f"Printed key {key} differs from proposed answer {answer}.")
    if answer and answer in item.get("distractors", {}):
        raise ValueError(f"Remove the distractor explanation for the proposed answer {answer}.")
    return dict(
        answer=answer,
        explanation=item.get("explanation", ""),
        distractors=item.get("distractors", {}),
        warnings=warnings,
    )
