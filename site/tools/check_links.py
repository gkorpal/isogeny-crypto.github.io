"""Check the links inside the built site (docs/, or the folder given).

  make check     (runs: python3 site/tools/check_links.py docs, after make build)

Fails if anything a page points at is missing:
  * a link to a page or #anchor that doesn't exist, e.g. a link to
    sidh.html#foundations when SIDH has no "Foundations" heading;
  * a link still pointing at a page's source (.md): filters/links.lua
    turns links written from the repository root, /schemes/x/y.md, into links
    to the built page, so another way of writing it slipped through;
  * an asset a page loads (stylesheet, script, image) or a font the stylesheet
    loads, and search.json, which the search box loads;
  * a reference to an id on the same page: href="#..." on any element, and
    url(#...) in an attribute (the patterns of the discs).
External (http, https, mailto) links are not checked here: see
check_external.py. Python standard library only. Written for the wiki.
"""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import SplitResult, unquote, urlsplit

SOURCE_SUFFIXES = (".md",)
URL_REF = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)")
CSS_URL = re.compile(r"url\(\s*['\"]?([^'\")\s]+)")


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "xlink:href") or (
                name == "src" and tag in ("script", "img")
            ):
                self.links.append(value)
            else:
                self.refs += URL_REF.findall(value)

    handle_startendtag = handle_starttag


def resolve(site: Path, page: Path, url: SplitResult) -> Path:
    """The file a link points at, from the page it is on."""
    base = site if url.path.startswith("/") else page.parent
    target = (base / unquote(url.path).lstrip("/")).resolve()
    return target / "index.html" if target.is_dir() else target


def check(folder: str | Path) -> tuple[int, list[str]]:
    """(number of pages, problems) for the built site in `folder`."""
    site = Path(folder).resolve()
    problems: list[str] = []
    pages: dict[Path, Page] = {}
    for path in sorted(site.rglob("*.html")):
        parser = Page()
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path.resolve()] = parser
    if not pages:
        return 0, [f"no pages found in {site}; run `make build` first"]
    if not (site / "search.json").exists():
        problems.append("search.json is missing: the search box loads it")

    for path, page in pages.items():
        rel = path.relative_to(site).as_posix()
        for ref in page.refs:
            if ref not in page.ids:
                problems.append(
                    f"{rel}: url(#{ref}) points at an id the page doesn't have"
                )
        for href in page.links:
            url = urlsplit(href)
            if url.scheme or url.netloc:
                continue  # external, or mailto:
            target = resolve(site, path, url) if url.path else path
            if target.suffix in SOURCE_SUFFIXES:
                problems.append(
                    f"{rel}: link to a source file {href}; link to the page from the "
                    f"repository root, as in /schemes/key-establishment/sidh.md"
                )
            elif target.suffix == ".html":
                if target not in pages:
                    problems.append(f"{rel}: missing page {href}")
                elif url.fragment and unquote(url.fragment) not in pages[target].ids:
                    problems.append(f"{rel}: missing anchor {href}")
            elif not target.is_file():
                problems.append(f"{rel}: missing file {href}")

    for css in sorted(site.rglob("*.css")):
        for ref in CSS_URL.findall(css.read_text(encoding="utf-8")):
            url = urlsplit(ref)
            if url.scheme or url.netloc or ref.startswith("data:"):
                continue
            if not resolve(site, css, url).is_file():
                problems.append(
                    f"{css.relative_to(site).as_posix()}: missing file {ref}"
                )
    return len(pages), problems


def main() -> None:
    from wiki import ROOT

    site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs"
    count, problems = check(site)
    for p in problems:
        print(p)
    print(f"check_links: {count} pages, {len(problems)} broken internal link(s).")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
