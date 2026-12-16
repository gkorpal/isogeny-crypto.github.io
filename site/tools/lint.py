"""Check the wiki sources against the rules in CONTRIBUTING.md and STYLE.md.

Run:  make lint   (or: python3 site/tools/lint.py [ROOT], ROOT being another
copy of the wiki, as site/tests/test_lint.py uses)
Runs before rendering in CI; exits non-zero if any error is found. Messages
name the guide's section to read (wiki.DOCS).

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
    DOCS,
    GIT,
    LISTS,
    Entry,
    disc_problem,
    lua_slug,
    normalize,
    parse_frontmatter,
    parse_schemes,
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

COMMENT = (
    "remove the <!-- comment -->: pages are built without raw HTML, so it would "
    "show as text on the page"
)


class Report:
    """The errors and warnings found, each as 'where: message'."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def __call__(self, where: str, msg: str, warn: bool = False) -> None:
        (self.warnings if warn else self.errors).append(f"{where}: {msg}")


# Patterns on contributors' text must run in linear time (test_lint.py, "slow").


def strip_comments(text: str) -> str:
    """text without its <!-- comments -->; one never closed is kept."""
    out, pos = [], 0
    while (start := text.find("<!--", pos)) >= 0:
        end = text.find("-->", start + 4)
        if end < 0:
            break
        out.append(text[pos:start])
        pos = end + 3
    out.append(text[pos:])
    return "".join(out)


def strip_code_and_comments(text: str) -> str:
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    return strip_comments(text)


def heading_text(heading: str) -> str:
    """A heading without its attributes: 'Overview {#intro}' -> 'Overview'."""
    heading = heading.strip()
    if heading.endswith("}") and "{" in heading:
        heading = heading[: heading.rindex("{")]
    return heading.strip()


def see(doc: str) -> str:
    return f"(see {DOCS[doc]})"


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
            f"references.bib [{entry.key}]",
            "not in the canonical layout. Write it exactly as:\n\n"
            + format_entry(entry)
            + f"\n\nor run `make format` {see('bibliography')}",
        )
    if not misformatted:
        report(
            "references.bib",
            "blank lines or comments between entries are not in the canonical "
            f"layout; run `make format` {see('bibliography')}",
        )


def check_fields(
    where: str, etype: str, fields: dict[str, str], report: Report
) -> None:
    """One entry's fields: names, required ones, and their formats."""
    for name in fields:
        if name not in BIB_FIELDS:
            report(where, f"unknown field '{name}' (typo?)")
    missing = BIB_REQUIRED.get(etype, {"author", "title", "year"}) - set(fields)
    if missing:
        report(
            where,
            f"missing field(s): {', '.join(sorted(missing))} {see('bibliography')}",
        )
    if not re.fullmatch(r"\d{4}", fields.get("year", "")):
        report(where, "year must be four digits")
    if "pages" in fields and not re.fullmatch(r"\d+(--\d+)?", fields["pages"]):
        report(where, "pages must look like 12--34")
    if re.search(r"\\['\"`^~=.cuvH]", " ".join(fields.values())):
        report(where, "write accented letters as Unicode (é), not LaTeX (\\'e)")
    if "doi" in fields and not re.fullmatch(r"10\.\d{4,9}/\S+", fields["doi"]):
        report(
            where,
            "doi must be the bare DOI, e.g. 10.1007/978-3-030-03332-3_15 "
            "(no https://doi.org/)",
        )


def check_bib(
    bib_text: str, policy: wiki.LinkPolicy, report: Report
) -> dict[str, dict[str, str]]:
    """Check each entry; return {key: {field: value}}, in file order."""
    check_bib_layout(bib_text, report)
    bib: dict[str, dict[str, str]] = {}
    urls: dict[str, str] = {}
    for item in parse(bib_text):
        if not isinstance(item, BibEntry):
            continue
        key, fields = item.key, dict(item.fields)
        where = f"references.bib [{key}]"
        if key in bib:
            report(where, "duplicate key")
        bib[key] = fields
        check_fields(where, item.type, fields, report)
        for u in {fields.get("url", "").rstrip("/"), fields.get("doi", "")} - {""}:
            if u in urls:
                report(where, f"same url or doi as [{urls[u]}]: duplicate entry?")
            urls[u] = key

    for key, fields in bib.items():
        url = fields.get("url", "")
        if url and not wiki.link_allowed(policy, url, "references.bib"):
            report(
                f"references.bib [{key}]",
                f"url {url} leaves the wiki for a site it doesn't link to. "
                + wiki.LINK_ADVICE,
            )

    keys = list(bib)
    for prev, key in zip(keys, keys[1:]):
        if int(bib[key].get("year", 0) or 0) < int(bib[prev].get("year", 0) or 0):
            report(
                f"references.bib [{key}]",
                f"entries must be in year order (comes after [{prev}])",
            )
    return bib


# --- schemes.yml ---------------------------------------------------------------


def check_schemes(
    text: str, bib: dict[str, dict[str, str]], report: Report
) -> tuple[dict[str, list[Entry]], dict[str, set[str]]]:
    """Check each line; return the entries of each list, and each list's page slugs."""
    entries, problems = parse_schemes(text)
    for lineno, msg in problems:
        report(f"schemes.yml:{lineno}", msg)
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
                    f"'{name}' has a letter site/filters/schemes.lua can't fold; add "
                    "it to FOLD there and in site/tools/wiki.py",
                )
            if any(slug in listed[other] for other in LISTS):
                report(where, f"'{name}' is listed twice")
            listed[lst].add(slug)
            used_keys.setdefault(key, set()).add(slug)
            if key not in bib:
                report(where, f"bib key '{key}' is not in references.bib")
            elif slug not in key.split("-"):
                report(
                    where,
                    f"bib key for '{name}' should be '{slug}' (or a joint key "
                    "containing it, like msidh-mdsidh)",
                )
            problem = disc_problem(f["disc"]) if "disc" in f else None
            if problem:
                report(where, problem)
            if "broken" in f:
                year = bib.get(key, {}).get("year", "0")
                if not re.fullmatch(r"\d{4}", f["broken"]):
                    report(where, "broken must be a four-digit year")
                elif year.isdigit() and int(f["broken"]) < int(year):
                    report(
                        where, f"broken {f['broken']} is before the paper's year {year}"
                    )

    for key in bib:
        for part in key.split("-"):
            if part not in used_keys.get(key, set()):
                report(
                    f"references.bib [{key}]",
                    f"'{part}' is not a scheme in schemes.yml. references.bib holds "
                    "only scheme papers; cite follow-up work with an ePrint link "
                    + see("bibliography"),
                )
    return schemes, listed


# --- site/external-links.txt ---------------------------------------------------


def read_or_empty(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def check_link_policy(root: Path, policy: wiki.LinkPolicy, report: Report) -> None:
    rel = wiki.EXTERNAL_LINKS.relative_to(wiki.ROOT).as_posix()
    for n, msg in policy.problems:
        report(f"{rel}:{n}", msg)
    for (url, page), n in policy.exceptions.items():
        if not (root / page).is_file():
            report(f"{rel}:{n}", f"the page {page} doesn't exist")
        elif url not in (root / page).read_text(encoding="utf-8"):
            report(f"{rel}:{n}", f"{page} doesn't link to {url}: remove the line")


# --- index.md ------------------------------------------------------------------


def check_index(text: str, report: Report) -> None:
    for problem in parse_frontmatter(text)[2]:
        report("index.md", problem)
    for lst in LISTS:
        if f'{{.scheme-list list="{lst}"}}' not in text:
            report(
                "index.md", f'missing the placeholder ::: {{.scheme-list list="{lst}"}}'
            )
    if "<!--" in text:
        report("index.md", COMMENT)


# --- scheme pages --------------------------------------------------------------


def check_sections(rel: str, body: str, report: Report) -> None:
    for name in SECTIONS:
        text = section_body(body, name)
        if text is None:
            continue  # reported with the section order
        if not text:
            report(
                rel,
                f"section '{name}' is empty: write it, or write TODO "
                + see("page structure"),
            )
        elif unwritten(text):
            if name == "Overview":
                report(
                    rel,
                    "the Overview is required: replace its TODO with the Overview "
                    + see("page structure"),
                )
            for para in paragraphs(text):
                if not unwritten(para):
                    report(
                        rel,
                        f"section '{name}' is not yet written, so it holds only "
                        f"paragraphs that start with TODO; found "
                        f"'{para.strip()[:40]}'. Once you write the section, delete "
                        f"its TODO lines {see('page structure')}",
                    )
                    break
        elif name == "Overview" and not citation_keys(text):
            report(
                rel,
                "the Overview must cite the paper that introduces the scheme "
                + see("citations"),
            )
        elif name == "Progress":
            for para in paragraphs(text):
                if not re.match(r"([-*+] |\s)", para):
                    report(
                        rel,
                        "Progress holds bullets only (- ...); found "
                        f"'{para.strip()[:40]}' {see('progress')}",
                    )
                    break


def check_diagrams(rel: str, raw_body: str, report: Report) -> None:
    """Diagrams, also those indented in a list: each needs a text alternative."""
    # Pandoc's attributes are on the fence's own line.
    blocks = re.findall(r'^[ \t]*```\{(\.tikz(?:[^}"\n]|"[^"\n]*")*)\}', raw_body, re.M)
    for n, block in enumerate(blocks, 1):
        alt = re.search(r'fig-alt="([^"]*)"', block)
        if not alt or not alt.group(1).strip():
            report(
                rel,
                f"diagram {n} has no fig-alt text, which describes it to readers who "
                f"cannot see it {see('math')}",
            )
        elif re.match(r"\s*TODO\b", alt.group(1)):
            report(rel, f"diagram {n}: its fig-alt text is still TODO {see('math')}")


def check_frontmatter(
    rel: str, path: Path, text: str, report: Report
) -> tuple[dict[str, str], int]:
    """A scheme page's frontmatter; returns its fields and where the body starts."""
    meta, body_start, layout = parse_frontmatter(text)
    if re.search(r"^draft:", text[:body_start], re.M):
        report(
            rel,
            "remove `draft:` from the frontmatter: every page is published as it "
            f"stands, and a section not yet written reads TODO {see('page structure')}",
        )
    else:
        for problem in layout:
            report(rel, f"{problem} {see('page structure')}")
    for field in ("title", "subtitle", "date"):
        if not meta.get(field):
            report(rel, f"frontmatter is missing '{field}'")
    if meta.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta["date"]):
        report(rel, "date must be YYYY-MM-DD")
    if meta.get("title") and normalize(meta["title"]) != path.stem:
        report(
            rel,
            f"filename should be '{normalize(meta['title'])}.md' to match the title",
        )
    return meta, body_start


def check_headings(rel: str, body: str, report: Report) -> None:
    if re.search(r"^# ", body, re.M):
        report(rel, "don't use '#' headings; the title comes from the frontmatter")
    h2 = [heading_text(h) for h in re.findall(r"^## (.*)$", body, re.M)]
    if "References" in h2:
        report(rel, "remove the 'References' section; it is added automatically")
    if h2 != SECTIONS:
        report(
            rel,
            f"sections must be {' / '.join(SECTIONS)}, found "
            f"{' / '.join(h2) or 'none'} {see('page structure')}",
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
        report(rel, "filename must be lowercase letters and digits only")

    meta, body_start = check_frontmatter(rel, path, text, report)

    if re.search(r"^>\s*Broken", text, re.M | re.I):
        report(
            rel,
            "remove the hand-written 'Broken' banner: it is added from schemes.yml "
            "('broken: YEAR')",
        )
    if meta.get("subtitle") == "Expanded Name":
        report(rel, "subtitle is still the template's 'Expanded Name'")
    raw_body = text[body_start:]
    if re.search(r"SHORTNAME|YYYY-MM-DD", raw_body):
        report(rel, "template placeholders (SHORTNAME, YYYY-MM-DD) left in the page")
    if "<!--" in raw_body:
        report(rel, COMMENT)
    body = strip_code_and_comments(raw_body)

    check_headings(rel, body, report)

    for key in sorted(citation_keys(body) - set(bib)):
        report(
            rel, f"cites [@{key}], which is not in references.bib {see('citations')}"
        )

    check_sections(rel, body, report)
    check_diagrams(rel, raw_body, report)

    if lst not in LISTS:
        folders = ", ".join("schemes/" + other for other in LISTS)
        report(rel, f"folder must be one of: {folders}")
    elif path.stem not in listed[lst]:
        report(rel, f"not listed in schemes.yml under '{lst}' {see('adding a scheme')}")

    for name, eprint in CRS_EPRINTS.items():
        if name in body and eprint not in body:
            report(rel, f"mentions {name} without linking https://{eprint}", warn=True)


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
            report(rel, "rename it to .md: pages are Markdown files")
        too_big = path.is_file() and wiki.size_problem(path, wiki.MAX_FILE)
        if too_big:
            report(rel, too_big)
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable
        for lineno, line in enumerate(lines, 1):
            hit = EMOJI.search(line)
            if hit:
                report(
                    f"{rel}:{lineno}", f"emoji U+{ord(hit.group()):04X} is not allowed"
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
                report(rel, problem)
        check_files(root, report)
        finish(report, {}, {})
    links = root / wiki.EXTERNAL_LINKS.relative_to(wiki.ROOT)
    policy = wiki.link_policy(read_or_empty(links))
    bib = check_bib(
        (root / "references.bib").read_text(encoding="utf-8"), policy, report
    )
    schemes, listed = check_schemes(
        (root / "schemes.yml").read_text(encoding="utf-8"), bib, report
    )
    check_index((root / "index.md").read_text(encoding="utf-8"), report)
    check_link_policy(root, policy, report)
    pages = {lst: 0 for lst in LISTS}
    for path in sorted((root / "schemes").rglob("*.md")):
        if path.parent.name in pages:
            pages[path.parent.name] += 1
        page_too_big = wiki.size_problem(path, wiki.MAX_PAGE)
        if page_too_big:
            report(path.relative_to(root).as_posix(), page_too_big)
            continue
        check_page(root, path, bib, listed, report)
    check_files(root, report)
    finish(report, schemes, pages)


def finish(
    report: Report, schemes: dict[str, list[Entry]], pages: dict[str, int]
) -> NoReturn:
    """Print what was found and exit: 1 if there are errors."""
    for w in report.warnings:
        print(f"warning: {w}")
    for e in report.errors:
        print(f"error:   {e}")
    for lst in LISTS if schemes else []:
        n, plural = pages[lst], "" if pages[lst] == 1 else "s"
        print(f"{lst}: {len(schemes[lst])} schemes listed, {n} page{plural}")
    print(f"lint: {len(report.errors)} error(s), {len(report.warnings)} warning(s).")
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
