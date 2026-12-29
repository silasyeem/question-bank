# Question bank

Use **`$transcribe-paper`** to turn a PDF into a searchable question bank. Pick questions across papers, or just part (b) with its shared diagram. Download editable student and teacher worksheets in Word.

The examples are original. Each person supplies their own papers. The browser runs locally and includes its own copy of JSZip. It needs no server or API key.

## Install in Codex

Accept the GitHub invitation and sign in to GitHub on the computer that will run Codex. Ask Codex to do the following.

> Use $skill-installer to install the transcribe-paper folder from https://github.com/silasyeem/question-bank/tree/main/transcribe-paper. This repository is private.

Alternatively, download the repository ZIP while signed in, extract it, and copy the **entire** `transcribe-paper` directory into `~/.codex/skills/` or the corresponding skills directory under `CODEX_HOME`. Keep `scripts`, `assets`, `references` and `requirements.txt` together. Restart Codex to load the skill.

Attach a paper in a working folder where you want the bank to live. Try this request.

> $transcribe-paper Add this PDF to my question bank. Keep the answer spaces, rebuild the graphs with movable labels, and flag any answers that need my review. Give me the offline bank and a sample worksheet.

For later papers, point Codex at the same bank folder. Use a unique ID for each paper. The skill guides the review, tagging and solving. The command-line tools extract layout and drawings and build the bank.

## Try it without an exam paper

Use Python 3.11 or later. The commands below run from the repository root in a macOS or Linux shell. On Windows use `.venv\Scripts\python.exe` in place of `.venv/bin/python`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r transcribe-paper/requirements.txt
.venv/bin/python transcribe-paper/scripts/bank.py demo --out demo
```

Open `demo/index.html` in a modern browser. Add **Average speed**, then add **(b)** under **Reading a speed–time graph**. Move the graph to the top of the worksheet. Download both copies. Both retain the graph and parts (i) and (ii). Only the teacher copy includes solutions.

The answer status filter finds missing answers and questions with warnings. Expand **Teacher notes** for the working. Give learners only the student DOCX. The bank folder contains source PDFs and teacher material.

## Import your own PDF

Use a new working directory outside the repository for personal material. Substitute your file path, page range and title. If all pages contain questions, omit `--pages`.

```sh
.venv/bin/python transcribe-paper/scripts/bank.py plan ../exam.pdf --id motion-1 --title "Motion 1" --pages 2-7 --preview ../previews --out ../motion-1.json
```

Check the proposed rectangles against the page previews. Review the first and last questions, page breaks, printed numbers and anything that belongs to multiple parts. [Edit the sections](transcribe-paper/references/sections.md) to fix boundaries and supply text for scans. Then run the import.

```sh
.venv/bin/python transcribe-paper/scripts/bank.py import ../exam.pdf --plan ../motion-1.json --out ../my-bank
.venv/bin/python transcribe-paper/scripts/bank.py verify --out ../my-bank
```

Open `../my-bank/index.html`. Use **Original** and **Text + SVG** to compare layouts. After import, edit `../my-bank/papers/motion-1/sections.json` for corrections, tags, solutions or [Word drawing recipes](transcribe-paper/references/figures.md). Rebuild, verify and reload the browser.

```sh
.venv/bin/python transcribe-paper/scripts/bank.py build --out ../my-bank
.venv/bin/python transcribe-paper/scripts/bank.py verify --out ../my-bank
```

## What to check

- The numbering detector assumes one column and ascending question numbers. For scans, multiple columns and unusual numbering, use explicit rectangles and reviewed transcription. The extractor works in greyscale. Check any question where colour carries information.
- `crops/` holds the original question images. `layout.json` contains the text, coordinates and diagram references. `diagrams/` and `original-diagrams/` pair each traced SVG with its PNG. `word-art/` holds editable figure definitions. `proof.json` records comparisons and file hashes.
- `verify` checks the saved inputs and browser assets, then renders every display SVG and compares ink in both directions. It requires at least 98% overlap within two pixels at 216 dpi. Inspect the Word file separately. Complex artwork can become freeform outlines. Use a figure recipe when a label or line needs to move independently.
- `review.json` lists pending checks. Enter confirmed changes in `sections.json`, then rebuild. Keep the bank folder together when moving it. Worksheet selections stay in the current browser if local storage is available.

## Run the checks

Run `.venv/bin/python -m unittest discover -s tests`. To exercise the browser downloads, first create the demo above, install Node.js and run these commands.

```sh
npm install --no-save --no-package-lock playwright
npx playwright install chromium
node tests/checkout.cjs demo
.venv/bin/python tests/inspect_checkout.py demo
```

The browser test checks offline browsing, filters, selection across papers, order, reload and both downloads. The document check inspects the exported files for native grid lines, movable labels, correct part selection and teacher-only answers. The bundled [JSZip](transcribe-paper/assets/jszip.min.js) file includes its MIT licence.
