"""Check the wiki sources against the rules in CONTRIBUTING.md.

Run from the repository root:  python3 scripts/lint.py   (or: npm run lint)
Runs before rendering in CI; exits non-zero if any error is found.

  references.bib  canonical format (scripts/format_bib.py), duplicate keys/URLs/DOIs,
                  misspelt or missing fields, entries in year order, and
                  only scheme papers (every entry used in schemes.yml)
  schemes.yml     line format, fields, disc percentages, broken year, and a
                  references.bib entry for every scheme
  index.qmd       a placeholder for each list in schemes.yml
  schemes/**      filename, frontmatter, section order, citations that
                  exist, Overview cites the paper, no template leftovers or
                  hand-written "Broken" banner (generated from schemes.yml),
                  Progress placeholder format,
                  page listed in schemes.yml, Couveignes / Rostovtsev-Stolbunov
                  linked to their ePrints
  all files       no emoji (every file Git would commit)

Ends by printing, per list, how many schemes are listed and how many have
pages (published and draft).

Pages with `draft: true` are only checked for their filename. Pages in
LEGACY predate the template: their problems are reported as warnings
until they are rewritten (then remove them from the set).
"""
import re
import subprocess
import sys

from format_bib import format_bib, parse
from wiki import LISTS, ROOT, disc_problem, lua_slug, normalize, parse_schemes

SECTIONS = ["Overview", "Scheme Design", "Security Assumptions", "Progress"]
LEGACY = set()
CRS_EPRINTS = {"Couveignes": "eprint.iacr.org/2006/291", "Rostovtsev": "eprint.iacr.org/2006/145"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")

BIB_FIELDS = {
    "author", "title", "booktitle", "journal", "year", "pages", "publisher",
    "url", "volume", "number", "doi", "editor", "series", "note", "month",
}
BIB_REQUIRED = {
    "inproceedings": {"author", "title", "booktitle", "year", "url"},
    "article": {"author", "title", "journal", "year", "url"},
    "misc": {"author", "title", "year", "url"},
}

errors, warnings = [], []

def report(where, msg, warn=False):
    (warnings if warn else errors).append(f"{where}: {msg}")

def strip_code_and_comments(text):
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)

def citation_keys(text):
    keys = set()
    for group in re.findall(r"\[[^\[\]]*@[^\[\]]*\]", text):
        for key in re.findall(r"(?<![\w\\])@([\w][\w:.#$%&\-+?<>~/]*)", group):
            keys.add(key.rstrip(".,;:"))
    return keys

# --- references.bib ------------------------------------------------------

bib_text = (ROOT / "references.bib").read_text(encoding="utf-8")
if format_bib(bib_text) != bib_text:
    report("references.bib", "not in canonical format; run `npm run format`")

bib = {}   # key -> {field: value}, in file order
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
        report(where, f"missing field(s): {', '.join(sorted(missing))}")
    if not re.fullmatch(r"\d{4}", fields.get("year", "")):
        report(where, "year must be four digits")
    if "pages" in fields and not re.fullmatch(r"\d+(--\d+)?", fields["pages"]):
        report(where, "pages must look like 12--34")
    if re.search(r"\\['\"`^~=.cuvH]", " ".join(fields.values())):
        report(where, "write accented letters as Unicode (é), not LaTeX (\\'e)")
    if "doi" in fields and not re.fullmatch(r"10\.\d{4,9}/\S+", fields["doi"]):
        report(where, "doi must be the bare DOI, e.g. 10.1007/978-3-030-03332-3_15 (no https://doi.org/)")
    for u in {fields.get("url", "").rstrip("/"), fields.get("doi", "")} - {""}:
        if u in urls:
            report(where, f"same url or doi as [{urls[u]}]: duplicate entry?")
        urls[u] = key

keys = list(bib)
for prev, key in zip(keys, keys[1:]):
    if int(bib[key].get("year", 0) or 0) < int(bib[prev].get("year", 0) or 0):
        report(f"references.bib [{key}]", f"entries must be in year order (comes after [{prev}])")

# --- schemes.yml ---------------------------------------------------------

entries, problems = parse_schemes((ROOT / "schemes.yml").read_text(encoding="utf-8"))
for lineno, msg in problems:
    report(f"schemes.yml:{lineno}", msg)
schemes = {lst: [(f"schemes.yml:{e['line']}", e) for e in entries if e["list"] == lst] for lst in LISTS}

listed = {lst: set() for lst in LISTS}   # list -> page slugs
used_keys = {}                           # bib key -> slugs of its schemes
for lst, entries in schemes.items():
    for where, f in entries:
        name, key, slug = f["name"], f["bib"], normalize(f["name"])
        if lua_slug(name) != slug:
            report(where, f"'{name}' has a letter scripts/schemes.lua can't fold; add it to FOLD there and in scripts/wiki.py")
        if any(slug in listed[l] for l in LISTS):
            report(where, f"'{name}' is listed twice")
        listed[lst].add(slug)
        used_keys.setdefault(key, set()).add(slug)
        if key not in bib:
            report(where, f"bib key '{key}' is not in references.bib")
        elif slug not in key.split("-"):
            report(where, f"bib key for '{name}' should be '{slug}' (or a joint key containing it, like msidh-mdsidh)")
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
            report(f"references.bib [{key}]", f"'{part}' is not a scheme in schemes.yml. references.bib holds only "
                   "scheme papers; cite follow-up work with an ePrint link (CONTRIBUTING.md §6.6)")

# --- index.qmd -----------------------------------------------------------

index_text = (ROOT / "index.qmd").read_text(encoding="utf-8")
for lst in LISTS:
    if f'{{.scheme-list list="{lst}"}}' not in index_text:
        report("index.qmd", f'missing the placeholder ::: {{.scheme-list list="{lst}"}}')

# --- scheme pages --------------------------------------------------------

pages = {lst: {"published": 0, "draft": 0} for lst in LISTS}
for path in sorted((ROOT / "schemes").rglob("*.qmd")):
    rel = path.relative_to(ROOT).as_posix()
    lst = path.parent.name
    legacy = rel in LEGACY
    text = path.read_text(encoding="utf-8")

    if not re.fullmatch(r"[a-z0-9]+\.qmd", path.name):
        report(rel, "filename must be lowercase letters and digits only")

    fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    meta = dict(re.findall(r"^(\w[\w-]*):\s*(.*?)\s*$", fm.group(1), re.M)) if fm else {}
    meta = {k: v.strip("\"'") for k, v in meta.items()}
    if lst in pages:
        pages[lst]["draft" if meta.get("draft") == "true" else "published"] += 1
    if meta.get("draft") == "true":
        continue
    for field in ("title", "subtitle", "date"):
        if not meta.get(field):
            report(rel, f"frontmatter is missing '{field}'", legacy)
    if meta.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta["date"]):
        report(rel, "date must be YYYY-MM-DD", legacy)
    if meta.get("title") and normalize(meta["title"]) != path.stem:
        report(rel, f"filename should be '{normalize(meta['title'])}.qmd' to match the title", legacy)

    if re.search(r"^>\s*Broken", text, re.M | re.I):
        report(rel, "remove the hand-written 'Broken' banner: it is added from schemes.yml ('broken: YEAR')")
    if meta.get("subtitle") == "Expanded Name":
        report(rel, "subtitle is still the template's 'Expanded Name'", legacy)
    raw_body = text[fm.end():] if fm else text
    if re.search(r"SHORTNAME|YYYY-MM-DD|<!--", raw_body):
        report(rel, "template placeholders or <!-- comments --> left in the page", legacy)
    body = strip_code_and_comments(raw_body)

    if re.search(r"^# ", body, re.M):
        report(rel, "don't use '#' headings; the title comes from the frontmatter", legacy)
    h2 = [re.sub(r"\s*\{.*\}\s*$", "", h).strip() for h in re.findall(r"^## (.*)$", body, re.M)]
    if "References" in h2:
        report(rel, "remove the 'References' section; it is added automatically", legacy)
    if h2 != SECTIONS:
        report(rel, f"sections must be {' / '.join(SECTIONS)}, found {' / '.join(h2) or 'none'}", legacy)

    for key in sorted(citation_keys(body) - set(bib)):
        report(rel, f"cites [@{key}], which is not in references.bib")
    overview = re.search(r"^## Overview.*?$(.*?)(?=^## |\Z)", body, re.S | re.M)
    if overview and not citation_keys(overview.group(1)):
        report(rel, "Overview must cite the paper that introduces the scheme", legacy)

    progress = re.search(r"^## Progress.*?$(.*?)(?=^## |\Z)", body, re.S | re.M)
    lines = progress.group(1).strip().splitlines() if progress else []
    if lines and lines[0].startswith("TODO"):
        if not re.fullmatch(r"TODO(: ePrint \d{4}/\d+(, \d{4}/\d+)*\.)?", lines[0].strip()):
            report(rel, "Progress placeholder must be 'TODO' or 'TODO: ePrint 2019/890, 2023/779.'", legacy)
        for line in lines[1:]:
            if line.strip() and not line.startswith("TODO note"):
                report(rel, f"Progress placeholder: unexpected line '{line.strip()[:40]}' (CONTRIBUTING.md §6.6)", legacy)
                break

    for block in re.findall(r"^```\{(\.tikz[^}]*)\}", raw_body, re.M):
        if "fig-alt=" not in block:
            report(rel, "TikZ diagram has no fig-alt text", warn=True)

    if lst not in LISTS:
        report(rel, f"folder must be one of: {', '.join('schemes/' + l for l in LISTS)}")
    elif path.stem not in listed[lst]:
        report(rel, f"not listed in schemes.yml under '{lst}'", legacy)

    for name, eprint in CRS_EPRINTS.items():
        if name in body and eprint not in body:
            report(rel, f"mentions {name} without linking https://{eprint}", warn=True)

# --- emoji, in every file Git would commit ---------------------------------

def repo_files():
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
        return [ROOT / f for f in out.splitlines()]
    except (OSError, subprocess.CalledProcessError):  # no git: walk, skipping generated dirs
        skip = {".git", "node_modules", "docs", "_site", ".quarto", ".contributors",
                ".tikz-cache", "papers", "__pycache__"}
        return [p for p in ROOT.rglob("*") if p.is_file() and not skip & set(p.relative_to(ROOT).parts)]

for path in repo_files():
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        continue  # binary or unreadable
    for lineno, line in enumerate(lines, 1):
        hit = EMOJI.search(line)
        if hit:
            report(f"{path.relative_to(ROOT).as_posix()}:{lineno}", f"emoji U+{ord(hit.group()):04X} is not allowed")

# --- summary -------------------------------------------------------------

for w in warnings:
    print(f"warning: {w}")
for e in errors:
    print(f"error:   {e}")
for lst in LISTS:
    print(f"{lst}: {len(schemes[lst])} schemes listed, {pages[lst]['published']} pages published, "
          f"{pages[lst]['draft']} drafts")
print(f"lint: {len(errors)} error(s), {len(warnings)} warning(s).")
sys.exit(1 if errors else 0)
