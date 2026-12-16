"""Check references.bib against Crossref, and fix what is safe to fix.

  make verify-bib                           # check every entry
  make verify-bib ARGS='ksidh csidh'        # check only these keys
  make verify-bib ARGS='--fix [keys]'       # also apply the safe fixes (see below)
  make verify-bib ARGS='--changed [BASE]'   # only entries changed since git BASE
                                            # (default origin/main), as in CI
  make verify-bib ARGS='--no-cache'         # ignore the one-week cache in .cache/

Crossref holds the published version, which is the reference. An entry is
matched by its doi field (or a DOI in its url); an entry without one is
searched for by title and first author. An entry with no Crossref record yet
(accepted, proceedings not out) is checked against its IACR ePrint instead.

Each finding has a level:
  fix   safe to apply automatically; --fix writes it to references.bib:
        the doi (exact match only), missing pages/volume/number, and the
        capitalization of the title or an author's name
  diff  probably an error that needs a person: wording of the title, authors,
        pages or year differ
  note  worth a look: a possible DOI with a different title, a given name
        that differs, an ePrint whose title or authors differ

Exits 1 if any diff remains, except with --changed (make test, CI): there a
diff is a warning, printed as a "warning:" line naming the entries, and the
exit code is 0, because Crossref and an entry can differ for good reasons
(an ePrint title, say). The reviewer decides.

Needs network access the first time; answers are cached for a week. Optional:
set BIBCHECK_MAILTO to an email address to use Crossref's faster "polite"
pool (sent to Crossref only).
"""

import argparse
import re
import subprocess
import sys
import unicodedata
import urllib.error
from collections.abc import Iterator

import wiki
from format_bib import BibEntry, format_items, parse

# (level, message, fix): a fix is (field, new value), or None.
Finding = tuple[str, str, tuple[str, str] | None]


def bib_authors(fields: dict[str, str]) -> list[str]:
    return [
        a.strip()
        for a in re.split(r"\s+and\s+", wiki.clean(fields.get("author", "")))
        if a.strip()
    ]


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def compare_authors(
    ours: list[str], theirs: list[tuple[str, str]], level: str
) -> Iterator[Finding]:
    """theirs: [(full name, family name)]."""
    if len(ours) != len(theirs):
        names = "; ".join(f for f, _ in theirs)
        yield level, f"{len(ours)} authors, source has {len(theirs)}: {names}", None
        return
    if sorted(map(wiki.fold, ours)) == sorted(wiki.fold(f) for f, _ in theirs) and [
        wiki.fold(a) for a in ours
    ] != [wiki.fold(f) for f, _ in theirs]:
        yield level, "author order differs: " + "; ".join(f for f, _ in theirs), None
        return
    fixed: list[str] = list(ours)
    changes: list[str] = []
    for i, (mine, (full, family)) in enumerate(zip(ours, theirs)):
        if _nfc(mine) == _nfc(full) or re.sub(r"\W", "", mine) == re.sub(
            r"\W", "", full
        ):
            continue
        if _nfc(mine).lower() == _nfc(full).lower() and level == "diff":
            fixed[i] = full
            changes.append(f"'{mine}' -> '{full}'")
        elif wiki.fold(mine) == wiki.fold(full):
            yield (
                "note",
                f"author {i + 1}: '{mine}', source writes '{full}' (accents)",
                None,
            )
        elif family and wiki.fold(mine).endswith(wiki.fold(family)):
            if wiki.fold(mine)[:1] != wiki.fold(full)[:1]:
                yield "note", f"author {i + 1}: '{mine}', source writes '{full}'", None
            # same family name and initial ("Steven D." vs "S. D."): fine
        else:
            yield level, f"author {i + 1}: '{mine}', source writes '{full}'", None
    if changes:
        yield "fix", "author capitalization: " + ", ".join(changes), (
            "author",
            " and ".join(fixed),
        )


def compare_title(title: str, theirs: str, level: str) -> Iterator[Finding]:
    if wiki.fold(title) != wiki.fold(theirs):
        yield level, f"title differs: source has '{wiki.clean(theirs)}'", None
    elif level == "diff":
        cased = wiki.apply_case(title, theirs)
        if cased and cased != wiki.strip_braces(title):
            yield "fix", f"title capitalization: '{cased}'", ("title", cased)


def check_crossref(
    etype: str, fields: dict[str, str], work: wiki.Work
) -> Iterator[Finding]:
    """Compare an entry with its Crossref record."""
    yield from compare_authors(bib_authors(fields), wiki.crossref_authors(work), "diff")
    yield from compare_title(fields.get("title", ""), wiki.full_title(work), "diff")

    # The bib uses the conference year; proceedings may appear a year later.
    year, ours = wiki.crossref_year(work, etype), int(fields.get("year", "0") or 0)
    if year and year != ours and not (etype == "inproceedings" and year == ours + 1):
        yield "diff", f"year {ours}, Crossref has {year}", None

    page = re.sub(
        r"^(\d+)\s*[-–]+\s*(\d+)$", r"\1--\2", (work.get("page") or "").strip()
    )
    if page and not fields.get("pages"):
        yield "fix", f"add pages = {{{page}}}", ("pages", page)
    elif page and fields.get("pages") != page:
        yield "diff", f"pages {fields.get('pages')}, Crossref has {page}", None

    for name, key in (("volume", "volume"), ("number", "issue")):
        if etype == "article" and work.get(key):
            if not fields.get(name):
                yield "fix", f"add {name} = {{{work[key]}}}", (name, str(work[key]))
            elif fields[name] != str(work[key]):
                yield "diff", f"{name} {fields[name]}, Crossref has {work[key]}", None


def check_entry(etype: str, fields: dict[str, str]) -> Iterator[Finding]:
    """Check one entry."""
    doi = fields.get("doi")
    if not doi:
        m = wiki.DOI_RE.search(fields.get("url", ""))
        doi = m.group(0).rstrip(".") if m else None
        if doi:
            yield "fix", f"add doi = {{{doi}}} (from the url)", ("doi", doi)
    work = wiki.crossref_work(doi) if doi else None
    if doi and work is None:
        yield "diff", f"doi {doi} is not in Crossref", None
        return
    if not doi:
        year = int(fields["year"]) if fields.get("year", "").isdigit() else None
        work, status = wiki.find_doi(
            fields.get("title", ""), bib_authors(fields), etype, year
        )
        if work and status == "match":
            found = work["DOI"]
            yield (
                "fix",
                f"add doi = {{{found}}} (same title and first author)",
                ("doi", found),
            )
        elif work and status == "check":
            title = wiki.clean(wiki.full_title(work))
            yield "note", f"possibly doi {work['DOI']}: {title}", None
            work = None
    if work:
        yield from check_crossref(etype, fields, work)
        return

    ids = wiki.eprint_id(fields.get("url", ""))
    record = wiki.eprint_record(*ids) if ids else None
    if record:
        yield "note", "no Crossref record yet; checked against the ePrint", None
        yield from compare_authors(
            bib_authors(fields),
            [(a, a.split()[-1] if a.split() else "") for a in record["authors"]],
            "note",
        )
        yield from compare_title(fields.get("title", ""), record["title"], "note")
    else:
        yield "note", "not found in Crossref, and the url is not an ePrint", None


def changed_keys(base: str) -> set[str] | None:
    """Keys whose entry is new or differs from references.bib at git revision base."""
    try:
        old = subprocess.run(
            [wiki.GIT, "show", f"{base}:references.bib"],
            cwd=wiki.ROOT,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        print(
            f"verify_bib: can't read references.bib at '{base}'; checking every entry"
        )
        return None
    before = {it.key: it for it in parse(old) if isinstance(it, BibEntry)}
    return {
        it.key
        for it in parse(wiki.BIB.read_text(encoding="utf-8"))
        if isinstance(it, BibEntry) and before.get(it.key) != it
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").split("\n\n")[0],
        epilog="Details: see the top of site/tools/verify_bib.py.",
    )
    ap.add_argument("keys", nargs="*", help="only check these references.bib keys")
    ap.add_argument(
        "--fix", action="store_true", help="write the safe fixes to references.bib"
    )
    ap.add_argument(
        "--changed",
        nargs="?",
        const="origin/main",
        metavar="BASE",
        help="only entries added or changed since git BASE (default origin/main)",
    )
    ap.add_argument(
        "--no-cache", action="store_true", help="ignore cached Crossref/ePrint answers"
    )
    args = ap.parse_args()
    wiki.USE_CACHE = not args.no_cache

    items = list(parse(wiki.BIB.read_text(encoding="utf-8")))
    entries = [it for it in items if isinstance(it, BibEntry)]
    keys = {it.key for it in entries}
    unknown = set(args.keys) - keys
    if unknown:
        sys.exit(f"verify_bib: no such key(s): {', '.join(sorted(unknown))}")
    selected = set(args.keys) or keys
    if args.changed:
        changed = changed_keys(args.changed)
        if changed is not None:
            selected &= changed
            if not selected:
                print("verify_bib: no new or changed entries.")
                return 0

    counts = {"fix": 0, "diff": 0, "note": 0}
    differ: list[str] = []
    for item in entries:
        key = item.key
        if key not in selected:
            continue
        fields = dict(item.fields)
        findings = list(check_entry(item.type, fields))
        if not findings:
            continue
        print(f"[{key}]")
        for level, message, fix in findings:
            counts[level] += 1
            if level == "diff" and key not in differ:
                differ.append(key)
            if level == "fix" and args.fix and fix:
                fields[fix[0]] = fix[1]
                level = "fixed"
            print(f"  {level:<5}  {message}")
        if args.fix:
            item.fields = list(fields.items())

    if args.fix and counts["fix"]:
        wiki.BIB.write_text(format_items(items), encoding="utf-8")
    if args.fix:
        fixes = f"{counts['fix']} fixed."
    else:
        fixes = f"{counts['fix']} fix" + (
            " (apply with --fix)." if counts["fix"] else "."
        )
    print(
        f"\nverify_bib: {len(selected)} entries checked: {counts['diff']} diff, "
        f"{counts['note']} note, {fixes}"
    )
    if args.changed and differ:
        verb = "differs" if len(differ) == 1 else "differ"
        print(
            wiki.message(
                "references.bib",
                wiki.Problem(
                    f"{', '.join(differ)} {verb} from Crossref's record, as shown "
                    "above.",
                    "nothing, unless the reviewer asks: the reviewer compares the "
                    "entries with the papers and decides. " + wiki.see("bibliography"),
                ),
                warn=True,
            )
            + "\n"
        )
        return 0
    return 1 if counts["diff"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.URLError as e:
        # With --changed (CI, make test) the check is advice: an outage isn't a failure.
        advice = "--changed" in sys.argv
        print(
            wiki.message(
                "verify_bib",
                wiki.Problem(
                    f"Crossref or IACR ePrint could not be reached ({e}), so the "
                    "entries were not checked.",
                    "run the check again later.",
                ),
                warn=advice,
            )
            + "\n",
            file=sys.stderr,
        )
        sys.exit(0 if advice else 1)
