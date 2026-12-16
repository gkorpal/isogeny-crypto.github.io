#!/usr/bin/env python3
"""Test the lint rules for pages and references.bib.

  make test-lint     (runs: python3 site/tests/test_lint.py)

Each case copies the wiki's sources (references.bib, schemes.yml, index.md,
schemes/) to a temporary folder, changes one thing, and runs
site/tools/lint.py on the copy. A broken case must fail with its rule's
message; a control must pass, which shows the rule doesn't catch good pages:

  control           the copy unchanged passes
  draft             a page with `draft:` in its frontmatter fails
  empty section     a section with nothing in it fails
  TODO and text     a section that starts with TODO but holds other text fails
  TODO hints        a section of TODO paragraphs ("TODO", "TODO: ...") passes
  Overview TODO     an Overview that is still TODO fails
  Overview cite     an Overview that cites nothing fails
  Progress prose    a written Progress that is not a bullet list fails
  Progress bullets  a Progress of bullets, wrapped and nested, passes
  bib layout        a badly laid out entry fails, and is printed as it should be written
  new page          a page fresh from `make new-page` fails on its subtitle and Overview
  new page written  the same page passes once they are written
  no fig-alt        a diagram without fig-alt fails
  fig-alt TODO      a diagram whose fig-alt is TODO fails
  indented diagram  a diagram indented in a list, without fig-alt, fails
  indented alt      the same diagram with fig-alt passes
  page comment      a <!-- comment --> in a scheme page fails
  home comment      a <!-- comment --> in index.md fails
  .qmd file         a page left as .qmd (from the old instructions) fails
  old disc key      a disc written with a key that isn't a technique (r=100) fails

Python standard library only. Written from scratch for the wiki.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
import wiki  # noqa: E402
from format_bib import BibEntry, format_entry, parse  # noqa: E402
from new_page import page_text  # noqa: E402

ROOT = wiki.ROOT
LINT = TESTS.parent / "tools" / "lint.py"
SOURCES = ["references.bib", "schemes.yml", "index.md", "schemes"]
PAGE = "schemes/key-establishment/sidh.md"  # a page with every section written


# A change to the copy of the sources; it may return the messages lint must give.
Change = Callable[[Path], list[str] | None]
# A change to one file's text.
Edit = Callable[[str], str]


def copy_sources(dest: Path) -> None:
    for name in SOURCES:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dest / name)
        else:
            shutil.copy(src, dest / name)


def lint(root: Path) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(LINT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


def edit(root: Path, rel: str, change: Edit) -> None:
    path = root / rel
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")


def section(name: str, body: str) -> Edit:
    """A change that replaces the body of a page's `## name` section."""

    def put(m: re.Match[str]) -> str:
        return m.group(1) + "\n" + body + "\n\n"

    def change(text: str) -> str:
        new, n = re.subn(
            rf"(^## {name}[^\n]*\n).*?(?=^## |\Z)",
            put,
            text,
            count=1,
            flags=re.S | re.M,
        )
        assert n == 1, f"no section {name}"
        return new

    return change


def misformat_first_entry(root: Path) -> str:
    edit(
        root,
        "references.bib",
        lambda t: re.sub(r"\n  title = ", "\n      title = ", t, count=1),
    )
    entry = next(
        item
        for item in parse((ROOT / "references.bib").read_text(encoding="utf-8"))
        if isinstance(item, BibEntry)
    )
    return format_entry(entry)


def new_page(root: Path, written: bool = False) -> None:
    entries, _ = wiki.parse_schemes((ROOT / "schemes.yml").read_text(encoding="utf-8"))
    scheme = next(
        e
        for e in entries
        if not (
            ROOT / "schemes" / e["list"] / f"{wiki.normalize(e['name'])}.md"
        ).exists()
    )
    text = page_text(scheme, "2026-12-15")
    if written:
        text = text.replace(
            'subtitle: "Expanded Name"', 'subtitle: "A Written Subtitle"'
        )
        text = section("Overview", f"The scheme, as introduced in [@{scheme['bib']}].")(
            text
        )
    path = root / "schemes" / scheme["list"] / f"{wiki.normalize(scheme['name'])}.md"
    path.write_text(text, encoding="utf-8")


def drop_alt(text: str) -> str:
    new, n = re.subn(r'(```\{\.tikz) fig-alt="[^"]*"', r"\1", text, count=1)
    assert n == 1, "no diagram with fig-alt"
    return new


def todo_alt(text: str) -> str:
    new, n = re.subn(r'(```\{\.tikz fig-alt=")[^"]*"', r'\1TODO"', text, count=1)
    assert n == 1, "no diagram with fig-alt"
    return new


def indented_diagram(alt: str | None) -> Edit:
    header = f'{{.tikz fig-alt="{alt}"}}' if alt else "{.tikz}"
    return section(
        "Scheme Design",
        "1. A step with a diagram.\n\n   ```"
        + header
        + "\n   \\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}\n   ```",
    )


# (label, change to the copy, messages the output must hold; none: lint must
# pass; None: the messages the change returns)
CASES: list[tuple[str, Change, list[str] | None]] = [
    ("control", lambda r: None, []),
    (
        "draft",
        lambda r: edit(
            r, PAGE, lambda t: t.replace("\n---\n", "\ndraft: true\n---\n", 1)
        ),
        ["remove `draft:`"],
    ),
    (
        "empty section",
        lambda r: edit(r, PAGE, section("Security Assumptions", "")),
        ["section 'Security Assumptions' is empty"],
    ),
    (
        "TODO and text",
        lambda r: edit(
            r, PAGE, section("Scheme Design", "TODO\n\nThe public parameters are ...")
        ),
        ["section 'Scheme Design' is not yet written"],
    ),
    (
        "TODO hints",
        lambda r: edit(
            r,
            PAGE,
            section(
                "Scheme Design",
                "TODO\n\nTODO: the key generation,\nwrapped over two lines.",
            ),
        ),
        [],
    ),
    (
        "Overview TODO",
        lambda r: edit(r, PAGE, section("Overview", "TODO")),
        ["the Overview is required"],
    ),
    (
        "Overview cite",
        lambda r: edit(r, PAGE, section("Overview", "An overview that cites nothing.")),
        ["the Overview must cite the paper"],
    ),
    (
        "Progress prose",
        lambda r: edit(
            r, PAGE, section("Progress", "- **2022**: an attack.\n\nSome prose.")
        ),
        ["Progress holds bullets only"],
    ),
    (
        "Progress bullets",
        lambda r: edit(
            r,
            PAGE,
            section(
                "Progress",
                "- **2022**: a result,\n  wrapped.\n\n  More on it.\n\n"
                "* **2023**: another.\n    - a detail.",
            ),
        ),
        [],
    ),
    ("bib layout", lambda r: ["Write it exactly as", misformat_first_entry(r)], None),
    ("new page", lambda r: new_page(r), ["the Overview is required", "Expanded Name"]),
    ("new page written", lambda r: new_page(r, written=True), []),
    (
        "no fig-alt",
        lambda r: edit(r, PAGE, drop_alt),
        ["diagram 1 has no fig-alt text"],
    ),
    (
        "fig-alt TODO",
        lambda r: edit(r, PAGE, todo_alt),
        ["diagram 1: its fig-alt text is still TODO"],
    ),
    (
        "indented diagram",
        lambda r: edit(r, PAGE, indented_diagram(None)),
        ["has no fig-alt text"],
    ),
    ("indented alt", lambda r: edit(r, PAGE, indented_diagram("A line.")), []),
    (
        "page comment",
        lambda r: edit(r, PAGE, lambda t: t + "\n<!-- a note -->\n"),
        ["would show as text"],
    ),
    (
        "home comment",
        lambda r: edit(r, "index.md", lambda t: t + "\n<!-- a note -->\n"),
        ["would show as text"],
    ),
    (
        ".qmd file",
        lambda r: shutil.copy(r / PAGE, r / "schemes/key-establishment/pike.qmd"),
        ["rename it to .md"],
    ),
    (
        "old disc key",
        lambda r: edit(
            r,
            "schemes.yml",
            lambda t: t.replace("disc: torsion=100,", "disc: r=100,", 1),
        ),
        [
            "must be technique percentages",
            "the techniques are torsion, quaternion, group-action",
        ],
    ),
]


def main() -> None:
    failures = 0
    for label, change, wanted in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy_sources(root)
            returned = change(root)
            expected = (returned if wanted is None else wanted) or []
            code, out = lint(root)
        missing = [m for m in expected if m not in out]
        ok = (code == 0) if not expected else (code == 1 and not missing)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        if not ok:
            want = (
                "to pass"
                if not expected
                else "to fail with: " + "; ".join(missing or expected)
            )
            print(
                f"        expected lint {want}; it said:\n"
                + "\n".join("        " + line for line in out.splitlines())
            )
    if failures:
        sys.exit(f"{failures} lint test(s) failed.")
    print("all lint tests passed")


if __name__ == "__main__":
    main()
