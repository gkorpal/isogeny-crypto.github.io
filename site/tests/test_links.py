#!/usr/bin/env python3
"""Test the internal link check (site/tools/check_links.py) on the built site.

  make test-links     (runs: python3 site/tests/test_links.py docs, after make build)

The check must pass on the built site. Then each case copies the site to a
temporary folder, breaks one thing, and the check must fail with that case's
message, written as where, Error and Fix (wiki.message), which shows it can
catch the problem:

  missing page      a link to a page that doesn't exist
  missing anchor    a link to a heading a page doesn't have
  source link       a link still pointing at a page's .md source
  old .qmd link     a link written to a page's old .qmd name, as filters/links.lua
                    leaves it
  stylesheet        the stylesheet the pages load is gone
  script            the script the pages load is gone
  font              the maths font the stylesheet loads is gone
  search index      search.json is gone
  url reference     an attribute uses url(#...) for an id the page doesn't have
  outside the site  a relative link that climbs out of the site, to a file
                    that exists on this computer
  link elsewhere    a link to a site site/external-links.txt doesn't allow
  wrong page        a link listed as an exception, but on another page
  reference elsewhere  a link in the References to a site not allowed
  unused exception  an exception whose link is no longer on its page

Python standard library only. Written from scratch for the wiki.
"""
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
from check_links import check  # noqa: E402
from wiki import ROOT, read_messages  # noqa: E402

SITE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs"
# A change made to a copy of the built site.
Change = Callable[[Path], None]


def add_to_home(snippet: str) -> Change:
    def change(site: Path) -> None:
        home = site / "index.html"
        home.write_text(
            home.read_text(encoding="utf-8").replace("</main>", snippet + "</main>", 1),
            encoding="utf-8",
        )

    return change


def replace_in(page: str, old: str, new: str) -> Change:
    def change(site: Path) -> None:
        path = site / page
        text = path.read_text(encoding="utf-8")
        assert old in text, f"{old!r} not in {page}"
        path.write_text(text.replace(old, new), encoding="utf-8")

    return change


SIDH = "schemes/key-establishment/sidh.html"


def delete(*paths: str) -> Change:
    def change(site: Path) -> None:
        for pattern in paths:
            matches = list(site.glob(pattern))
            assert matches, f"nothing to delete at {pattern}"
            for p in matches:
                p.unlink()

    return change


# (label, change to the copy, text the check's message must contain)
CASES: list[tuple[str, Change, str]] = [
    (
        "missing page",
        add_to_home('<a href="schemes/key-establishment/nothere.html">x</a>'),
        "the link schemes/key-establishment/nothere.html points at a page that",
    ),
    (
        "missing anchor",
        add_to_home('<a href="schemes/key-establishment/sidh.html#nothere">x</a>'),
        "the link schemes/key-establishment/sidh.html#nothere points at a heading",
    ),
    (
        "source link",
        add_to_home('<a href="schemes/key-establishment/sidh.md">x</a>'),
        "the link schemes/key-establishment/sidh.md points at a page's source",
    ),
    (
        "old .qmd link",
        add_to_home('<a href="/schemes/key-establishment/sidh.qmd">x</a>'),
        "the link /schemes/key-establishment/sidh.qmd points at a file that",
    ),
    (
        "stylesheet",
        delete("css/style.css"),
        "the link css/style.css points at a file that",
    ),
    ("script", delete("js/site.js"), "the link js/site.js points at a file that"),
    ("font", delete("fonts/*.otf"), "the stylesheet loads ../fonts/"),
    ("search index", delete("search.json"), "search.json is missing"),
    (
        "url reference",
        add_to_home('<svg><rect fill="url(#nothere)"/></svg>'),
        "url(#nothere) points at an id the page doesn't have",
    ),
    (
        "outside the site",
        add_to_home('<a href="../' + "../" * 40 + 'etc/hostname">x</a>'),
        "points outside the site",
    ),
    (
        "link elsewhere",
        add_to_home('<a href="https://blog.example.org/attack">x</a>'),
        "index.md:\nError: the page links to https://blog.example.org/attack, a site",
    ),
    (
        "wrong page",
        add_to_home('<a href="https://sike.org/">x</a>'),
        "index.md:\nError: the page links to https://sike.org/",
    ),
    (
        "reference elsewhere",
        replace_in(
            SIDH,
            '<div id="refs"',
            '<div id="refs"><a href="https://blog.example.org/x">x</a></div><div',
        ),
        "schemes/key-establishment/sidh.md:\n"
        "Error: the page links to https://blog.example.org/x",
    ),
    (
        "unused exception",
        replace_in(SIDH, 'href="https://sike.org/"', 'href="#"'),
        "no built page has the link https://sike.org/ from "
        "schemes/key-establishment/sidh.md",
    ),
]


def main() -> None:
    if not (SITE / "index.html").exists():
        sys.exit(f"test_links: no built site in {SITE}; run `make build` first.")
    failures = 0
    count, problems = check(SITE)
    ok = not problems
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  the built site ({count} pages) passes")
    for p in problems:
        print(f"        {p}")
    for label, change, expected in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "site"
            shutil.copytree(SITE, copy)
            change(copy)
            _, problems = check(copy)
        ok = all(len(read_messages(p)) == 1 for p in problems) and any(
            expected in p for p in problems
        )
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        if not ok:
            print(
                f"        expected a problem containing {expected!r}; the check said:"
            )
            for p in problems or ["(nothing)"]:
                print(f"        {p}")
    if failures:
        sys.exit(f"{failures} link test(s) failed.")
    print("all link tests passed")


if __name__ == "__main__":
    main()
