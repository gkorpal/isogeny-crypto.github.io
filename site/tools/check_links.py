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
  * a relative link that climbs out of the site (../../..);
  * a reference to an id on the same page: href="#..." on any element, and
    url(#...) in an attribute (the patterns of the discs).
Links that leave the wiki (http, https) are not visited here (see
check_external.py), but each one in a page's content must be allowed by
site/external-links.txt: to one of its sites, the wiki's own site or
repository, or listed there for that page. A link in the References counts
as references.bib's (lint.py checks those urls too). The template's own
links (Edit this page, the credits, the footer) are not the content. And each
exception listed must still be on its page.

Each problem is a message saying where, the Error and its Fix (wiki.message);
a page's problems name its source, such as schemes/key-establishment/sidh.md.

Python standard library only. Written for the wiki.
"""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import SplitResult, unquote, urlsplit

import wiki
from wiki import Problem, message, show

SOURCE_SUFFIXES = (".md",)
URL_REF = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)")
CSS_URL = re.compile(r"url\(\s*['\"]?([^'\")\s]+)")


# Parts of <main> the template writes, not the page: (element, class).
TEMPLATE_PARTS = {("ul", "page-actions"), ("footer", "contributors")}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.refs: list[str] = []
        # http(s) links in the page's content: (url, in the References)
        self.outside: list[tuple[str, bool]] = []
        self.in_main = False
        self.skipping: tuple[str, int] | None = None  # template part: (element, depth)
        self.references = 0  # depth inside the References' <div>

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        classes = (given.get("class") or "").split()
        if tag == "main":
            self.in_main = True
        if self.skipping and tag == self.skipping[0]:
            self.skipping = (tag, self.skipping[1] + 1)
        elif self.in_main and any(tag == t and c in classes for t, c in TEMPLATE_PARTS):
            self.skipping = (tag, 1)
        if tag == "div" and (self.references or given.get("id") == "refs"):
            self.references += 1
        href = given.get("href") or ""
        if (
            tag == "a"
            and self.in_main
            and not self.skipping
            and re.match(r"https?://", href, re.I)
        ):
            self.outside.append((href, self.references > 0))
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

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self.in_main = False
        if self.skipping and tag == self.skipping[0]:
            depth = self.skipping[1] - 1
            self.skipping = (tag, depth) if depth else None
        if tag == "div" and self.references:
            self.references -= 1


def source_of(rel: str) -> str:
    """The source of a built page: 'schemes/x/y.html' -> 'schemes/x/y.md'."""
    return "site/404.md" if rel == "404.html" else rel.removesuffix(".html") + ".md"


def check_outside(pages: dict[str, Page], policy: wiki.LinkPolicy) -> list[str]:
    """Outside links not allowed, and exceptions no page uses."""
    problems = []
    used: set[tuple[str, str]] = set()
    for rel, page in sorted(pages.items()):
        source = source_of(rel)
        for url, in_references in dict.fromkeys(page.outside):
            where = "references.bib" if in_references else source
            used.add((url, where))
            if not wiki.link_allowed(policy, url, where):
                problems.append(
                    message(
                        source,
                        Problem(
                            f"the page links to {url}, a site the wiki doesn't link "
                            "to.",
                            wiki.LINK_ADVICE,
                        ),
                    )
                )
    links = wiki.EXTERNAL_LINKS.relative_to(wiki.ROOT).as_posix()
    for (url, where), n in policy.exceptions.items():
        if (url, where) not in used:
            problems.append(
                message(
                    f"{links}:{n}",
                    Problem(
                        f"no built page has the link {url} from {where}, so the "
                        "exception is not needed.",
                        "delete the line.",
                    ),
                )
            )
    return problems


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
        return 0, [
            message(
                "check_links",
                Problem(f"no pages were found in {site}.", "run `make build` first."),
            )
        ]
    policy = wiki.link_policy(wiki.EXTERNAL_LINKS.read_text(encoding="utf-8"))
    problems += check_outside(
        {path.relative_to(site).as_posix(): page for path, page in pages.items()},
        policy,
    )
    if not (site / "search.json").exists():
        problems.append(
            message(
                "search.json",
                Problem(
                    "search.json is missing, but the search box loads it.",
                    "build the site again; if it is still missing, ask a maintainer: "
                    "the build writes it.",
                ),
            )
        )

    for path, page in pages.items():
        source = source_of(path.relative_to(site).as_posix())
        for ref in page.refs:
            if ref not in page.ids:
                problems.append(
                    message(
                        source,
                        Problem(
                            f"url(#{ref}) points at an id the page doesn't have.",
                            "this comes from the build, not from the page: say so in "
                            "the pull request, so that a maintainer looks at it.",
                        ),
                    )
                )
        for href in page.links:
            problem = link_problem(site, path, href, pages)
            if problem:
                problems.append(message(source, problem))
    return len(pages), problems + check_css(site)


PAGE_LINK = "such as /schemes/key-establishment/sidh.md"


def link_problem(
    site: Path, path: Path, href: str, pages: dict[Path, Page]
) -> Problem | None:
    """What is wrong with a link inside the site, or None."""
    url = urlsplit(href)
    if url.scheme or url.netloc:
        return None  # external, or mailto:
    target = resolve(site, path, url) if url.path else path
    if not target.is_relative_to(site):
        return Problem(
            f"the link {href} points outside the site.",
            f"link to a page of the wiki from the repository root, {PAGE_LINK}.",
        )
    if target.suffix in SOURCE_SUFFIXES:
        return Problem(
            f"the link {href} points at a page's source file.",
            f"write the link from the repository root, {PAGE_LINK}: the build "
            "turns that into a link to the page.",
        )
    if target.suffix == ".html":
        if target not in pages:
            return Problem(
                f"the link {href} points at a page that doesn't exist.",
                f"correct the link: write it from the repository root, {PAGE_LINK}.",
            )
        if url.fragment and unquote(url.fragment) not in pages[target].ids:
            return Problem(
                f"the link {href} points at a heading the page doesn't have.",
                "correct the part after #: it is the heading in lowercase, with "
                "hyphens for spaces, such as #scheme-design.",
            )
        return None
    if target.is_file():
        return None
    return Problem(
        f"the link {href} points at a file that doesn't exist.",
        "correct the link, or add the file.",
    )


def check_css(site: Path) -> list[str]:
    """Files the stylesheets load that are missing."""
    problems = []
    for css in sorted(site.rglob("*.css")):
        for ref in CSS_URL.findall(css.read_text(encoding="utf-8")):
            url = urlsplit(ref)
            if url.scheme or url.netloc or ref.startswith("data:"):
                continue
            if not resolve(site, css, url).is_file():
                problems.append(
                    message(
                        "site/" + css.relative_to(site).as_posix(),
                        Problem(
                            f"the stylesheet loads {ref}, a file that doesn't exist.",
                            "add the file, or correct its name in the stylesheet.",
                        ),
                    )
                )
    return problems


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else wiki.ROOT / "docs"
    count, problems = check(site)
    if problems:
        print(show(problems) + "\n")
    print(f"check_links: {count} pages, {len(problems)} broken internal link(s).")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
