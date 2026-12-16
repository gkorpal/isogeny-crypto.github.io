#!/usr/bin/env python3
"""Test the page layout of the built site (docs/, or the folder given).

  make test-layout   (runs: python3 site/tests/test_layout.py docs, after make build)

Each check runs on the built site and must pass. Then each runs again on a copy
of the site broken on purpose in the way that check guards against, and must
fail, which shows it can catch the problem:

  sitemap        sitemap.xml lists exactly the published pages, at SITE_URL
  robots         robots.txt points to the sitemap
  404            404.html exists; its links and assets start from the site root
  sidebar order  each list in the sidebar is sorted as build.sort_key sorts it,
                 and holds exactly that list's pages
  title maths    a title with maths keeps it (MathML) in the sidebar, breadcrumb
                 and heading
  home           the home page has "On this page" and no numbered headings or
                 breadcrumb
  numbering      scheme pages number their headings 1, 2, 2.1, ...; References
                 has no number
  breadcrumb     each scheme page has "List › Page", the list linking to its
                 home-page list
  narrow screens each page also has the page links for narrow screens, at its
                 end
  unique ids     no id appears twice on a page
  search         search.json covers every page; each entry links to a page and
                 anchor that exist, and holds no TeX and no heading numbers
  scroll boxes   every display formula sits in a scroll box
  menu           without JavaScript the sidebar is shown on narrow screens: the
                 stylesheet hides it, and shows the Menu button that opens it,
                 only under @media (scripting: enabled)
  search box     without JavaScript the search box, which site.js runs, is hidden:
                 the stylesheet hides it under @media (scripting: none)

Python standard library only. Written from scratch for the wiki.
"""
import json
import re
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
from build import ROOT, SECTIONS, out_path, pages, sort_key, title  # noqa: E402
from wiki import SITE_URL  # noqa: E402

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs"
PUBLISHED = pages()
HOME = "index.html"
SCHEMES = [out_path(p).as_posix() for p in PUBLISHED if p.name != "index.md"]


@dataclass(frozen=True)
class Site:
    """The built site, as the checks read it."""

    pages: dict[str, str]  # {path in the site: HTML}
    sitemap: str
    robots: str
    search: list[dict[str, str]]  # search.json
    css: str


def load() -> Site:
    if not (OUT / "sitemap.xml").exists():
        sys.exit(f"test_layout: no built site in {OUT}; run `make build` first.")
    return Site(
        pages={
            p.relative_to(OUT).as_posix(): p.read_text(encoding="utf-8")
            for p in OUT.rglob("*.html")
        },
        sitemap=(OUT / "sitemap.xml").read_text(encoding="utf-8"),
        robots=(OUT / "robots.txt").read_text(encoding="utf-8"),
        search=json.loads((OUT / "search.json").read_text(encoding="utf-8")),
        css=(OUT / "css" / "style.css").read_text(encoding="utf-8"),
    )


class Ids(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.ids += [v for k, v in attrs if k == "id" and v is not None]


def sidebar_lists(text: str) -> dict[str, list[str]]:
    """{list label: [href, ...]} from a page's sidebar."""
    nav = text[text.find('<nav id="sidebar"') :]
    nav = nav[: nav.find("</nav>")]
    return {
        label: re.findall(r'<li><a href="([^"]+)"', body)
        for label, body in re.findall(
            r"<details open>\s*<summary>(.*?)</summary>(.*?)</details>", nav, re.S
        )
    }


def headings(text: str) -> list[tuple[str, str, str]]:
    """(level, attributes, inner HTML) of each h2 and h3 in <main>."""
    main = text[text.find("<main") : text.find("</main>")]
    return re.findall(r"<h([23])([^>]*)>(.*?)</h\1>", main, re.S)


# --- the checks: each takes the site and returns its problems ----------------


def check_sitemap(site: Site) -> list[str]:
    found = sorted(re.findall(r"<loc>(.*?)</loc>", site.sitemap))
    want = sorted(SITE_URL + out_path(p).as_posix() for p in PUBLISHED)
    if found == want:
        return []
    missing, extra = sorted(set(want) - set(found)), sorted(set(found) - set(want))
    return [f"sitemap.xml: missing {missing}, extra {extra}, or a URL twice"]


def check_robots(site: Site) -> list[str]:
    return (
        []
        if f"Sitemap: {SITE_URL}sitemap.xml" in site.robots
        else ["robots.txt: no Sitemap line"]
    )


def check_404(site: Site) -> list[str]:
    text = site.pages.get("404.html")
    if text is None:
        return ["404.html is missing"]
    problems = [
        f"404.html: '{u}' does not start from the site root"
        for u in re.findall(r'(?:href|src)="([^"]+)"', text)
        if not re.match(r"(https?:|mailto:|#|/)", u)
    ]
    if "Edit this page" in text:
        problems.append("404.html: has an 'Edit this page' link")
    return problems


def check_sidebar_order(site: Site) -> list[str]:
    problems = []
    for section, label in SECTIONS:
        entries = sorted(
            (p for p in PUBLISHED if p.parent.name == section), key=sort_key
        )
        want = [out_path(p).as_posix() for p in entries]
        for name, text in site.pages.items():
            root = "/" if name == "404.html" else "../" * name.count("/")
            found = [h[len(root) :] for h in sidebar_lists(text).get(label, [])]
            if found != want:
                problems.append(
                    f"{name}: sidebar list '{label}' is {found}, expected {want}"
                )
    return problems


def check_title_maths(site: Site) -> list[str]:
    problems = []
    for page in PUBLISHED:
        if "$" not in title(page):
            continue
        name = out_path(page).as_posix()
        text = site.pages[name]
        link = re.search(
            rf'<li><a href="[^"]*{re.escape(name)}"[^>]*>(.*?)</a></li>',
            site.pages[HOME],
            re.S,
        )
        crumb = re.search(r'<nav class="breadcrumb".*?</nav>', text, re.S)
        h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
        for what, m in [("sidebar", link), ("breadcrumb", crumb), ("heading", h1)]:
            if not m or "<math" not in m.group(0):
                problems.append(f"{name}: the title in the {what} has lost its maths")
    return problems


def check_home(site: Site) -> list[str]:
    text = site.pages[HOME]
    problems = []
    if "<h2>On this page</h2>" not in text:
        problems.append("index.html: no 'On this page' list")
    if "header-section-number" in text:
        problems.append("index.html: headings are numbered")
    if 'class="breadcrumb"' in text:
        problems.append("index.html: has a breadcrumb")
    return problems


def check_numbering(site: Site) -> list[str]:
    problems = []
    for name in SCHEMES:
        counts = [0, 0]
        for level, attrs, inner in headings(site.pages[name]):
            title = re.sub(r"<[^>]+>", "", inner).strip()
            if 'class="unnumbered"' in attrs:
                if title != "References":
                    problems.append(f"{name}: '{title}' is not numbered")
                continue
            if title == "References":
                problems.append(f"{name}: References is numbered")
            if level == "2":
                counts = [counts[0] + 1, 0]
                want = str(counts[0])
            else:
                counts[1] += 1
                want = f"{counts[0]}.{counts[1]}"
            m = re.search(r'class="header-section-number">([\d.]+)</span>', inner)
            if not m or m.group(1) != want:
                problems.append(f"{name}: '{title}' should be numbered {want}")
    return problems


def check_breadcrumb(site: Site) -> list[str]:
    problems = []
    for page in PUBLISHED:
        if page.name == "index.md":
            continue
        name = out_path(page).as_posix()
        crumb = re.search(
            r'<nav class="breadcrumb" aria-label="Breadcrumb">(.*?)</nav>',
            site.pages[name],
            re.S,
        )
        want = f'href="../../index.html#{page.parent.name}"'
        if (
            not crumb
            or want not in crumb.group(1)
            or 'aria-current="page"' not in crumb.group(1)
        ):
            problems.append(
                f"{name}: no breadcrumb linking to its list on the home page"
            )
    return problems


def check_narrow(site: Site) -> list[str]:
    problems = []
    for name, text in site.pages.items():
        end = re.search(
            r'<ul class="page-actions page-actions-end">(.*?)</ul>', text, re.S
        )
        if (
            not end
            or "Report an issue" not in end.group(1)
            or (name != "404.html" and "Edit this page" not in end.group(1))
        ):
            problems.append(f"{name}: no page links at the end of the page")
    return problems


def check_unique_ids(site: Site) -> list[str]:
    problems = []
    for name, text in site.pages.items():
        twice = [i for i, n in Counter(Ids(text).ids).items() if n > 1]
        if twice:
            problems.append(f"{name}: ids used more than once: {twice}")
    return problems


def check_search(site: Site) -> list[str]:
    problems = []
    ids = {name: set(Ids(text).ids) for name, text in site.pages.items()}
    covered: set[str] = set()
    for e in site.search:
        name, _, anchor = e["url"].partition("#")
        covered.add(name)
        if name not in ids or (anchor and anchor not in ids[name]):
            problems.append(f"search.json: {e['url']} does not exist")
        if re.search(r"\\[A-Za-z]", e["text"]):
            problems.append(f"search.json: {e['url']} holds TeX")
        if re.match(r"\d", e["section"]):
            problems.append(
                f"search.json: {e['url']}: section '{e['section']}' starts with its "
                "number"
            )
    missing = {out_path(p).as_posix() for p in PUBLISHED} - covered
    if missing:
        problems.append(f"search.json: no entries for {sorted(missing)}")
    return problems


def check_scroll(site: Site) -> list[str]:
    problems = []
    for name, text in site.pages.items():
        bare = len(re.findall(r'<math display="block"', text)) - len(
            re.findall(
                r'<span\s+class="scroll display-math"><math display="block"', text
            )
        )
        if bare:
            problems.append(f"{name}: {bare} display formula(s) outside a scroll box")
    return problems


def css_rules(css: str) -> list[tuple[str, str, str]]:
    """(media query or "", selector, declarations) for each rule of a stylesheet
    with at most one level of @media, as style.css is."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = []
    for media, body in re.findall(r"@media([^{]*)\{((?:[^{}]*\{[^{}]*\})*\s*)\}", css):
        rules += [
            (media.strip(), sel.strip(), decl)
            for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", body)
        ]
    top = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    rules += [
        ("", sel.strip(), decl)
        for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", top)
    ]
    return rules


def check_menu(site: Site) -> list[str]:
    problems = []
    for media, selector, decl in css_rules(site.css):
        m = re.search(r"display:\s*([a-z-]+)", decl)
        display = m.group(1) if m else None
        hides_sidebar = (
            re.search(r"(^|,)\s*\.sidebar\s*(,|$)", selector) and display == "none"
        )
        shows_button = ".nav-toggle" in selector and display not in (None, "none")
        if (hides_sidebar or shows_button) and "scripting: enabled" not in media:
            where = f" (@media {media})" if media else ""
            problems.append(
                f"style.css: '{selector}' {{{decl.strip()}}} applies without "
                f"JavaScript{where}"
            )
    return problems


def check_search_box(site: Site) -> list[str]:
    hidden = any(
        "scripting: none" in media
        and re.search(r"(^|,)\s*\.search\s*(,|$)", selector)
        and re.search(r"display:\s*none", decl)
        for media, selector, decl in css_rules(site.css)
    )
    return (
        []
        if hidden
        else [
            "style.css: the search box shows without JavaScript, where it does "
            "nothing; hide .search under @media (scripting: none)"
        ]
    )


# --- the broken copies: each breaks what one check guards ------------------------


def edit(site: Site, name: str, old: str | re.Pattern[str], new: str) -> Site:
    """A copy of the site with one change to one page; the change must apply."""
    text = site.pages[name]
    found = old in text if isinstance(old, str) else old.search(text)
    assert (
        found
    ), f"test_layout: the broken case for {name} no longer applies; update it"
    changed = (
        text.replace(old, new, 1)
        if isinstance(old, str)
        else old.sub(new, text, count=1)
    )
    return replace(site, pages={**site.pages, name: changed})


def swap_first_two_sidebar_items(site: Site) -> Site:
    text = site.pages[HOME]
    items = re.findall(r"<li><a href=[^\n]*</li>", text[text.find("<details open>") :])
    return edit(site, HOME, items[0] + "\n" + items[1], items[1] + "\n" + items[0])


def maths_page() -> str:
    return next(out_path(p).as_posix() for p in PUBLISHED if "$" in title(p))


def display_maths_page(site: Site) -> str:
    return next(n for n, t in site.pages.items() if '<math display="block"' in t)


# (label, the check, a change to the site it must catch)
CHECKS: list[tuple[str, Callable[[Site], list[str]], Callable[[Site], Site]]] = [
    (
        "sitemap",
        check_sitemap,
        lambda s: replace(
            s, sitemap=s.sitemap.replace(SITE_URL + SCHEMES[0], SITE_URL + "404.html")
        ),
    ),
    (
        "robots",
        check_robots,
        lambda s: replace(s, robots="User-agent: *\n"),
    ),
    (
        "404",
        check_404,
        lambda s: edit(s, "404.html", 'href="/css/style.css"', 'href="css/style.css"'),
    ),
    ("sidebar order", check_sidebar_order, swap_first_two_sidebar_items),
    (
        "title maths",
        check_title_maths,
        lambda s: edit(
            s, maths_page(), re.compile(r"<h1>.*?</h1>", re.S), "<h1>k-SIDH</h1>"
        ),
    ),
    ("home", check_home, lambda s: edit(s, HOME, "<h2>On this page</h2>", "")),
    (
        "numbering",
        check_numbering,
        lambda s: edit(s, SCHEMES[0], 'class="unnumbered"', ""),
    ),
    (
        "breadcrumb",
        check_breadcrumb,
        lambda s: edit(
            s, SCHEMES[0], re.compile(r'<nav class="breadcrumb".*?</nav>', re.S), ""
        ),
    ),
    (
        "narrow screens",
        check_narrow,
        lambda s: edit(
            s,
            SCHEMES[0],
            '<ul class="page-actions page-actions-end">',
            '<ul class="page-actions">',
        ),
    ),
    (
        "unique ids",
        check_unique_ids,
        lambda s: edit(
            s,
            SCHEMES[0],
            "<h2>On this page</h2>",
            '<h2 id="overview">On this page</h2>',
        ),
    ),
    (
        "search",
        check_search,
        lambda s: replace(
            s,
            search=s.search
            + [
                {
                    "page": "x",
                    "subtitle": "",
                    "section": "Overview",
                    "url": SCHEMES[0] + "#no-such-section",
                    "text": "x",
                }
            ],
        ),
    ),
    (
        "scroll boxes",
        check_scroll,
        lambda s: edit(
            s,
            display_maths_page(s),
            re.compile(r'<span\s+class="scroll display-math"><math'),
            "<span><math",
        ),
    ),
    (
        "menu",
        check_menu,
        lambda s: replace(s, css=s.css.replace(" and (scripting: enabled)", "", 1)),
    ),
    (
        "search box",
        check_search_box,
        lambda s: replace(
            s, css=s.css.replace("(scripting: none)", "(scripting: enabled)", 1)
        ),
    ),
]


def main() -> None:
    site = load()
    failures = 0
    for label, check, breaker in CHECKS:
        problems = check(site)
        caught = check(breaker(site))
        ok = not problems and bool(caught)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for p in problems:
            print(f"        {p}")
        if not caught:
            print("        the check did not catch its broken case")
    if failures:
        sys.exit(f"{failures} layout test(s) failed.")
    print("all layout tests passed")


if __name__ == "__main__":
    main()
