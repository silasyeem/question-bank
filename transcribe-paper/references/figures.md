# Edit a Word diagram

In the browser, switch between the original crop and its traced SVG. Word exports a group of drawing objects. Select the group, then select a line or label within it. The Selection Pane lists the objects by name. You can also ungroup the drawing in Word.

The importer first tries the PDF paths, then measures shapes in the scan. It keeps isolated labels as text boxes. A symbol that overlaps a curve can remain an outline. When the recovered shapes fail the ink comparison, the exporter keeps the traced SVG paths as Word freeforms. Check the actual Word file for clipped labels and missing lines.

## Replace one figure

1. Open `papers/<id>/sections.json` in the bank. Locate the piece that contains the diagram.
2. Count only the `art` blocks in that piece's `layout.json` entry, starting at 1. To replace the first figure, add the following `figures` field to the piece. Keep the existing page and rectangle.
3. Run `python3 scripts/bank.py build --out BANK` from the skill folder. Replace `BANK` with the bank's path.
4. Open the bank, export a worksheet, and compare its Word diagram to the source. The browser preview continues to show the traced source.

```json
{
  "figures": {
    "1": {
      "title": "Speed against time",
      "size": [380, 205],
      "objects": [
        {"type": "grid", "box": [25, 29, 325, 179], "steps": [20, 10], "major": [5, 5]},
        {"type": "line", "name": "Time axis", "points": [25, 179, 333, 179], "width": 1, "end": "triangle"},
        {"type": "line", "name": "Speed trace", "points": [25, 179, 325, 29], "width": 1.4},
        {"type": "labels", "axis": "x", "positions": [25, 100, 175, 250, 325], "values": [0, 1, 2, 3, 4], "at": 194, "size": 11, "align": "center"},
        {"type": "labels", "axis": "y", "positions": [183, 108, 33], "values": [0, 4, 8], "at": 18, "size": 11, "align": "right"},
        {"type": "text", "text": "speed / m/s", "at": [17, 16], "size": 11},
        {"type": "text", "text": "time / s", "at": [339, 194], "size": 11}
      ]
    }
  }
}
```

## Match the crop

Use one coordinate system for every object. Set `size` to the width and height of the figure in points or pixels. The origin is the top left. Positive x goes right and positive y goes down. Match the crop's aspect ratio. List background objects first.

- Put each grid in a `box` of left, top, right and bottom coordinates. Set `steps` to the number of horizontal and vertical intervals. Set `major` to the number of intervals between heavy rules on each axis. Use `majorOffset` for an offset first rule. Each major rule prints at 0.60 pt in dark grey and each minor rule at 0.30 pt in light grey.
- Use `line` with two endpoints in a flat list. For a curve, use `plot` with a list of coordinate pairs. Set `dash` to `"dash"` or `"dot"`. Set `start` or `end` to `"arrow"` or `"triangle"` for an arrowhead.
- Use `rect`, `ellipse`, `triangle`, `rtTriangle`, `diamond` or `arc` with a `box`. Set `color` and `fill` to six-digit RGB strings. Use `width: 0` to omit the border.
- Place a `text` box at its baseline with `at`. Use `align` for left, center or right alignment. Set `bold` or `italic` to true as needed. Each entry in `labels` creates a separate text box.
- For an existing generated recipe, copy the object from the JSON file named by the block's `word` field into `figures` before making corrections. A rebuild regenerates the active files in `word-art/`. Follow the current `word` field if older variants are present. Move the entire bank folder together to preserve the paths.
