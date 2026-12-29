# Sections and transcription

A plan lists questions in reading order. Each question has ordered parts, each containing one or more rectangles called pieces. The import copies the plan to `papers/<id>/sections.json`. Make further edits there and run `build`. The original plan and generated `layout.json` are separate files.

## Example with an MCQ

```json
{
  "schema": 1,
  "id": "practice-1",
  "title": "Motion practice",
  "questions": [
    {
      "n": 1,
      "title": "Average speed",
      "chapters": ["Motion"],
      "subtopics": ["Speed"],
      "concepts": ["Distance", "Time"],
      "skills": ["Calculating a ratio"],
      "choices": {"A": "0.17 m/s", "B": "6 m/s", "C": "100 m/s", "D": "2400 m/s"},
      "key": "B",
      "answer": "B",
      "explanation": "Divide 120 m by 20 s to obtain 6 m/s.",
      "distractors": {"D": "Multiplying 120 by 20 gives 2400."},
      "parts": [{"letter": "", "pieces": [
        {"page": 1, "rect": [40, 62, 540, 133], "marker": [47, 69, 55, 86]}
      ]}]
    }
  ]
}
```

Use a stable lowercase `id` with letters, digits and hyphens. Each `n` must be a unique positive integer within the paper. For sections that restart numbering, assign distinct internal numbers and preserve the printed identifiers in the titles. Keep the generated `source_sha256` so a changed source is detected.

- `page` counts from 1. `rect` uses [left, top, right, bottom] in unrotated PDF points measured from the top left. The plan previews use one pixel per point. Exclude page furniture and adjacent questions.
- `marker` covers only the printed number, in page coordinates. The exporter replaces it with the worksheet number. Omit it on continuation pieces. `after` adds blank writing space in points below a piece. Preserve printed ruled lines in the crop.
- `stem` and `choices` add searchable text. To change what the student sees, edit `blocks` as described below.
- `answer` holds a proposed solution, `key` the printed answer if supplied. Omit an absent key. Add caveats to `warnings` as a list of strings. To confirm a proposal without a key, set `reviewed` to true after teacher review. Resolve any remaining warnings separately.
- The browser and Word teacher copies display notes. Store private comments outside the plan.

## Structured parts

Use a blank letter for shared material and one lowercase letter per selectable part. Omit `applies` to include a shared piece in every selection. Set it to e.g. `["a","b"]` to include it only when either part is selected. For questions with letters, put each answer, key, warning and explanation on the relevant part. Whole-question answers cannot be used with separately selectable parts. A part continuing onto another page has multiple pieces.

```json
{
  "n": 4,
  "parts": [
    {"letter": "", "pieces": [{"page": 2, "rect": [38, 70, 555, 250], "marker": [42, 74, 54, 88]}]},
    {"letter": "a", "answer": "2 m/s²", "pieces": [{"page": 2, "rect": [38, 252, 555, 430], "after": 28}]},
    {"letter": "b", "answer": "(i) 16 m. (ii) Area under the line.", "pieces": [
      {"page": 2, "rect": [38, 432, 555, 729]},
      {"page": 3, "rect": [38, 78, 555, 252]}
    ]}
  ]
}
```

## Correct a row or process an image-only paper

Automatic numbering assumes one left column with ascending numbers. For scans, two-column pages or unnumbered items, replace the suggested `questions` with reviewed rectangles. For a scan without a text layer the initial list can be empty. Transcribe from the page previews. Add a complete `blocks` list to each affected piece. Coordinates inside blocks are relative to the piece's top left, in points. Do not type the question number again.

```json
{
  "page": 1,
  "rect": [40, 70, 540, 320],
  "blocks": [
    {"type": "row", "y": 16, "size": 11, "cols": [
      {"x": 30, "runs": [["(a) ", "b"], ["Calculate the speed in m s", ""], ["−1", "^"], [".", ""]]},
      {"x": 461, "runs": [["[2]", ""]]}
    ]},
    {"type": "art", "x": 70, "y": 40, "width": 310, "height": 130},
    {"type": "row", "y": 236, "size": 11, "cols": [
      {"x": 290, "runs": [["speed = ..................................", ""]]}
    ]}
  ]
}
```

A row uses baseline `y`, font `size` and left-to-right columns. Each run contains text and flags. Combine `b` for bold, `i` for italic, `^` for superscript and `_` for subscript. An art block extracts its own SVG and source PNG. To move its labels in Word, add a [figure recipe](figures.md).

When correcting a single row, copy the other blocks from `layout.json`. Find the piece by `q<number>-<part index>-<piece index>`, using 1-based indices in document order. Retain only the type and coordinates for art blocks. The importer regenerates file paths. After `build`, inspect the corrected piece in both the browser and the downloaded Word file.
