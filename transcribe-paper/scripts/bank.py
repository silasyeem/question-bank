"""Build a local exam bank. Run with --help for the paper and bank commands."""

import argparse
from pathlib import Path
import re
import shutil
import tempfile

import pymupdf as fitz

import layout
import publish
import sample
from sections import digest, pages_of, read, valid_id, validate, write


def plan_for(args):
    pdf = args.pdf
    slug = args.id or re.sub(r"[^a-z0-9]+", "-", pdf.stem.lower()).strip("-")
    valid_id(slug)
    with fitz.open(pdf) as doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("Use an unlocked PDF.")
        pages = pages_of(args.pages, len(doc))
        if getattr(args, "preview", None):
            args.preview.mkdir(parents=True, exist_ok=True)
            for number in pages:
                page = doc[number - 1]
                page.set_rotation(0)
                page.get_pixmap().save(args.preview / f"page-{number}.png")
    return dict(
        schema=1,
        id=slug,
        title=args.title or pdf.stem,
        source_sha256=digest(pdf),
        questions=layout.suggest(pdf, pages),
    )


def add(root, pdf, plan):
    validate(plan, pdf)
    target = root / "papers" / plan["id"]
    if target.exists():
        raise ValueError(f"{plan['id']} already exists. Edit {target / 'sections.json'} and run build.")
    if (
        root.exists()
        and any(p.name != ".DS_Store" for p in root.iterdir())
        and not (root / "manifest.json").exists()
    ):
        raise ValueError("Choose a new or empty folder, or an existing question bank.")
    plan["source_sha256"] = digest(pdf)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".import-") as tmp:
        folder = Path(tmp) / plan["id"]
        folder.mkdir()
        shutil.copyfile(pdf, folder / "source.pdf")
        write(folder / "sections.json", plan)
        publish.extract(folder, plan)
        publish.build(root, fresh=folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, help_text in [
        ("plan", "Suggest sections and optionally render page previews."),
        ("import", "Add one new PDF to a bank."),
        ("build", "Regenerate all outputs after editing sections.json."),
        ("verify", "Check all files and compare SVGs against the printed ink."),
        ("demo", "Create and verify a new bank with two example PDFs."),
    ]:
        action = commands.add_parser(command, help=help_text)
        if command in ("plan", "import"):
            action.add_argument("pdf", type=Path)
            action.add_argument("--id", help="Stable, lowercase paper ID, e.g. mechanics-1.")
            action.add_argument("--title", help="Display title.")
            action.add_argument("--pages", help="1-based question pages, e.g. 2-5,7.")
        if command == "import":
            action.add_argument("--plan", type=Path, help="Use the reviewed JSON instead of detection.")
        if command == "plan":
            action.add_argument(
                "--preview", type=Path, help="Folder for previews at one pixel per PDF point."
            )
        action.add_argument(
            "--out", type=Path, required=True, help="New JSON file." if command == "plan" else "Bank folder."
        )
    args = parser.parse_args()
    root = args.out.resolve()
    try:
        if args.command == "plan":
            if root.exists():
                raise ValueError("This plan already exists. Use a new filename to preserve corrections.")
            plan = plan_for(args)
            root.parent.mkdir(parents=True, exist_ok=True)
            write(root, plan)
            print(f"{root} • {len(plan['questions'])} suggested questions. Review the page boundaries.")
        if args.command == "import":
            if args.plan and (args.id or args.pages or args.title):
                raise ValueError("Edit the plan to change its ID, pages or title.")
            add(root, args.pdf, read(args.plan) if args.plan else plan_for(args))
        if args.command == "build":
            publish.build(root)
        if args.command == "demo":
            with tempfile.TemporaryDirectory() as tmp:
                for pdf, plan in sample.papers(Path(tmp)):
                    add(root, pdf, plan)
        if args.command in ("verify", "demo"):
            publish.verify(root)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(1, f"Could not {args.command} • {exc}\n")


if __name__ == "__main__":
    main()
