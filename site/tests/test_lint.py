#!/usr/bin/env python3
"""Test the lint rules for pages and references.bib.

  make test-lint     (runs: python3 site/tests/test_lint.py)

Each case copies the wiki's sources (references.bib, schemes.yml, index.md,
schemes/) to a temporary folder, changes one thing, and runs
site/tools/lint.py on the copy. A broken case must fail with its rule's
message, written as where, Error and Fix (wiki.message), with no line saying
Error:, Warning: or Fix: outside such a message; a control must pass, which
shows the rule doesn't catch good pages:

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
  page too large    a page over its size limit fails, with nothing else checked
  bib too large     references.bib over its size limit fails
  file too large    any file over the limit for one file fails
  unusual name      in a git repository, a .qmd file with an accented name
                    fails (git lists it unquoted)
  frontmatter field a frontmatter field other than title, subtitle, date fails
  frontmatter alias a frontmatter value written as a YAML alias (*a) fails
  bib url elsewhere a references.bib url to a site not allowed fails
  bib url listed    the same url passes once listed as an exception
  stale exception   an exception for a link no page has fails
  exception line    a line of site/external-links.txt without a reason fails

Then the tools that share lint's helpers must fail with a plain message, never
a traceback: on an answer from Crossref or IACR ePrint that can't be read, a
corrupt .github-profiles.json, and a git that fails.

Then crafted input, each under the page's size limit, on which a careless
regular expression takes time growing with the square of its length (minutes
at 100 KB): lint, and the helpers it shares with the other tools, must finish
within SLOW_SECONDS, without a traceback.

Python standard library only. Written from scratch for the wiki.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from collections.abc import Callable
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS.parent / "tools"), str(TESTS.parent)]
import add_scheme  # noqa: E402
import build  # noqa: E402
import github_profiles  # noqa: E402
import wiki  # noqa: E402
from format_bib import BibEntry, format_entry, parse  # noqa: E402
from new_page import page_text  # noqa: E402

ROOT = wiki.ROOT
LINT = TESTS.parent / "tools" / "lint.py"
SOURCES = [
    "references.bib",
    "schemes.yml",
    "index.md",
    "schemes",
    "site/external-links.txt",
]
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
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, dest / name)


# Lint takes about 0.1 s on the crafted input below; each careless pattern
# took 4 to 30 s on it.
SLOW_SECONDS = 3


def run_python(args: list[str]) -> tuple[int, str]:
    """(exit code, output) of Python running args; code -1 if it took longer
    than SLOW_SECONDS."""
    try:
        result = subprocess.run(
            [sys.executable, *args],
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            check=False,
            timeout=SLOW_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return -1, f"took longer than {SLOW_SECONDS} s"
    return result.returncode, result.stdout + result.stderr


def lint(root: Path) -> tuple[int, str]:
    return run_python([str(LINT), str(root)])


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


LINKS = "site/external-links.txt"
OTHER_URL = "https://blog.example.org/attack"


def append(rel: str, text: str) -> Change:
    """A change that adds text at the end of a file."""
    return lambda r: edit(r, rel, lambda t: t + text)


def big_file(root: Path) -> None:
    (root / "big.txt").write_text("x" * (wiki.MAX_FILE + 1), encoding="utf-8")


def unusual_name(root: Path) -> None:
    subprocess.run([wiki.GIT, "init", "-q"], cwd=root, check=True)
    shutil.copy(root / PAGE, root / "schemes/key-establishment/pok\u00e9.qmd")


def bib_url_elsewhere(root: Path) -> None:
    edit(
        root,
        "references.bib",
        lambda t: re.sub(r"url = \{[^}]*\}", f"url = {{{OTHER_URL}}}", t, count=1),
    )


def bib_url_listed(root: Path) -> None:
    bib_url_elsewhere(root)
    edit(root, LINKS, lambda t: t + f"link {OTHER_URL} references.bib A test.\n")


# (label, change to the copy, messages the output must hold; none: lint must
# pass; None: the messages the change returns)
CASES: list[tuple[str, Change, list[str] | None]] = [
    ("control", lambda r: None, []),
    (
        "draft",
        lambda r: edit(
            r, PAGE, lambda t: t.replace("\n---\n", "\ndraft: true\n---\n", 1)
        ),
        ["the frontmatter has draft:"],
    ),
    (
        "empty section",
        lambda r: edit(r, PAGE, section("Security Assumptions", "")),
        ["the section 'Security Assumptions' is empty"],
    ),
    (
        "TODO and text",
        lambda r: edit(
            r, PAGE, section("Scheme Design", "TODO\n\nThe public parameters are ...")
        ),
        ["the section 'Scheme Design' starts with TODO"],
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
        ["the Overview is still TODO"],
    ),
    (
        "Overview cite",
        lambda r: edit(r, PAGE, section("Overview", "An overview that cites nothing.")),
        ["the Overview doesn't cite the paper"],
    ),
    (
        "Progress prose",
        lambda r: edit(
            r, PAGE, section("Progress", "- **2022**: an attack.\n\nSome prose.")
        ),
        ["Progress holds only bullets"],
    ),
    (
        "Progress bullets",
        lambda r: edit(
            r,
            PAGE,
            section(
                "Progress",
                "- **2022**: a [result](https://sike.org/),\n  wrapped.\n\n"
                "  More on it.\n\n"
                "* **2023**: another.\n    - a detail.",
            ),
        ),
        [],
    ),
    (
        "bib layout",
        lambda r: [
            "replace the whole entry with this, exactly:\n" + misformat_first_entry(r)
        ],
        None,
    ),
    (
        "new page",
        lambda r: new_page(r),
        ["the Overview is still TODO", "Expanded Name"],
    ),
    ("new page written", lambda r: new_page(r, written=True), []),
    (
        "no fig-alt",
        lambda r: edit(r, PAGE, drop_alt),
        ["diagram 1 has no fig-alt"],
    ),
    (
        "fig-alt TODO",
        lambda r: edit(r, PAGE, todo_alt),
        ["the fig-alt of diagram 1 is still TODO"],
    ),
    (
        "indented diagram",
        lambda r: edit(r, PAGE, indented_diagram(None)),
        ["has no fig-alt"],
    ),
    ("indented alt", lambda r: edit(r, PAGE, indented_diagram("A line.")), []),
    (
        "page comment",
        lambda r: edit(r, PAGE, lambda t: t + "\n<!-- a note -->\n"),
        [
            "Error: the page has a comment, <!-- a note -->, which would show as "
            "text on the page.\nFix: delete that line."
        ],
    ),
    (
        "home comment",
        lambda r: edit(r, "index.md", lambda t: t + "\n<!-- a note -->\n"),
        ["index.md:", "the page has a comment, <!-- a note -->"],
    ),
    (
        ".qmd file",
        lambda r: shutil.copy(r / PAGE, r / "schemes/key-establishment/pike.qmd"),
        ["rename it to pike.md"],
    ),
    (
        "old disc key",
        lambda r: edit(
            r,
            "schemes.yml",
            lambda t: t.replace("disc: torsion=100,", "disc: r=100,", 1),
        ),
        [
            "the disc 'r=100' is not technique percentages",
            "with each of torsion, quaternion, group-action",
        ],
    ),
    (
        "page too large",
        append(PAGE, "\n" + "word " * (wiki.MAX_PAGE // 5)),
        ["over its size limit of 100 KB"],
    ),
    (
        "bib too large",
        append("references.bib", "\n% " + "x" * wiki.MAX_BIB + "\n"),
        ["references.bib:\nError: the file is", "over its size limit of 500 KB"],
    ),
    (
        "file too large",
        big_file,
        ["big.txt:\nError: the file is 1024 KB, over its size limit of 1024 KB"],
    ),
    (
        "unusual name",
        unusual_name,
        ["schemes/key-establishment/pok\u00e9.qmd:\nError: the page is a .qmd file"],
    ),
    (
        "frontmatter field",
        lambda r: edit(
            r, PAGE, lambda t: t.replace("\n---\n", "\ncontributors: Someone\n---\n", 1)
        ),
        [f"{PAGE}:5:\nError: the frontmatter can hold only title, subtitle, date"],
    ),
    (
        "frontmatter alias",
        lambda r: edit(
            r,
            PAGE,
            lambda t: re.sub(r"^subtitle: .*$", "subtitle: *a", t, count=1, flags=re.M),
        ),
        [
            "subtitle: the value starts with a sign",
            "Fix: put the value in double quotes.",
        ],
    ),
    (
        "bib url elsewhere",
        bib_url_elsewhere,
        [f"{OTHER_URL}, leaves the wiki", "site/external-links.txt"],
    ),
    (
        "bib url listed",
        bib_url_listed,
        [],
    ),
    (
        "stale exception",
        lambda r: edit(r, LINKS, lambda t: t + f"link {OTHER_URL} index.md A test.\n"),
        [f"index.md doesn't link to {OTHER_URL}, so the exception is not needed"],
    ),
    (
        "exception line",
        lambda r: edit(r, LINKS, lambda t: t + f"link {OTHER_URL} index.md\n"),
        ["the line is neither 'site HOST' nor 'link URL PAGE REASON'"],
    ),
]


# (label, change to the copy): lint must finish in time, without a traceback.
# Each adds 85 KB, which keeps the page under its size limit (100 KB).
SLOW: list[tuple[str, Change]] = [
    ("citation without ]", append(PAGE, "\n[" + "@" * 85000 + "\n")),
    ("comments never closed", append(PAGE, "\n" + "<!--" * 21000 + "\n")),
    (
        "heading with spaces",
        lambda r: edit(
            r,
            PAGE,
            lambda t: t.replace("## Progress", "## Progress" + " " * 85000 + "x"),
        ),
    ),
    ("diagram fences without }", append(PAGE, "\n" + "```{.tikz\n" * 8500)),
    (
        "frontmatter value with spaces",
        lambda r: edit(
            r,
            PAGE,
            lambda t: re.sub(
                r"^subtitle: .*$",
                'subtitle: "A' + " " * 85000 + 'B"',
                t,
                count=1,
                flags=re.M,
            ),
        ),
    ),
    ("bib entries never keyed", append("references.bib", "\n" + "@x{" * 28000 + "\n")),
]
# (label, Python code run in site/tools/): must finish in time. 200 KB: a
# title may be as long as references.bib's size limit.
SLOW_CODE: list[tuple[str, str]] = [
    ("wiki.clean, many <", "import wiki; wiki.clean('<' * 200000)"),
    ("wiki.apply_case, many <", "import wiki; wiki.apply_case('a', '<' * 200000)"),
]


def stray_lines(out: str) -> list[str]:
    """Lines saying Error:, Warning: or Fix: outside a message in the form
    wiki.message writes (where, Error or Warning, Fix)."""
    inside = {
        line for m in wiki.MESSAGE.finditer(out) for line in m.group(0).splitlines()
    }
    return [
        line
        for line in out.splitlines()
        if line.startswith(("Error:", "Warning:", "Fix:")) and line not in inside
    ]


def failure(run: Callable[[], object]) -> str:
    """The message run() stops with: a SystemExit's, or a URLError's (which the
    callers report as a network error); any other exception is a traceback."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stderr(out):
            run()
    except SystemExit as e:
        return f"{e.code} {out.getvalue()}"
    except urllib.error.URLError as e:
        return str(e)
    return "(it did not fail)"


def crossref_not_json() -> None:
    wiki.USE_CACHE = False
    with mock.patch.object(wiki, "fetch", lambda url: "<html>"):
        wiki.crossref_work("10.1/x")


def eprint_not_xml() -> None:
    with mock.patch.object(wiki, "fetch", lambda url: "<oai"):
        wiki.eprint_record("2026", "1")


def corrupt_profiles() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ".github-profiles.json"
        path.write_text("{", encoding="utf-8")
        build.profiles(path)


def profiles_without_git() -> None:
    with mock.patch.object(github_profiles, "GIT", "false"):
        github_profiles.main()


def year_not_a_year() -> None:
    argv = ["add_scheme.py", "2026/1", "X", "--list", "key-establishment"]
    argv += ["--disc", "torsion=100", "--year", "20x6"]
    with mock.patch.object(sys, "argv", argv):
        add_scheme.main()


# (label, what must fail, text its message must contain)
PLAIN: list[tuple[str, Callable[[], object], str]] = [
    (
        "Crossref answer not JSON",
        crossref_not_json,
        "Crossref's answer could not be read",
    ),
    ("ePrint answer not XML", eprint_not_xml, "IACR ePrint's answer could not be read"),
    ("corrupt profiles", corrupt_profiles, ".github-profiles.json can't be read"),
    ("profiles without git", profiles_without_git, "git can't read the history"),
    (
        "add-scheme, a year that isn't one",
        year_not_a_year,
        "'20x6' is not a four-digit year",
    ),
]


def check_plain() -> int:
    failures = 0
    for label, run, expected in PLAIN:
        message = failure(run)
        ok = expected in message
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  plain: {label}")
        if not ok:
            print(f"        expected {expected!r}; got: {message}")
    return failures


def check_slow() -> int:
    failures = 0
    for label, change in SLOW:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy_sources(root)
            change(root)
            code, out = lint(root)
        ok = code != -1 and "Traceback" not in out
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  slow: {label}")
        if not ok:
            print("        lint " + (out if code == -1 else "crashed:\n" + out))
    for label, code_text in SLOW_CODE:
        tools = str(TESTS.parent / "tools")
        code, out = run_python(
            ["-c", f"import sys; sys.path.insert(0, {tools!r}); {code_text}"]
        )
        ok = code == 0
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  slow: {label}")
        if not ok:
            print(f"        {out}")
    return failures


def main() -> None:
    failures = check_slow() if "--slow-only" in sys.argv else 0
    if "--slow-only" in sys.argv:
        sys.exit(1 if failures else 0)
    for label, change, wanted in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy_sources(root)
            returned = change(root)
            expected = (returned if wanted is None else wanted) or []
            code, out = lint(root)
        missing = [m for m in expected if m not in out]
        stray = stray_lines(out)
        ok = not stray and (
            (code == 0) if not expected else (code == 1 and not missing)
        )
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        if not ok:
            want = (
                "to write each problem as where, Error and Fix, not: " + stray[0]
                if stray
                else (
                    "to pass"
                    if not expected
                    else "to fail with: " + "; ".join(missing or expected)
                )
            )
            print(
                f"        expected lint {want}; it said:\n"
                + "\n".join("        " + line for line in out.splitlines())
            )
    failures += check_plain()
    failures += check_slow()
    if failures:
        sys.exit(f"{failures} lint test(s) failed.")
    print("all lint tests passed")


if __name__ == "__main__":
    main()
