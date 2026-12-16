"""Check the wiki sources against the rules in CONTRIBUTING.md and STYLE.md.

Run:  make lint   (or: python3 site/tools/lint.py [ROOT], ROOT being another
copy of the wiki, as site/tests/test_lint.py uses)
Runs before rendering in CI; exits non-zero if any error is found. Messages
name the guide's section to read (wiki.DOCS).

  references.bib  canonical format (site/tools/format_bib.py: an entry that
                  differs is printed as it should be written), duplicate keys/URLs/DOIs,
                  misspelled or missing fields, entries in year order, and
                  only scheme papers (every entry used in schemes.yml)
  schemes.yml     line format, fields, disc percentages, broken year, and a
                  references.bib entry for every scheme
  index.md        a placeholder for each list in schemes.yml
  every page      no <!-- comments -->: pages are built without raw HTML, so
                  a comment would show as text
  schemes/**      filename, frontmatter (no `draft:`), section order, citations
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

Ends by printing, per list, how many schemes are listed and how many have pages.
"""

import re
import subprocess
import sys

from pathlib import Path

import wiki
from format_bib import format_bib, format_entry, parse
from wiki import (
    DOCS,
    GIT,
    LISTS,
    disc_problem,
    frontmatter,
    lua_slug,
    normalize,
    parse_schemes,
)

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else wiki.ROOT

SECTIONS = ["Overview", "Scheme Design", "Security Assumptions", "Progress"]
# Couveignes' and Rostovtsev-Stolbunov's unpublished preprints started the field. They are not
# scheme papers, so references.bib does not hold them: pages that name them link their ePrints.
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

COMMENT = "remove the <!-- comment -->: pages are built without raw HTML, so it would show as text on the page"

errors, warnings = [], []


def report(where, msg, warn=False):
    (warnings if warn else errors).append(f"{where}: {msg}")


def strip_code_and_comments(text):
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def see(doc):
    return f"(see {DOCS[doc]})"


def section_body(body, name):
    m = re.search(rf"^## {name}.*?$(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1).strip() if m else None


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def unwritten(text):
    """A section not yet written starts with a paragraph "TODO" or "TODO: ..."."""
    first = text.strip().splitlines()[0].strip()
    return bool(re.fullmatch(r"TODO(:\s+\S.*)?", first))


def citation_keys(text):
    keys = set()
    for group in re.findall(r"\[[^\[\]]*@[^\[\]]*\]", text):
        for key in re.findall(r"(?<![\w\\])@([\w][\w:.#$%&\-+?<>~/]*)", group):
            keys.add(key.rstrip(".,;:"))
    return keys


# --- references.bib ------------------------------------------------------

bib_text = (ROOT / "references.bib").read_text(encoding="utf-8")
if format_bib(bib_text) != bib_text:
    # Each entry whose canonical form is not in the file as it stands is shown
    # as it should be written, so it can be fixed in the browser as well.
    misformatted = [
        item
        for item in parse(bib_text)
        if item[0] == "entry" and format_entry(*item[1:]) not in bib_text
    ]
    for _, etype, key, fields in misformatted:
        report(
            f"references.bib [{key}]",
            "not in the canonical layout. Write it exactly as:\n\n"
            + format_entry(etype, key, fields)
            + f"\n\nor run `make format` {see('bibliography')}",
        )
    if not misformatted:
        report(
            "references.bib",
            "blank lines or comments between entries are not in the canonical "
            f"layout; run `make format` {see('bibliography')}",
        )

bib = {}  # key -> {field: value}, in file order
urls = {}
for item in parse(bib_text):
    if item[0] == "text":
        continue
    _, etype, key, field_list = item
    fields = dict(field_list)
    where = f"references.bib [{key}]"
    if key in bib:
        report(where, "duplicate key")
    bib[key] = fields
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
            "doi must be the bare DOI, e.g. 10.1007/978-3-030-03332-3_15 (no https://doi.org/)",
        )
    for u in {fields.get("url", "").rstrip("/"), fields.get("doi", "")} - {""}:
        if u in urls:
            report(where, f"same url or doi as [{urls[u]}]: duplicate entry?")
        urls[u] = key

keys = list(bib)
for prev, key in zip(keys, keys[1:]):
    if int(bib[key].get("year", 0) or 0) < int(bib[prev].get("year", 0) or 0):
        report(
            f"references.bib [{key}]",
            f"entries must be in year order (comes after [{prev}])",
        )

# --- schemes.yml ---------------------------------------------------------

entries, problems = parse_schemes((ROOT / "schemes.yml").read_text(encoding="utf-8"))
for lineno, msg in problems:
    report(f"schemes.yml:{lineno}", msg)
schemes = {
    lst: [(f"schemes.yml:{e['line']}", e) for e in entries if e["list"] == lst]
    for lst in LISTS
}

listed = {lst: set() for lst in LISTS}  # list -> page slugs
used_keys = {}  # bib key -> slugs of its schemes
for lst, entries in schemes.items():
    for where, f in entries:
        name, key, slug = f["name"], f["bib"], normalize(f["name"])
        if lua_slug(name) != slug:
            report(
                where,
                f"'{name}' has a letter site/filters/schemes.lua can't fold; add it to FOLD there and in site/tools/wiki.py",
            )
        if any(slug in listed[l] for l in LISTS):
            report(where, f"'{name}' is listed twice")
        listed[lst].add(slug)
        used_keys.setdefault(key, set()).add(slug)
        if key not in bib:
            report(where, f"bib key '{key}' is not in references.bib")
        elif slug not in key.split("-"):
            report(
                where,
                f"bib key for '{name}' should be '{slug}' (or a joint key containing it, like msidh-mdsidh)",
            )
        if "disc" in f and disc_problem(f["disc"]):
            report(where, disc_problem(f["disc"]))
        if "broken" in f:
            year = bib.get(key, {}).get("year", "0")
            if not re.fullmatch(r"\d{4}", f["broken"]):
                report(where, "broken must be a four-digit year")
            elif year.isdigit() and int(f["broken"]) < int(year):
                report(where, f"broken {f['broken']} is before the paper's year {year}")

for key in bib:
    for part in key.split("-"):
        if part not in used_keys.get(key, set()):
            report(
                f"references.bib [{key}]",
                f"'{part}' is not a scheme in schemes.yml. references.bib holds only "
                f"scheme papers; cite follow-up work with an ePrint link {see('bibliography')}",
            )

# --- index.md ------------------------------------------------------------

index_text = (ROOT / "index.md").read_text(encoding="utf-8")
for lst in LISTS:
    if f'{{.scheme-list list="{lst}"}}' not in index_text:
        report("index.md", f'missing the placeholder ::: {{.scheme-list list="{lst}"}}')
if "<!--" in index_text:
    report("index.md", COMMENT)

# --- scheme pages --------------------------------------------------------

pages = {lst: 0 for lst in LISTS}
for path in sorted((ROOT / "schemes").rglob("*.md")):
    rel = path.relative_to(ROOT).as_posix()
    lst = path.parent.name
    text = path.read_text(encoding="utf-8")

    if not re.fullmatch(r"[a-z0-9]+\.md", path.name):
        report(rel, "filename must be lowercase letters and digits only")

    meta, body_start = frontmatter(text)
    if lst in pages:
        pages[lst] += 1
    if "draft" in meta:
        report(
            rel,
            "remove `draft:` from the frontmatter: every page is published as it stands, and a section "
            f"not yet written reads TODO {see('page structure')}",
        )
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

    if re.search(r"^>\s*Broken", text, re.M | re.I):
        report(
            rel,
            "remove the hand-written 'Broken' banner: it is added from schemes.yml ('broken: YEAR')",
        )
    if meta.get("subtitle") == "Expanded Name":
        report(rel, "subtitle is still the template's 'Expanded Name'")
    raw_body = text[body_start:]
    if re.search(r"SHORTNAME|YYYY-MM-DD", raw_body):
        report(rel, "template placeholders (SHORTNAME, YYYY-MM-DD) left in the page")
    if "<!--" in raw_body:
        report(rel, COMMENT)
    body = strip_code_and_comments(raw_body)

    if re.search(r"^# ", body, re.M):
        report(rel, "don't use '#' headings; the title comes from the frontmatter")
    h2 = [
        re.sub(r"\s*\{.*\}\s*$", "", h).strip()
        for h in re.findall(r"^## (.*)$", body, re.M)
    ]
    if "References" in h2:
        report(rel, "remove the 'References' section; it is added automatically")
    if h2 != SECTIONS:
        report(
            rel,
            f"sections must be {' / '.join(SECTIONS)}, found {' / '.join(h2) or 'none'} "
            f"{see('page structure')}",
        )

    for key in sorted(citation_keys(body) - set(bib)):
        report(
            rel, f"cites [@{key}], which is not in references.bib {see('citations')}"
        )

    for name in SECTIONS:
        text = section_body(body, name)
        if text is None:
            continue  # reported above, with the section order
        if not text:
            report(
                rel,
                f"section '{name}' is empty: write it, or write TODO {see('page structure')}",
            )
        elif unwritten(text):
            if name == "Overview":
                report(
                    rel,
                    f"the Overview is required: replace its TODO with the Overview {see('page structure')}",
                )
            for para in paragraphs(text):
                if not unwritten(para):
                    report(
                        rel,
                        f"section '{name}' is not yet written, so it holds only paragraphs that start "
                        f"with TODO; found '{para.strip()[:40]}'. Once you write the section, delete "
                        f"its TODO lines {see('page structure')}",
                    )
                    break
        elif name == "Overview" and not citation_keys(text):
            report(
                rel,
                f"the Overview must cite the paper that introduces the scheme {see('citations')}",
            )
        elif name == "Progress":
            for para in paragraphs(text):
                if not re.match(r"([-*+] |\s)", para):
                    report(
                        rel,
                        f"Progress holds bullets only (- ...); found '{para.strip()[:40]}' {see('progress')}",
                    )
                    break

    # Diagrams, also those indented in a list: each needs a text alternative.
    for n, block in enumerate(
        re.findall(r'^[ \t]*```\{(\.tikz(?:[^}"]|"[^"]*")*)\}', raw_body, re.M), 1
    ):
        alt = re.search(r'fig-alt="([^"]*)"', block)
        if not alt or not alt.group(1).strip():
            report(
                rel,
                f"diagram {n} has no fig-alt text, which describes it to readers who cannot see it {see('math')}",
            )
        elif re.match(r"\s*TODO\b", alt.group(1)):
            report(rel, f"diagram {n}: its fig-alt text is still TODO {see('math')}")

    if lst not in LISTS:
        report(
            rel, f"folder must be one of: {', '.join('schemes/' + l for l in LISTS)}"
        )
    elif path.stem not in listed[lst]:
        report(rel, f"not listed in schemes.yml under '{lst}' {see('adding a scheme')}")

    for name, eprint in CRS_EPRINTS.items():
        if name in body and eprint not in body:
            report(rel, f"mentions {name} without linking https://{eprint}", warn=True)

# --- every file Git would commit: emoji, .qmd files --------------------------


def repo_files():
    try:
        out = subprocess.run(
            [GIT, "ls-files", "-co", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout
        return [ROOT / f for f in out.splitlines()]
    except (
        OSError,
        subprocess.CalledProcessError,
    ):  # no git: walk, skipping generated dirs
        skip = {".git", "docs", ".tikz-cache", "papers", "__pycache__"}
        return [
            p
            for p in ROOT.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(ROOT).parts)
        ]


for path in repo_files():
    if path.suffix == ".qmd" and path.is_file():
        report(
            path.relative_to(ROOT).as_posix(),
            "rename it to .md: pages are Markdown files",
        )
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        continue  # binary or unreadable
    for lineno, line in enumerate(lines, 1):
        hit = EMOJI.search(line)
        if hit:
            report(
                f"{path.relative_to(ROOT).as_posix()}:{lineno}",
                f"emoji U+{ord(hit.group()):04X} is not allowed",
            )

# --- summary -------------------------------------------------------------

for w in warnings:
    print(f"warning: {w}")
for e in errors:
    print(f"error:   {e}")
for lst in LISTS:
    print(
        f"{lst}: {len(schemes[lst])} schemes listed, {pages[lst]} page{'' if pages[lst] == 1 else 's'}"
    )
print(f"lint: {len(errors)} error(s), {len(warnings)} warning(s).")
sys.exit(1 if errors else 0)
