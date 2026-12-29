"""Two original practice papers that exercise the same path as a new import."""

from pathlib import Path

import pymupdf as fitz


def choices(pdf: Path):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((48, 82), "1", fontname="hebo")
        page.insert_text((76, 82), "A cyclist rides 120 m in 20 s. What is the average speed?")
        for i, label in enumerate(("0.17 m/s", "6 m/s", "100 m/s", "2400 m/s")):
            x = 76 + 114 * i
            page.insert_text((x, 116), chr(65 + i), fontname="hebo")
            page.insert_text((x + 16, 116), label)
        page.insert_text((48, 170), "2", fontname="hebo")
        page.insert_text((76, 170), "Which instrument measures the time taken for one lap?")
        for i, label in enumerate(("balance", "ruler", "stopwatch", "thermometer")):
            x = 76 + 114 * i
            page.insert_text((x, 204), chr(65 + i), fontname="hebo")
            page.insert_text((x + 16, 204), label)
        doc.save(pdf)


def graph(pdf: Path):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((48, 82), "1", fontname="hebo")
        page.insert_text((76, 82), "A trolley starts from rest. The graph shows how its speed changes.")
        for i in range(21):
            x = 150 + 15 * i
            colour = (0.37,) if i % 5 == 0 else (0.69,)
            width = 0.6 if i % 5 == 0 else 0.3
            page.draw_line((x, 130), (x, 280), color=colour, width=width)
            if i <= 10:
                y = 280 - i * 15
                page.draw_line((150, y), (450, y), color=colour, width=width)
        page.draw_line((150, 280), (450, 130), width=1.4)
        page.insert_text((142, 117), "speed / m/s")
        page.insert_text((456, 292), "time / s")
        for i in range(5):
            page.insert_text((147 + i * 75, 295), str(i))
        for i in range(1, 3):
            page.insert_text((136, 284 - i * 75), str(i * 4))
        page.insert_text(
            (76, 350),
            "(a)   Find the acceleration of the trolley.                                           [2]",
        )
        page.insert_text((104, 418), "acceleration = ....................................")
        page = doc.new_page()
        page.insert_text(
            (76, 92), "(b)   (i)   Calculate the distance travelled during the first four seconds.        [2]"
        )
        page.insert_text((104, 164), "distance = ....................................")
        page.insert_text(
            (104, 212), "(ii)  State how you obtained this distance from the graph.                    [1]"
        )
        page.insert_text((104, 251), "." * 130)
        doc.save(pdf)


def papers(folder):
    pdf = folder / "speed.pdf"
    choices(pdf)
    yield (
        pdf,
        {
            "schema": 1,
            "id": "speed",
            "title": "Speed and measurement",
            "questions": [
                dict(
                    n=1,
                    title="Average speed",
                    chapters=["Motion"],
                    subtopics=["Speed"],
                    concepts=["Distance", "Time"],
                    skills=["Calculating a ratio"],
                    answer="B",
                    key="B",
                    explanation="Divide 120 m by 20 s to obtain 6 m/s.",
                    choices={"A": "0.17 m/s", "B": "6 m/s", "C": "100 m/s", "D": "2400 m/s"},
                    distractors={
                        "A": "Reversing the ratio gives 20 ÷ 120 ≈ 0.17.",
                        "D": "Multiplying the values gives 120 × 20 = 2400.",
                    },
                    parts=[
                        dict(
                            letter="", pieces=[dict(page=1, rect=[40, 62, 540, 133], marker=[47, 69, 55, 86])]
                        )
                    ],
                ),
                dict(
                    n=2,
                    title="Timing a lap",
                    chapters=["Measurement"],
                    subtopics=["Instruments"],
                    concepts=["Elapsed time"],
                    skills=["Selecting an instrument"],
                    answer="C",
                    explanation="A stopwatch measures the interval between the start and finish.",
                    parts=[
                        dict(
                            letter="",
                            pieces=[dict(page=1, rect=[40, 148, 540, 221], marker=[47, 157, 55, 174])],
                        )
                    ],
                ),
            ],
        },
    )
    pdf = folder / "trolley.pdf"
    graph(pdf)
    objects = [
        {"type": "grid", "box": [25, 29, 325, 179], "steps": [20, 10], "major": [5, 5]},
        {"type": "line", "points": [25, 179, 325, 29], "width": 1.4, "name": "Speed trace"},
    ]
    labels = [(17, 16, "speed / m/s"), (331, 191, "time / s")]
    labels.extend((22 + i * 75, 194, str(i)) for i in range(5))
    labels.extend((11, 183 - i * 75, str(i * 4)) for i in range(1, 3))
    objects.extend({"type": "text", "at": [x, y], "text": text, "size": 11} for x, y, text in labels)
    stem = dict(
        page=1,
        rect=[40, 62, 540, 310],
        marker=[47, 69, 55, 86],
        blocks=[
            dict(
                type="row",
                y=20,
                size=11,
                cols=[
                    dict(
                        x=36,
                        runs=[["A trolley starts from rest. The graph shows how its speed changes.", ""]],
                    )
                ],
            ),
            dict(type="art", x=85, y=39, width=380, height=205),
        ],
        figures={"1": {"title": "Trolley speed", "size": [380, 205], "objects": objects}},
    )
    yield (
        pdf,
        {
            "schema": 1,
            "id": "trolley",
            "title": "Motion on a track",
            "questions": [
                dict(
                    n=1,
                    title="Reading a speed–time graph",
                    chapters=["Motion"],
                    subtopics=["Graph interpretation"],
                    concepts=["Acceleration", "Distance"],
                    skills=["Finding a gradient", "Calculating area"],
                    parts=[
                        dict(letter="", pieces=[stem]),
                        dict(
                            letter="a",
                            answer="2 m/s²",
                            key="2 m/s²",
                            explanation="Gradient = 8 ÷ 4 = 2 m/s².",
                            pieces=[dict(page=1, rect=[40, 330, 540, 437])],
                        ),
                        dict(
                            letter="b",
                            answer="(i) 16 m. (ii) Area under the line.",
                            explanation="The triangle has area ½ × 4 × 8 = 16 m.",
                            pieces=[dict(page=2, rect=[40, 70, 540, 270])],
                        ),
                    ],
                )
            ],
        },
    )
