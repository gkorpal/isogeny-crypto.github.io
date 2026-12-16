#!/usr/bin/env python3
"""Check the HTML of every built page (docs/, or the folder given).

  make test-html     (runs: python3 site/tests/test_html.py docs, after make build)

Each page must pass:

  doctype        it starts with <!DOCTYPE html>
  nesting        every element is closed, in order, inside <svg> and <math> too
  attributes     no attribute appears twice on one element
  elements       outside <svg> and <math>, only elements Pandoc's HTML writer
                 or the template produce (ELEMENTS below)
  scripts        only the template's two: the theme script in <head>, and site.js
  forms          a form, input or button only outside <main>: the template's
                 search box and switches, never a page's content
  event handlers no on... attribute anywhere
  link schemes   href and src are http, https, mailto, relative or #...;
                 never javascript:, data: and the like
  style          no style attribute, except what Pandoc writes itself: widths of
                 table columns and of ::: {.column width="50%"}, and the
                 alignment of table and MathML cells

Then each check runs on a page broken on purpose and must fail, which shows it
can catch the problem. Last, the build's reader is tested: HTML written in a
page must come out as text (pages are built without raw HTML), and a control
shows that plain Markdown would pass it through.

Python standard library only. Written from scratch for the wiki.
"""
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from html.parser import HTMLParser
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
from build import READER, ROOT  # noqa: E402

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs"
PANDOC = os.environ.get("PANDOC", "pandoc")
TEMPLATE = (TESTS.parent / "template.html").read_text(encoding="utf-8")
THEME = re.search(r"<head>.*?<script>(.*?)</script>", TEMPLATE, re.S)
if not THEME:
    sys.exit("test_html: site/template.html has no <script> in its <head>")
THEME_SCRIPT = THEME.group(1)
# {page's path in the site: its HTML}
Pages = dict[str, str]
# What a script element is: (in <head>, its src, its text)
Script = tuple[bool, str | None, str]

VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}
# What Pandoc's HTML5 writer and site/template.html produce, outside <svg> and
# <math>. Media (<video>, <audio>, <iframe>, <embed>, <object>) is left out on purpose.
ELEMENTS = {
    "html",
    "head",
    "body",
    "meta",
    "title",
    "link",
    "script",
    "div",
    "span",
    "p",
    "a",
    "br",
    "hr",
    "img",
    "figure",
    "figcaption",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "footer",
    "main",
    "nav",
    "aside",
    "section",
    "article",
    "ul",
    "ol",
    "li",
    "dl",
    "dt",
    "dd",
    "details",
    "summary",
    "em",
    "strong",
    "i",
    "b",
    "u",
    "s",
    "del",
    "ins",
    "mark",
    "small",
    "sub",
    "sup",
    "q",
    "cite",
    "code",
    "pre",
    "kbd",
    "samp",
    "var",
    "abbr",
    "dfn",
    "blockquote",
    "wbr",
    "table",
    "caption",
    "colgroup",
    "col",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "form",
    "input",
    "button",
    "svg",
    "math",
}
FORMS = {"form", "input", "button"}
SAFE_URL = re.compile(r"^(https?:|mailto:|#|/|\.|[\w%~-][^:]*$)", re.I)
PANDOC_STYLE = re.compile(
    r"^\s*(width:\s*[\d.]+%|text-align:\s*(left|right|center));?\s*$"
)


class Checker(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list[str] = []
        self.stack: list[str] = []
        self.foreign = 0  # depth inside <svg> or <math>
        self.scripts: list[Script] = []
        self.in_head = False
        self.in_script: Script | None = None  # the script being read

    def where(self) -> str:
        return f"line {self.getpos()[0]}"

    def start(
        self, tag: str, attrs: list[tuple[str, str | None]], closed: bool
    ) -> None:
        names = [n for n, _ in attrs]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            self.problems.append(
                f"{self.where()}: <{tag}> has {', '.join(twice)} more than once"
            )
        if not self.foreign and tag not in ELEMENTS:
            self.problems.append(
                f"{self.where()}: <{tag}> is not an element the wiki's pages use"
            )
        if tag in FORMS and "main" in self.stack:
            self.problems.append(f"{self.where()}: <{tag}> inside the page's content")
        for name, value in attrs:
            value = value or ""
            if name.startswith("on"):
                self.problems.append(
                    f"{self.where()}: <{tag}> has an event handler, {name}"
                )
            if (
                name in ("href", "src", "xlink:href", "action", "formaction")
                and value
                and not SAFE_URL.match(value.strip())
            ):
                self.problems.append(
                    f"{self.where()}: <{tag}> {name}={value[:40]!r} is not a safe link"
                )
            classes = (dict(attrs).get("class") or "").split()
            pandoc_style = tag in ("col", "th", "td", "mtd") or (
                tag == "div" and "column" in classes
            )
            if name == "style" and not (pandoc_style and PANDOC_STYLE.match(value)):
                self.problems.append(f"{self.where()}: <{tag}> has a style attribute")
        if tag == "script":
            self.in_script = (self.in_head, dict(attrs).get("src"), "")
        if tag == "head":
            self.in_head = True
        if tag in ("svg", "math"):
            self.foreign += 1
        if closed or (tag in VOID and not self.foreign):
            if tag in ("svg", "math"):
                self.foreign -= 1
            return
        self.stack.append(tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.start(tag, attrs, False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self.foreign and tag not in VOID:
            self.problems.append(f"{self.where()}: <{tag}/> written as self-closing")
        self.start(tag, attrs, True)

    def handle_data(self, data: str) -> None:
        if self.in_script is not None:
            head, src, text = self.in_script
            self.in_script = (head, src, text + data)

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID and not self.foreign:
            self.problems.append(
                f"{self.where()}: </{tag}> closes an element that has no end"
            )
            return
        if not self.stack or self.stack[-1] != tag:
            open_ = self.stack[-1] if self.stack else "nothing"
            self.problems.append(f"{self.where()}: </{tag}> while <{open_}> is open")
            if tag in self.stack:  # recover: close up to it
                while self.stack and self.stack.pop() != tag:
                    pass
            return
        self.stack.pop()
        if tag in ("svg", "math"):
            self.foreign -= 1
        if tag == "head":
            self.in_head = False
        if tag == "script" and self.in_script is not None:
            self.scripts.append(self.in_script)
            self.in_script = None


def check_page(text: str) -> list[str]:
    if not text.lstrip().lower().startswith("<!doctype html>"):
        problems = ["it does not start with <!DOCTYPE html>"]
    else:
        problems = []
    c = Checker()
    c.feed(text)
    c.close()
    problems += c.problems
    if c.stack:
        problems.append(
            f"elements never closed: {', '.join('<' + t + '>' for t in c.stack)}"
        )
    expected = [(True, None, THEME_SCRIPT)]
    scripts = [(head, src, body) for head, src, body in c.scripts]
    site_js = [
        s
        for s in scripts
        if s[1] and s[1].endswith("js/site.js") and not s[0] and not s[2].strip()
    ]
    theme = [s for s in scripts if s[0] and s[1] is None and s[2] == expected[0][2]]
    if len(scripts) != 2 or len(site_js) != 1 or len(theme) != 1:
        problems.append(
            f"its scripts are not exactly the template's two (found {len(scripts)})"
        )
    return problems


def check_site(pages: Pages) -> list[str]:
    problems = []
    for name, text in sorted(pages.items()):
        problems += [f"{name}: {p}" for p in check_page(text)]
    return problems


def broken(pages: Pages, old: str, new: str, count: int = 1) -> Pages:
    name = "index.html"
    text = pages[name]
    assert old in text, f"{old!r} not in {name}"
    return {**pages, name: text.replace(old, new, count)}


def in_main(snippet: str) -> Callable[[Pages], Pages]:
    return lambda pages: broken(pages, "</main>", snippet + "</main>")


CASES: list[tuple[str, Callable[[Pages], Pages], str]] = [
    ("doctype", lambda p: broken(p, "<!DOCTYPE html>", ""), "<!DOCTYPE html>"),
    ("nesting", in_main("<div><p>open</div>"), "while <p> is open"),
    (
        "never closed",
        lambda p: broken(p, "</body>", ""),
        "</html> while <body> is open",
    ),
    ("unclosed at end", lambda p: broken(p, "</html>", ""), "elements never closed"),
    ("stray end tag", in_main("</div>"), "</div> while"),
    ("svg nesting", in_main("<svg><g></svg>"), "</svg> while <g> is open"),
    ("attributes", in_main('<p class="a" class="b">x</p>'), "has class more than once"),
    ("elements", in_main("<marquee>x</marquee>"), "<marquee> is not an element"),
    (
        "iframe",
        in_main('<iframe src="https://example.com"></iframe>'),
        "<iframe> is not an element",
    ),
    ("scripts", in_main("<script>alert(1)</script>"), "not exactly the template's two"),
    ("forms", in_main("<input>"), "<input> inside the page's content"),
    (
        "event handlers",
        in_main('<span onclick="alert(1)">x</span>'),
        "event handler, onclick",
    ),
    (
        "link schemes",
        in_main('<a href="javascript:alert(1)">x</a>'),
        "is not a safe link",
    ),
    ("data link", in_main('<a href="data:text/html,x">x</a>'), "is not a safe link"),
    ("style", in_main('<span style="color: red">x</span>'), "has a style attribute"),
    (
        "column style",
        in_main('<div class="column" style="position: fixed">x</div>'),
        "has a style attribute",
    ),
]

RAW = "Text.\n\n<script>alert(1)</script>\n\n<b>bold</b> and `<i>raw</i>`{=html}\n"


def convert(reader: str) -> str:
    r = subprocess.run(
        [PANDOC, "--from", reader, "--to", "html5"],
        input=RAW,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    return r.stdout


def main() -> None:
    pages = {
        p.relative_to(OUT).as_posix(): p.read_text(encoding="utf-8")
        for p in OUT.rglob("*.html")
    }
    if not pages:
        sys.exit(f"test_html: no built site in {OUT}; run `make build` first.")
    failures = 0

    def report(ok: bool, label: str, details: Iterable[str] = ()) -> None:
        nonlocal failures
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for d in details:
            print(f"        {d}")

    problems = check_site(pages)
    report(not problems, f"every built page passes ({len(pages)} pages)", problems[:20])
    for label, change, expected in CASES:
        found = check_site(change(pages))
        report(
            any(expected in p for p in found),
            f"broken: {label}",
            (
                []
                if any(expected in p for p in found)
                else [f"expected {expected!r}; found:"] + found[:5]
            ),
        )

    out = convert(READER)
    leaked = [t for t in ("<script", "<b>", "<i>") if t in out]
    report(
        not leaked,
        "the build's reader shows HTML in a page as text",
        [f"passed through: {leaked}"] if leaked else [],
    )
    plain = convert("markdown")
    report(
        "<script" in plain and "<i>" in plain,
        "control: plain Markdown passes raw HTML through",
        (
            []
            if "<script" in plain
            else ["plain Markdown escaped it too, so the test above proves nothing"]
        ),
    )

    if failures:
        sys.exit(f"{failures} HTML test(s) failed.")
    print("all HTML tests passed")


if __name__ == "__main__":
    main()
