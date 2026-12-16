#!/usr/bin/env python3
"""Accessibility checks of the built pages (docs/, or the folder given).
Target: WCAG 2.2, level AA. The colors are checked by test_colors.py.

  make test-accessibility
      (runs: python3 site/tests/test_accessibility.py docs, after make build)

Each page must pass:

  alt text       each diagram is role="img" with a label that is not TODO, each
                 <img> has alt, and any other <svg> is labeled or hidden (1.1.1)
  discs          each disc is labeled with its techniques (1.1.1, 1.4.1)
  headings       one <h1>, first; no level skipped going down; none empty (1.3.1)
  landmarks      the page has a language and a title unique on the site; one
                 <main>, which the skip link targets; each <nav> and <aside>
                 has its own label (1.3.1, 2.4.1, 2.4.2, 3.1.1)
  names          every link, button and input has a name (2.4.4, 4.1.2)
  link text      no link says only "here", "click here", "link", "more" (2.4.4)
  tables         each table has header cells (1.3.1)
  search status  the search box's result count is in a role="status" element
                 (4.1.3)
  diagram colors each color in a built diagram is black, white, a palette
                 color or a light tint of one (as filters/tikz.lua allows)

Then each check runs on a copy broken on purpose and must fail, which shows it
can catch the problem. What only a person can check (keyboard use, screen
readers, zoom, target sizes) is in MAINTAINING.md's manual checklist.

Python standard library only. Written from scratch for the wiki.
"""
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SITE = TESTS.parent
sys.path.insert(0, str(SITE))
from build import ROOT  # noqa: E402
from test_colors import TIKZ, hex_rgb, lua_palette  # noqa: E402

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs"
DISCS = SITE / "filters" / "discs.lua"

GENERIC_LINK_TEXT = {
    "here",
    "click here",
    "link",
    "this link",
    "more",
    "read more",
    "this",
}
# A tint holds at most this % of its color, as MAX_TINT in filters/tikz.lua.
MAX_TINT = 20
# {page's path in the site: its HTML}
Pages = dict[str, str]
Attrs = dict[str, str | None]


@dataclass
class Naming:
    """An element whose name is being collected from the text inside it."""

    kind: str  # a, button or h1 ... h6
    text: str
    href: str | None = None


# --- the page checks -----------------------------------------------------------


class Page(HTMLParser):
    """What the checks need from one page."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.lang: str | None = None
        self.title = ""
        self.headings: list[tuple[int, str]] = []  # (level, text)
        self.mains: list[str | None] = []  # ids
        self.landmarks: list[tuple[str, str | None]] = []  # (tag, aria-label)
        self.skip: str | None = None
        self.links: list[tuple[str | None, str]] = []  # (href, name)
        self.buttons: list[str] = []  # names
        self.inputs: list[str | None] = []  # labels
        self.svgs: list[str] = []  # problems found while reading svgs
        self.discs: list[str | None] = []  # aria-labels
        self.figures: list[tuple[str | None, str | None]] = []  # (role, aria-label)
        self.imgs: list[str | None] = []  # alt
        self.tables: list[int] = []  # number of th
        self.status = False
        self.stack: list[tuple[str, Attrs]] = []
        self.open: list[Naming] = []
        self.in_title = False
        self.feed(text)

    def inside(self, test: Callable[[str, Attrs], bool]) -> bool:
        return any(test(t, a) for t, a in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "title":
            self.in_title = True
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.open.append(Naming(tag, ""))
        if tag == "main":
            self.mains.append(a.get("id"))
        if tag in ("nav", "aside"):
            self.landmarks.append((tag, a.get("aria-label")))
        if tag == "a":
            if "skip" in (a.get("class") or "").split() and self.skip is None:
                self.skip = a.get("href")
            self.open.append(Naming("a", a.get("aria-label") or "", a.get("href")))
        if tag == "button":
            self.open.append(Naming("button", a.get("aria-label") or ""))
        if tag == "input":
            self.inputs.append(a.get("aria-label") or a.get("title"))
        self.content(tag, a)
        if tag not in (
            "meta",
            "link",
            "input",
            "img",
            "br",
            "hr",
            "col",
            "path",
            "circle",
            "rect",
            "use",
        ):
            self.stack.append((tag, a))

    def content(self, tag: str, a: Attrs) -> None:
        """Images, diagrams, tables and the search status."""
        if tag == "img":
            self.imgs.append(a.get("alt"))
            for item in self.open:
                item.text += a.get("alt") or ""
        if tag == "figure" and "tikz-diagram" in (a.get("class") or ""):
            self.figures.append((a.get("role"), a.get("aria-label")))
        if tag == "svg":
            self.svg(a)
        if tag == "table":
            self.tables.append(0)
        if tag == "th" and self.tables:
            self.tables[-1] += 1
        if a.get("role") == "status" and a.get("id") == "search-status":
            self.status = True

    def svg(self, a: Attrs) -> None:
        if "scheme-disc" in (a.get("class") or "").split():
            self.discs.append(a.get("aria-label"))
        hidden = a.get("aria-hidden") == "true"
        labeled = a.get("role") == "img" and (a.get("aria-label") or "").strip()
        in_img = self.inside(lambda t, x: x.get("role") == "img")
        if not (hidden or labeled or in_img):
            self.svgs.append(
                f"an <svg> (line {self.getpos()[0]}) is neither labeled nor hidden"
            )
        if labeled:
            for item in self.open:
                item.text += a.get("aria-label") or ""

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if self.open and self.open[-1].kind == tag:
            item = self.open.pop()
            name = " ".join(item.text.split())
            if tag == "a":
                self.links.append((item.href, name))
            elif tag == "button":
                self.buttons.append(name)
            else:
                self.headings.append((int(tag[1]), name))
            for outer in self.open:
                outer.text += " " + name
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        hidden = self.inside(
            lambda t, a: a.get("aria-hidden") == "true" or t == "annotation"
        )
        if not hidden:
            for item in self.open:
                item.text += data


def check_alt(page: Page) -> list[str]:
    problems = list(page.svgs)
    for i, (role, label) in enumerate(page.figures, 1):
        if role != "img" or not (label or "").strip():
            problems.append(
                f'diagram {i} has no text alternative (role="img" and an aria-label)'
            )
        elif re.match(r"\s*TODO\b", label or ""):
            problems.append(f"diagram {i}'s text alternative is still TODO")
    problems += ["an <img> has no alt" for alt in page.imgs if alt is None]
    return problems


def check_discs(page: Page, labels: set[str]) -> list[str]:
    problems = []
    for i, label in enumerate(page.discs, 1):
        parts = [p.strip() for p in (label or "").split(",") if p.strip()]
        names = [re.sub(r"\s+[\d.]+%$", "", p) for p in parts]
        if not parts or any(n not in labels for n in names):
            problems.append(f"disc {i} is not labeled with its techniques ({label!r})")
    return problems


def check_headings(page: Page) -> list[str]:
    h = page.headings
    if not h:
        return ["the page has no headings"]
    problems = []
    if h[0][0] != 1:
        problems.append(f"the first heading is <h{h[0][0]}>, not <h1>")
    if sum(1 for level, _ in h if level == 1) != 1:
        problems.append("the page does not have exactly one <h1>")
    for (a, ta), (b, tb) in zip(h, h[1:]):
        if b > a + 1:
            problems.append(f"<h{b}> {tb!r} follows <h{a}> {ta!r}: a level is skipped")
    problems += [f"an empty <h{level}>" for level, text in h if not text]
    return problems


def check_landmarks(page: Page, titles: list[str]) -> list[str]:
    problems = []
    if not (page.lang or "").strip():
        problems.append("<html> has no lang")
    title = " ".join(page.title.split())
    if not title:
        problems.append("the page has no <title>")
    elif titles.count(title) > 1:
        problems.append(f"the title {title!r} is used by another page too")
    if len(page.mains) != 1 or not page.mains[0]:
        problems.append("the page does not have exactly one <main> with an id")
    elif page.skip != f"#{page.mains[0]}":
        problems.append(f"the skip link points at {page.skip!r}, not #{page.mains[0]}")
    labels = [label for _, label in page.landmarks]
    for tag, label in page.landmarks:
        if not (label or "").strip():
            problems.append(f"a <{tag}> has no aria-label")
    dup = sorted({x for x in labels if x and labels.count(x) > 1})
    if dup:
        problems.append(f"landmarks share a label: {dup}")
    return problems


def check_names(page: Page) -> list[str]:
    problems = [
        f"a link to {href} has no name" for href, name in page.links if not name
    ]
    problems += ["a button has no name" for name in page.buttons if not name]
    problems += [
        "an input has no label" for label in page.inputs if not (label or "").strip()
    ]
    return problems


def check_link_text(page: Page) -> list[str]:
    return [
        f"a link to {href} says only {name!r}"
        for href, name in page.links
        if name.lower().strip(" .") in GENERIC_LINK_TEXT
    ]


def check_tables(page: Page) -> list[str]:
    return [
        f"table {i} has no header cells" for i, n in enumerate(page.tables, 1) if n == 0
    ]


def check_status(page: Page) -> list[str]:
    return (
        []
        if page.status
        else ['the search status (id="search-status", role="status") is missing']
    )


def disc_labels(discs: str) -> set[str]:
    return {label for label in re.findall(r'label\s*=\s*"([^"]*)"', discs)}


def check_diagram_colors(pages: Pages, lua: str) -> list[str]:
    allowed = {hex_rgb(h) for h in lua_palette(lua).values()} | {
        (0, 0, 0),
        (255, 255, 255),
    }

    def ok(c: tuple[int, int, int]) -> bool:
        if c in allowed:
            return True
        return any(
            all(abs(c[i] - (255 - (255 - base[i]) * p / 100)) <= 1.01 for i in range(3))
            for base in allowed
            for p in range(0, MAX_TINT + 1)
        )

    problems = []
    for name, text in sorted(pages.items()):
        for fig in re.findall(r'<figure class="tikz-diagram".*?</figure>', text, re.S):
            for h in sorted(
                set(re.findall(r"(?:fill|stroke)=['\"](#[0-9a-fA-F]{3,6})['\"]", fig))
            ):
                if not ok(hex_rgb(h)):
                    problems.append(
                        f"{name}: a diagram uses {h}, not a palette color or a light "
                        "tint of one"
                    )
    return problems


def check_pages(pages: Pages, discs: str, lua: str) -> dict[str, list[str]]:
    parsed = {name: Page(text) for name, text in pages.items()}
    titles = [" ".join(p.title.split()) for p in parsed.values()]
    labels = disc_labels(discs)
    results: dict[str, list[str]] = {
        k: []
        for k in (
            "alt text",
            "discs",
            "headings",
            "landmarks",
            "names",
            "link text",
            "tables",
            "search status",
            "diagram colors",
        )
    }
    for name, page in sorted(parsed.items()):
        for key, problems in (
            ("alt text", check_alt(page)),
            ("discs", check_discs(page, labels)),
            ("headings", check_headings(page)),
            ("landmarks", check_landmarks(page, titles)),
            ("names", check_names(page)),
            ("link text", check_link_text(page)),
            ("tables", check_tables(page)),
            ("search status", check_status(page)),
        ):
            results[key] += [f"{name}: {p}" for p in problems]
    results["diagram colors"] = check_diagram_colors(pages, lua)
    return results


# --- broken copies -------------------------------------------------------------


def edit(pages: Pages, name: str, old: str, new: str) -> Pages:
    assert old in pages[name], f"{old!r} not in {name}"
    return {**pages, name: pages[name].replace(old, new, 1)}


def first_with(pages: Pages, needle: str) -> str:
    return next(n for n, t in sorted(pages.items()) if needle in t)


def in_main(pages: Pages, snippet: str, name: str = "index.html") -> Pages:
    return edit(pages, name, "</main>", snippet + "</main>")


def title_of(text: str) -> str:
    m = re.search(r"<title>(.*?)</title>", text)
    assert m, "test_accessibility: a page has no <title>"
    return m.group(1)


def page_breaks(
    pages: Pages,
) -> list[tuple[str, str, Callable[[Pages], Pages], str]]:
    """(check, label, a change it must catch, part of the expected message)."""
    diagram = first_with(pages, 'class="tikz-diagram"')
    scheme = first_with(pages, "<h2 data-number=")
    other = next(n for n in sorted(pages) if n not in ("index.html", scheme))
    title = title_of(pages["index.html"])
    return [
        (
            "alt text",
            "diagram",
            lambda p: edit(p, diagram, 'role="img" aria-label="', 'data-x="'),
            "has no text alternative",
        ),
        (
            "alt text",
            "diagram TODO",
            lambda p: edit(
                p,
                diagram,
                'class="tikz-diagram" role="img" aria-label="',
                'class="tikz-diagram" role="img" aria-label="TODO ',
            ),
            "still TODO",
        ),
        (
            "alt text",
            "unlabeled svg",
            lambda p: in_main(p, "<svg><path d='M0 0'/></svg>"),
            "neither labeled nor hidden",
        ),
        ("alt text", "img", lambda p: in_main(p, '<img src="x.png">'), "has no alt"),
        (
            "discs",
            "disc",
            lambda p: edit(
                p,
                "index.html",
                'class="scheme-disc" viewBox="0 0 20 20" role="img" ' 'aria-label="',
                'class="scheme-disc" viewBox="0 0 20 20" role="img" '
                'aria-label="nonsense ',
            ),
            "not labeled with its techniques",
        ),
        (
            "headings",
            "skipped level",
            lambda p: edit(p, scheme, "</h2>", "</h2><h4>Deep</h4>"),
            "a level is skipped",
        ),
        (
            "headings",
            "two h1",
            lambda p: in_main(p, "<h1>Again</h1>"),
            "exactly one <h1>",
        ),
        (
            "headings",
            "empty",
            lambda p: edit(p, scheme, "</h2>", "</h2><h3></h3>"),
            "an empty <h3>",
        ),
        (
            "landmarks",
            "lang",
            lambda p: edit(p, "index.html", ' lang="en"', ""),
            "no lang",
        ),
        (
            "landmarks",
            "title",
            lambda p: edit(
                p,
                other,
                f"<title>{title_of(p[other])}</title>",
                f"<title>{title}</title>",
            ),
            "used by another page",
        ),
        (
            "landmarks",
            "skip link",
            lambda p: edit(
                p,
                "index.html",
                'class="skip" href="#content"',
                'class="skip" href="#nothere"',
            ),
            "the skip link points at",
        ),
        (
            "landmarks",
            "nav label",
            lambda p: edit(p, "index.html", 'aria-label="Site"', ""),
            "has no aria-label",
        ),
        (
            "landmarks",
            "shared label",
            lambda p: in_main(p, '<nav aria-label="Site"></nav>'),
            "share a label",
        ),
        (
            "names",
            "empty link",
            lambda p: in_main(p, '<a href="#content"></a>'),
            "has no name",
        ),
        (
            "names",
            "button",
            lambda p: in_main(p, "<button></button>"),
            "a button has no name",
        ),
        (
            "names",
            "input",
            lambda p: edit(p, "index.html", 'aria-label="Search the wiki"', ""),
            "no label",
        ),
        (
            "link text",
            "here",
            lambda p: in_main(p, '<a href="#content">here</a>'),
            "says only 'here'",
        ),
        (
            "tables",
            "no th",
            lambda p: in_main(p, "<table><tr><td>x</td></tr></table>"),
            "no header cells",
        ),
        (
            "search status",
            "status",
            lambda p: edit(p, "index.html", 'role="status"', ""),
            "search status",
        ),
        (
            "diagram colors",
            "red",
            lambda p: edit(p, diagram, "fill='#000'", "fill='#f00'"),
            "#f00, not a palette color",
        ),
    ]


def main() -> None:
    pages = {
        p.relative_to(OUT).as_posix(): p.read_text(encoding="utf-8")
        for p in OUT.rglob("*.html")
    }
    if not pages:
        sys.exit(f"test_accessibility: no built site in {OUT}; run `make build` first.")
    lua, discs = (f.read_text(encoding="utf-8") for f in (TIKZ, DISCS))
    failures = 0

    def report(ok: bool, label: str, details: Iterable[str] = ()) -> None:
        nonlocal failures
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for d in list(details)[:15]:
            print(f"        {d}")

    results = check_pages(pages, discs, lua)
    for key, problems in results.items():
        report(not problems, f"{key}: every page passes", problems)

    for key, label, change, expected in page_breaks(pages):
        found = check_pages(change(dict(pages)), discs, lua)[key]
        hit = any(expected in p for p in found)
        report(
            hit,
            f"broken: {key}, {label}",
            [] if hit else [f"expected {expected!r}; found:"] + found[:5],
        )

    if failures:
        sys.exit(f"{failures} accessibility test(s) failed.")
    print("all accessibility tests passed")


if __name__ == "__main__":
    main()
