"""Check the wiki sources against the rules in CONTRIBUTING.md and STYLE.md.

Run:  make lint   (or: python3 site/tools/lint.py [ROOT], ROOT being another
copy of the wiki, as site/tests/test_lint.py uses)
Runs before rendering in CI; exits non-zero if any error is found. Each
message says where, the Error and its Fix (wiki.message), and many end by
naming the guide's section to read (wiki.DOCS).

  references.bib  canonical format (site/tools/format_bib.py: an entry that
                  differs is printed as it should be written), duplicate
                  keys/URLs/DOIs, misspelled or missing fields, entries in
                  year order, and only scheme papers (every entry used in
                  schemes.yml)
  schemes.yml     line format, fields, disc percentages, broken year, and a
                  references.bib entry for every scheme
  site/external-links.txt   its lines and exceptions, and every url in
                  references.bib against it
  index.md        a placeholder for each list in schemes.yml
  every page      no <!-- comments -->: pages are built without raw HTML, so
                  a comment would show as text
  index.md, schemes/**  frontmatter: title, subtitle, date, one line each
  schemes/**      filename, frontmatter fields, section order, citations
                  that exist, no template leftovers or hand-written "Broken"
                  banner (generated from schemes.yml), page listed in
                  schemes.yml, Couveignes / Rostovtsev-Stolbunov linked to
                  their ePrints, and:
                    - a section not yet written holds only paragraphs that
                      start with TODO ("TODO" or "TODO: what to write");
                    - the Overview is written, and cites the scheme's paper;
                    - a written Progress holds bullets only.
  all files       no emoji, and no .qmd file: pages are .md (every file Git
                  would commit)
  sizes           each file under its limit (wiki.py), or not checked further

Ends by printing, per list, how many schemes are listed and how many have pages.
"""

import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import wiki
from format_bib import BibEntry, format_bib, format_entry, parse
from wiki import (
    GIT,
    LISTS,
    Entry,
    Problem,
    disc_problem,
    lua_slug,
    message,
    normalize,
    parse_frontmatter,
    parse_schemes,
    see,
    show,
)

SECTIONS = ["Overview", "Scheme Design", "Security Assumptions", "Progress"]
# Couveignes' and Rostovtsev-Stolbunov's unpublished preprints started the field.
# They are not scheme papers, so references.bib does not hold them: pages that
# name them link their ePrints.
CRS_EPRINTS = {
    "Couveignes": "eprint.iacr.org/2006/291",
    "Rostovtsev": "eprint.iacr.org/2006/145",
}
EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f]")

BIB_FIELDS = {
    "author",
    "title",
    "booktitle",
    "journal",
    "year",
    "pages",
    "publisher",
    "url",
    "volume",
    "number",
    "doi",
    "editor",
    "series",
    "note",
    "month",
}
BIB_REQUIRED = {
    "inproceedings": {"author", "title", "booktitle", "year", "url"},
    "article": {"author", "title", "journal", "year", "url"},
    "misc": {"author", "title", "year", "url"},
}


class Report:
    """The errors and warnings found, each a message (wiki.message)."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def __call__(self, where: str, error: str, fix: str, warn: bool = False) -> None:
        self.add(where, Problem(error, fix), warn)

    def add(self, where: str, problem: Problem, warn: bool = False) -> None:
        (self.warnings if warn else self.errors).append(message(where, problem, warn))


def line_at(text: str, pos: int, first: int = 1) -> int:
    """The line number of text[pos], text starting on line `first`."""
    return first + text.count("\n", 0, pos)


def check_comments(rel: str, text: str, first: int, report: Report) -> None:
    """Each <!-- comment --> (or one never closed), with its line: pages are
    built without raw HTML, so it would show as text."""
    pos = 0
    while (start := text.find("<!--", pos)) >= 0:
        end = text.find("-->", start + 4)
        stop = len(text) if end < 0 else end + 3
        comment = text[start:stop]
        shown = comment if len(comment) <= 40 else comment[:37] + "..."
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", stop)
        alone = (
            not text[line_start:start].strip()
            and not text[stop : len(text) if line_end < 0 else line_end].strip()
        )
        report(
            f"{rel}:{line_at(text, start, first)}",
            f"the page has a comment, {shown}, which would show as text on the page.",
            (
                "delete that line."
                if alone and "\n" not in comment
                else "delete the comment, from <!-- to -->."
            ),
        )
        pos = stop


# Patterns on contributors' text must run in linear time (test_lint.py, "slow").


def blank(text: str) -> str:
    """Only text's line breaks, so what follows keeps its line numbers."""
    return "\n" * text.count("\n")


def strip_comments(text: str) -> str:
    """text without its <!-- comments -->; one never closed is kept."""
    out, pos = [], 0
    while (start := text.find("<!--", pos)) >= 0:
        end = text.find("-->", start + 4)
        if end < 0:
            break
        out.append(text[pos:start])
        out.append(blank(text[start : end + 3]))
        pos = end + 3
    out.append(text[pos:])
    return "".join(out)


def strip_code_and_comments(text: str) -> str:
    text = re.sub(r"^```.*?^```", lambda m: blank(m.group()), text, flags=re.S | re.M)
    return strip_comments(text)


def heading_text(heading: str) -> str:
    """A heading without its attributes: 'Overview {#intro}' -> 'Overview'."""
    heading = heading.strip()
    if heading.endswith("}") and "{" in heading:
        heading = heading[: heading.rindex("{")]
    return heading.strip()


def section_body(body: str, name: str) -> str | None:
    m = re.search(rf"^## {name}.*?$(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1).strip() if m else None


def paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def unwritten(text: str) -> bool:
    """A section not yet written starts with a paragraph "TODO" or "TODO: ..."."""
    first = text.strip().splitlines()[0].strip()
    return bool(re.fullmatch(r"TODO(:\s+\S.*)?", first))


def citation_keys(text: str) -> set[str]:
    keys = set()
    for group in re.findall(r"\[[^\[\]]*\]", text):
        if "@" not in group:
            continue
        for key in re.findall(r"(?<![\w\\])@([\w][\w:.#$%&\-+?<>~/]*)", group):
            keys.add(key.rstrip(".,;:"))
    return keys


# --- references.bib ------------------------------------------------------------


def check_bib_layout(bib_text: str, report: Report) -> None:
    if format_bib(bib_text) == bib_text:
        return
    # Each entry whose canonical form is not in the file as it stands is shown
    # as it should be written, so it can be fixed in the browser as well.
    misformatted = [
        item
        for item in parse(bib_text)
        if isinstance(item, BibEntry) and format_entry(item) not in bib_text
    ]
    for entry in misformatted:
        report(
            f"references.bib:{entry.line}",
            f"the entry [{entry.key}] is not laid out the way the wiki writes "
            "entries.",
            "replace the whole entry with this, exactly:\n"
            + format_entry(entry)
            + "\nOr, on your computer, run `make format`. "
            + see("bibliography"),
        )
    if not misformatted:
        report(
            "references.bib",
            "there are blank lines or comments between the entries.",
            "delete them, so each entry follows the one before it with one blank "
            "line between, or run `make format` on your computer. "
            + see("bibliography"),
        )


def check_fields(
    where: str, key: str, etype: str, fields: dict[str, str], report: Report
) -> None:
    """One entry's fields: names, required ones, and their formats."""
    for name in fields:
        if name not in BIB_FIELDS:
            report(
                where,
                f"the entry [{key}] has a field '{name}', which the wiki doesn't use.",
                "correct its name if it is a typo, or delete it. The fields used "
                f"are: {', '.join(sorted(BIB_FIELDS))}.",
            )
    missing = BIB_REQUIRED.get(etype, {"author", "title", "year"}) - set(fields)
    if missing:
        names = ", ".join(sorted(missing))
        report(
            where,
            f"the entry [{key}] has no {names}.",
            f"add {names} to it, from the paper. " + see("bibliography"),
        )
    if not re.fullmatch(r"\d{4}", fields.get("year", "")):
        report(
            where,
            f"the year of [{key}] is '{fields.get('year', '')}', not four digits.",
            "write the year the paper was published, such as 2023.",
        )
    if "pages" in fields and not re.fullmatch(r"\d+(--\d+)?", fields["pages"]):
        report(
            where,
            f"the pages of [{key}] are '{fields['pages']}'.",
            "write them as first and last page with two hyphens, such as 12--34, "
            "or one page number.",
        )
    if re.search(r"\\['\"`^~=.cuvH]", " ".join(fields.values())):
        report(
            where,
            f"the entry [{key}] writes an accented letter in LaTeX, such as \\'e.",
            "type the letter itself instead, such as é.",
        )
    if "doi" in fields and not re.fullmatch(r"10\.\d{4,9}/\S+", fields["doi"]):
        report(
            where,
            f"the doi of [{key}] is '{fields['doi'][:60]}', not a bare DOI.",
            "write only the DOI itself, starting with 10., such as "
            "10.1007/978-3-030-03332-3_15, without https://doi.org/.",
        )


def check_bib(
    bib_text: str, policy: wiki.LinkPolicy, report: Report
) -> tuple[dict[str, dict[str, str]], dict[str, int]]:
    """Check each entry; return {key: {field: value}}, in file order, and each
    key's line."""
    check_bib_layout(bib_text, report)
    bib: dict[str, dict[str, str]] = {}
    lines: dict[str, int] = {}
    urls: dict[str, str] = {}
    for item in parse(bib_text):
        if not isinstance(item, BibEntry):
            continue
        key, fields = item.key, dict(item.fields)
        where = f"references.bib:{item.line}"
        if key in bib:
            report(
                where,
                f"the key [{key}] is used by two entries; the other is on line "
                f"{lines[key]}.",
                "delete one of them if they are the same paper, or give this one "
                "its own key.",
            )
        bib[key], lines[key] = fields, item.line
        check_fields(where, key, item.type, fields, report)
        for u in {fields.get("url", "").rstrip("/"), fields.get("doi", "")} - {""}:
            if u in urls:
                report(
                    where,
                    f"the entry [{key}] has the same url or doi as [{urls[u]}].",
                    "if they are the same paper, delete one entry and use the "
                    "other's key; if not, correct the url or doi.",
                )
            urls[u] = key

    for key, fields in bib.items():
        url = fields.get("url", "")
        if url and not wiki.link_allowed(policy, url, "references.bib"):
            report(
                f"references.bib:{lines[key]}",
                f"the url of [{key}], {url}, leaves the wiki for a site it doesn't "
                "link to.",
                wiki.LINK_ADVICE,
            )

    keys = list(bib)
    for prev, key in zip(keys, keys[1:]):
        if int(bib[key].get("year", 0) or 0) < int(bib[prev].get("year", 0) or 0):
            report(
                f"references.bib:{lines[key]}",
                f"the entry [{key}] ({bib[key].get('year')}) comes after [{prev}] "
                f"({bib[prev].get('year')}), but entries are in year order.",
                "move it up, to the place of its year.",
            )
    return bib, lines


# --- schemes.yml ---------------------------------------------------------------


def check_schemes(
    text: str, bib: dict[str, dict[str, str]], lines: dict[str, int], report: Report
) -> tuple[dict[str, list[Entry]], dict[str, set[str]]]:
    """Check each line; return the entries of each list, and each list's page slugs."""
    entries, problems = parse_schemes(text)
    for lineno, problem in problems:
        report.add(f"schemes.yml:{lineno}", problem)
    schemes = {lst: [e for e in entries if e["list"] == lst] for lst in LISTS}

    listed: dict[str, set[str]] = {lst: set() for lst in LISTS}
    used_keys: dict[str, set[str]] = {}  # bib key -> slugs of its schemes
    for lst, in_list in schemes.items():
        for f in in_list:
            where = f"schemes.yml:{f['line']}"
            name, key, slug = f["name"], f["bib"], normalize(f["name"])
            if lua_slug(name) != slug:
                report(
                    where,
                    f"'{name}' has a letter that site/filters/schemes.lua can't turn "
                    "into a plain one for the page's file name.",
                    "a maintainer adds the letter to FOLD in site/filters/schemes.lua "
                    "and in site/tools/wiki.py: ask for it in the pull request.",
                )
            if any(slug in listed[other] for other in LISTS):
                report(
                    where,
                    f"'{name}' is listed twice.",
                    "delete one of the two lines.",
                )
            listed[lst].add(slug)
            used_keys.setdefault(key, set()).add(slug)
            if key not in bib:
                report(
                    where,
                    f"the bib key '{key}' is not in references.bib.",
                    "add the paper to references.bib with this key, or correct the "
                    "key. " + see("bibliography"),
                )
            elif slug not in key.split("-"):
                report(
                    where,
                    f"the bib key for '{name}' is '{key}', which doesn't name it.",
                    f"use the key '{slug}', or a joint key containing it, like "
                    "msidh-mdsidh, here and in references.bib.",
                )
            bad_disc = disc_problem(f["disc"]) if "disc" in f else None
            if bad_disc:
                report.add(where, bad_disc)
            if "broken" in f:
                year = bib.get(key, {}).get("year", "0")
                if not re.fullmatch(r"\d{4}", f["broken"]):
                    report(
                        where,
                        f"broken is '{f['broken']}', not a four-digit year.",
                        "write the year the scheme was broken, such as 2022.",
                    )
                elif year.isdigit() and int(f["broken"]) < int(year):
                    report(
                        where,
                        f"broken is {f['broken']}, before the paper's year, {year}.",
                        "correct the year it was broken, or the paper's year in "
                        "references.bib.",
                    )

    for key in bib:
        for part in key.split("-"):
            if part not in used_keys.get(key, set()):
                report(
                    f"references.bib:{lines[key]}",
                    f"the entry [{key}] is for '{part}', which is not a scheme in "
                    "schemes.yml: references.bib holds only the schemes' papers.",
                    "add the scheme to schemes.yml, or delete the entry and cite "
                    "the paper with a link to its ePrint instead. "
                    + see("bibliography"),
                )
    return schemes, listed


# --- site/external-links.txt ---------------------------------------------------


def read_or_empty(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def check_link_policy(root: Path, policy: wiki.LinkPolicy, report: Report) -> None:
    rel = wiki.EXTERNAL_LINKS.relative_to(wiki.ROOT).as_posix()
    for n, problem in policy.problems:
        report.add(f"{rel}:{n}", problem)
    for (url, page), n in policy.exceptions.items():
        if not (root / page).is_file():
            report(
                f"{rel}:{n}",
                f"the exception is for {page}, which doesn't exist.",
                "correct the page's name, or delete the line.",
            )
        elif url not in (root / page).read_text(encoding="utf-8"):
            report(
                f"{rel}:{n}",
                f"{page} doesn't link to {url}, so the exception is not needed.",
                "delete the line.",
            )


# --- index.md ------------------------------------------------------------------


def check_index(text: str, report: Report) -> None:
    for n, problem in parse_frontmatter(text)[2]:
        report.add(f"index.md:{n}", problem)
    for lst in LISTS:
        placeholder = f'::: {{.scheme-list list="{lst}"}}'
        if f'{{.scheme-list list="{lst}"}}' not in text:
            report(
                "index.md",
                f"the home page has no placeholder for the list '{lst}', so the "
                "list would not appear.",
                f"put back the line {placeholder}, and a line ::: after it, where "
                "the list goes.",
            )
    check_comments("index.md", text, 1, report)


# --- scheme pages --------------------------------------------------------------


def heading_line(body: str, name: str, first: int) -> int:
    m = re.search(rf"^## {name}", body, re.M)
    return line_at(body, m.start(), first) if m else first


def check_sections(rel: str, body: str, first: int, report: Report) -> None:
    for name in SECTIONS:
        text = section_body(body, name)
        if text is None:
            continue  # reported with the section order
        where = f"{rel}:{heading_line(body, name, first)}"
        if not text:
            report(
                where,
                f"the section '{name}' is empty.",
                "write it, or write TODO in it until someone does. "
                + see("page structure"),
            )
        elif unwritten(text):
            if name == "Overview":
                report(
                    where,
                    "the Overview is still TODO, but every page needs its Overview.",
                    "replace the TODO with the Overview: what the scheme is, citing "
                    "its paper. " + see("page structure"),
                )
            for para in paragraphs(text):
                if not unwritten(para):
                    pos = body.find(para.strip())
                    report(
                        f"{rel}:{line_at(body, pos, first)}" if pos >= 0 else where,
                        f"the section '{name}' starts with TODO, so it counts as not "
                        f"yet written, but it also holds '{para.strip()[:40]}'.",
                        "once the section is written, delete its TODO lines; until "
                        "then, start each of its paragraphs with TODO. "
                        + see("page structure"),
                    )
                    break
        elif name == "Overview" and not citation_keys(text):
            report(
                where,
                "the Overview doesn't cite the paper that introduces the scheme.",
                "cite it with its key from references.bib, such as [@sidh]. "
                + see("citations"),
            )
        elif name == "Progress":
            for para in paragraphs(text):
                if not re.match(r"([-*+] |\s)", para):
                    pos = body.find(para.strip())
                    report(
                        f"{rel}:{line_at(body, pos, first)}" if pos >= 0 else where,
                        "Progress holds only bullets, but this paragraph is not one: "
                        f"'{para.strip()[:40]}'.",
                        "start it with '- ' to make it a bullet, or make it part of "
                        "the bullet before it. " + see("progress"),
                    )
                    break


def check_diagrams(rel: str, raw_body: str, first: int, report: Report) -> None:
    """Diagrams, also those indented in a list: each needs a text alternative."""
    # Pandoc's attributes are on the fence's own line.
    fences = re.finditer(
        r'^[ \t]*```\{(\.tikz(?:[^}"\n]|"[^"\n]*")*)\}', raw_body, re.M
    )
    for n, fence in enumerate(fences, 1):
        where = f"{rel}:{line_at(raw_body, fence.start(), first)}"
        alt = re.search(r'fig-alt="([^"]*)"', fence.group(1))
        if not alt or not alt.group(1).strip():
            report(
                where,
                f"diagram {n} has no fig-alt, the text that describes it to readers "
                "who can't see it.",
                'add one to this line, such as {.tikz fig-alt="The isogeny from E '
                "to E', with its kernel.\"}, saying what the diagram shows. "
                + see("math"),
            )
        elif re.match(r"\s*TODO\b", alt.group(1)):
            report(
                where,
                f"the fig-alt of diagram {n} is still TODO.",
                "replace TODO with a sentence saying what the diagram shows. "
                + see("math"),
            )


def field_line(text: str, name: str) -> int:
    """The line of the frontmatter field `name`, or 1."""
    m = re.search(rf"^{name}:", text, re.M)
    return line_at(text, m.start()) if m else 1


def check_frontmatter(
    rel: str, path: Path, text: str, report: Report
) -> tuple[dict[str, str], int]:
    """A scheme page's frontmatter; returns its fields and where the body starts."""
    meta, body_start, layout = parse_frontmatter(text)
    if re.search(r"^draft:", text[:body_start], re.M):
        report(
            f"{rel}:{field_line(text, 'draft')}",
            "the frontmatter has draft:, which the wiki no longer uses: every page "
            "is published as it stands.",
            "delete the draft: line. A section not yet written reads TODO. "
            + see("page structure"),
        )
    else:
        for n, problem in layout:
            report.add(f"{rel}:{n}", problem)
    for field in ("title", "subtitle", "date"):
        if not meta.get(field):
            report(
                f"{rel}:1",
                f"the frontmatter has no {field}.",
                f"add a line '{field}: ...' between the --- lines, as the other "
                "pages have.",
            )
    if meta.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta["date"]):
        report(
            f"{rel}:{field_line(text, 'date')}",
            f"the date is '{meta['date']}', not written as YYYY-MM-DD.",
            "write it as year, month and day, such as 2026-12-17.",
        )
    if meta.get("title") and normalize(meta["title"]) != path.stem:
        wanted = f"{normalize(meta['title'])}.md"
        report(
            f"{rel}:{field_line(text, 'title')}",
            f"the file is named {path.name}, but its title, '{meta['title']}', "
            f"names it {wanted}.",
            f"rename the file to {wanted}, or correct the title.",
        )
    return meta, body_start


def check_headings(rel: str, body: str, first: int, report: Report) -> None:
    top = re.search(r"^# ", body, re.M)
    if top:
        report(
            f"{rel}:{line_at(body, top.start(), first)}",
            "the page has a heading with a single #, but the page's title comes "
            "from its frontmatter.",
            "make it a ## section or a ### subsection, or delete it.",
        )
    h2 = [heading_text(h) for h in re.findall(r"^## (.*)$", body, re.M)]
    if "References" in h2:
        report(
            f"{rel}:{heading_line(body, 'References', first)}",
            "the page has a References section, but the build adds it.",
            "delete the section.",
        )
    if h2 != SECTIONS:
        report(
            rel,
            f"the page's sections are {' / '.join(h2) or 'none'}, but a page has "
            f"{' / '.join(SECTIONS)}, in that order.",
            "rename, add or reorder its ## headings to match. A section not yet "
            "written reads TODO. " + see("page structure"),
        )


def check_page(
    root: Path,
    path: Path,
    bib: dict[str, dict[str, str]],
    listed: dict[str, set[str]],
    report: Report,
) -> None:
    rel = path.relative_to(root).as_posix()
    lst = path.parent.name
    text = path.read_text(encoding="utf-8")

    if not re.fullmatch(r"[a-z0-9]+\.md", path.name):
        report(
            rel,
            f"the file name {path.name} has characters other than lowercase letters "
            "and digits.",
            "rename it with lowercase letters and digits only, as its title gives, "
            "such as ksidh.md for k-SIDH.",
        )

    meta, body_start = check_frontmatter(rel, path, text, report)
    first = line_at(text, body_start)

    banner = re.search(r"^>\s*Broken", text, re.M | re.I)
    if banner:
        report(
            f"{rel}:{line_at(text, banner.start())}",
            "the page has a hand-written Broken banner, but the build adds it.",
            "delete the banner, and give the scheme's line in schemes.yml "
            "'broken: YEAR'.",
        )
    if meta.get("subtitle") == "Expanded Name":
        report(
            f"{rel}:{field_line(text, 'subtitle')}",
            "the subtitle is still the template's 'Expanded Name'.",
            "write the scheme's name in full, such as Supersingular Isogeny "
            "Diffie-Hellman.",
        )
    raw_body = text[body_start:]
    placeholder = re.search(r"SHORTNAME|YYYY-MM-DD", raw_body)
    if placeholder:
        report(
            f"{rel}:{line_at(raw_body, placeholder.start(), first)}",
            f"the page still has the template's {placeholder.group()}.",
            "replace it with the scheme's short name, or with the date.",
        )
    check_comments(rel, raw_body, first, report)
    body = strip_code_and_comments(raw_body)

    check_headings(rel, body, first, report)

    for key in sorted(citation_keys(body) - set(bib)):
        pos = body.find("@" + key)
        report(
            f"{rel}:{line_at(body, pos, first)}" if pos >= 0 else rel,
            f"the page cites [@{key}], which is not in references.bib.",
            "correct the key, or add the paper to references.bib. Only schemes' "
            "own papers go there: cite later work with a link to its ePrint. "
            + see("citations"),
        )

    check_sections(rel, body, first, report)
    check_diagrams(rel, raw_body, first, report)

    if lst not in LISTS:
        folders = ", ".join("schemes/" + other for other in LISTS)
        report(
            rel,
            f"the page is in {path.parent.relative_to(root).as_posix()}, but pages "
            f"go in {folders}.",
            "move it into the folder of its list.",
        )
    elif path.stem not in listed[lst]:
        report(
            rel,
            f"the page has no line in schemes.yml under '{lst}'.",
            f"add the scheme to schemes.yml under '{lst}', or ask a maintainer to. "
            + see("adding a scheme"),
        )

    for name, eprint in CRS_EPRINTS.items():
        pos = body.find(name)
        if pos >= 0 and eprint not in body:
            report(
                f"{rel}:{line_at(body, pos, first)}",
                f"the page mentions {name} without linking the preprint, "
                f"https://{eprint}.",
                f"link the name to https://{eprint}, as the other pages do.",
                warn=True,
            )


# --- every file Git would commit: emoji, .qmd files ----------------------------


def repo_files(root: Path) -> list[Path]:
    try:
        # -z: git quotes unusual names without it.
        out = subprocess.run(
            [GIT, "ls-files", "-z", "-co", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            errors="surrogateescape",
            check=True,
        ).stdout
        return [root / f for f in out.split("\0") if f]
    except (OSError, subprocess.CalledProcessError):
        # No git: walk the folder, skipping what is generated.
        skip = {".git", "docs", ".tikz-cache", "papers", "__pycache__"}
        return [
            p
            for p in root.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(root).parts)
        ]


def check_files(root: Path, report: Report) -> None:
    for path in repo_files(root):
        rel = path.relative_to(root).as_posix()
        if path.suffix == ".qmd" and path.is_file():
            report(
                rel,
                "the page is a .qmd file, but pages are .md files.",
                f"rename it to {path.stem}.md.",
            )
        too_big = path.is_file() and wiki.size_problem(path, wiki.MAX_FILE)
        if too_big:
            report.add(rel, too_big)
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable
        for lineno, line in enumerate(lines, 1):
            hit = EMOJI.search(line)
            if hit:
                report(
                    f"{rel}:{lineno}",
                    f"the line has an emoji, U+{ord(hit.group()):04X}, and the wiki "
                    "uses none.",
                    "delete it, or say what it means in words.",
                )


# --- summary -------------------------------------------------------------------


def main() -> None:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else wiki.ROOT
    report = Report()
    sources = [
        ("references.bib", wiki.MAX_BIB),
        ("schemes.yml", wiki.MAX_SCHEMES),
        ("index.md", wiki.MAX_PAGE),
    ]
    too_big = [(rel, wiki.size_problem(root / rel, limit)) for rel, limit in sources]
    if any(problem for _, problem in too_big):
        for rel, problem in too_big:
            if problem:
                report.add(rel, problem)
        check_files(root, report)
        finish(report, {}, {})
    links = root / wiki.EXTERNAL_LINKS.relative_to(wiki.ROOT)
    policy = wiki.link_policy(read_or_empty(links))
    bib, bib_lines = check_bib(
        (root / "references.bib").read_text(encoding="utf-8"), policy, report
    )
    schemes, listed = check_schemes(
        (root / "schemes.yml").read_text(encoding="utf-8"), bib, bib_lines, report
    )
    check_index((root / "index.md").read_text(encoding="utf-8"), report)
    check_link_policy(root, policy, report)
    pages = {lst: 0 for lst in LISTS}
    for path in sorted((root / "schemes").rglob("*.md")):
        if path.parent.name in pages:
            pages[path.parent.name] += 1
        page_too_big = wiki.size_problem(path, wiki.MAX_PAGE)
        if page_too_big:
            report.add(path.relative_to(root).as_posix(), page_too_big)
            continue
        check_page(root, path, bib, listed, report)
    check_files(root, report)
    finish(report, schemes, pages)


def finish(
    report: Report, schemes: dict[str, list[Entry]], pages: dict[str, int]
) -> NoReturn:
    """Print what was found and exit: 1 if there are errors."""
    found = report.warnings + report.errors
    if found:
        print(show(found) + "\n")
    for lst in LISTS if schemes else []:
        n, plural = pages[lst], "" if pages[lst] == 1 else "s"
        print(f"{lst}: {len(schemes[lst])} schemes listed, {n} page{plural}")
    print(f"lint: {len(report.errors)} error(s), {len(report.warnings)} warning(s).")
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
