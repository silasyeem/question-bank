"""Suggest editable page regions for single-column papers with numbered prompts."""

from collections import Counter
from itertools import pairwise
from pathlib import Path
import re

import numpy as np
import pymupdf as fitz

S = 3
NUMBER = re.compile(r"(?:Q(?:uestion)?\s*)?\(?([1-9]\d{0,3})[.):]?(?=$|\()", re.I)
LETTER = re.compile(r"\(?([a-z])[.)](?:\([ivx]+\))?$")
FOOTER = re.compile(r"^(?:\[?turn over|please turn|©|copyright|end of (?:the )?paper|page \d+\b)", re.I)


def gray(page, scale=S):
    image = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    return np.frombuffer(image.samples, dtype=np.uint8).reshape(image.height, image.width)


def rows(page):
    words = sorted(page.get_text("words"), key=lambda w: (w[1] + w[3]) / 2)
    line = []
    center = 0
    for word in words:
        mid = (word[1] + word[3]) / 2
        if line and mid - center > 4:
            yield sorted(line)
            line = []
        if not line:
            center = mid
        line.append(word)
    if line:
        yield sorted(line)


def boundaries(page, previous, expected, column, repeated):
    width, height = page.rect.width, page.rect.height
    start, stop = 0, height
    starts = []
    for line in rows(page):
        x, y, right, bottom, token, *_ = line[0]
        text = " ".join(word[4] for word in line)
        if y < height * 0.08 and (
            text in repeated or (text.isdigit() and x > width * 0.25) or text.lower().startswith("page ")
        ):
            start = max(start, bottom + 1)
            continue
        if y > height * 0.8 and (
            text in repeated or FOOTER.match(text) or (y > height * 0.92 and text.isdigit())
        ):
            stop = min(stop, y)
            continue
        if x > width * 0.32:
            continue
        following = 1
        if token.lower() in ("q", "question") and len(line) > 1:
            token += " " + line[1][4]
            right = line[1][2]
            following = 2
        number = NUMBER.match(token) if x < width * 0.25 else None
        marker = None
        if number and int(number[1]) > previous and (column is None or abs(x - column) < 16):
            end = right
            if number.end() < len(token):
                prefix = page.search_for(number[0], clip=fitz.Rect(x - 1, y - 1, right + 1, bottom + 1))
                if not prefix:
                    continue
                end = prefix[0].x1
            marker = [round(v, 2) for v in (x, y, end, bottom)]
            column = x if column is None else column
            previous = int(number[1])
            expected = "a"
            token = token[number.end() :] or (line[following][4] if len(line) > following else "")
        letter = LETTER.fullmatch(token)
        part = letter[1] if previous and letter and letter[1] == expected else ""
        if part:
            expected = chr(ord(part) + 1)
        if marker or part:
            starts.append((y, previous, part, marker))
    return start, stop, starts, column


def suggest(pdf: Path, pages: list[int]) -> list[dict]:
    questions = []
    column = None
    with fitz.open(pdf) as document:
        margins = Counter()
        for index in pages:
            page = document[index - 1]
            page.set_rotation(0)
            height = page.rect.height
            margins.update(
                {
                    " ".join(w[4] for w in row)
                    for row in rows(page)
                    if row[0][1] < 0.08 * height or row[0][1] > 0.90 * height
                }
            )
        repeated = {text for text, count in margins.items() if count > 1}
        for index in pages:
            page = document[index - 1]
            page.set_rotation(0)
            width, height = page.rect.width, page.rect.height
            previous, expected = 0, "a"
            if questions:
                previous = questions[-1]["n"]
                last = questions[-1]["parts"][-1]["letter"]
                if last:
                    expected = chr(ord(last) + 1)
            start, stop, starts, column = boundaries(page, previous, expected, column, repeated)
            if not starts and not questions:
                continue
            if starts and starts[0][0] <= start:
                start = 0
            ink = (gray(page, 1) < 220).sum(axis=1)
            breaks = [(int(start), 0, "", None)]
            for y, number, letter, marker in starts:
                cut = min(
                    range(max(0, int(y) - 6), min(len(ink), int(y) + 3)),
                    key=lambda i: (ink[i], abs(y - 2 - i)),
                )
                breaks.append((cut, number, letter, marker))
            breaks.append((int(stop), 0, "", None))
            for (top, n, letter, marker), (end, *_) in pairwise(breaks):
                lines = np.flatnonzero(ink[top:end] > 1)
                if not lines.size or not (n or questions):
                    continue
                if marker:
                    questions.append({"n": n, "parts": []})
                parts = questions[-1]["parts"]
                if marker or letter:
                    parts.append({"letter": letter, "pieces": []})
                first = int(max(top, top + lines[0] - 4))
                last = int(min(end, top + lines[-1] + 5))
                if marker:
                    first = min(first, int(marker[1]))
                    last = min(height, max(last, int(marker[3]) + 1))
                piece = {"page": index, "rect": [0, first, width, last]}
                if marker:
                    piece["marker"] = marker
                parts[-1]["pieces"].append(piece)
    return questions
