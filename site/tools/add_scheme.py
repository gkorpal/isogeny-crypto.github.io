"""Add a scheme to the home page: its references.bib entry and schemes.yml line.

  make add-scheme ARGS='PAPER NAME [NAME ...] --list LIST --disc DISC'

  PAPER  the paper that introduces the scheme: an ePrint ID or URL (2026/1014),
         a DOI (10.1007/...), or the key of an entry already in references.bib
         (to list another scheme from the same paper)
  NAME   the scheme's name exactly as the paper writes it; give several names
         for a paper that introduces several schemes
  LIST   key-establishment or digital-signature
  DISC   technique shares, e.g. "torsion=50 quaternion=50" (CONTRIBUTING.md, "Home-page lists")

Examples:
  make add-scheme ARGS='2026/1014 "Updatable FESTA" --list key-establishment --disc "torsion=50 quaternion=50"'
  make add-scheme ARGS='10.1007/978-3-031-30589-4_10 M-SIDH MD-SIDH --list key-establishment --disc torsion=100'

The entry is built from Crossref (the published version) when the paper is in
proceedings, otherwise from the ePrint: then also give --venue and --year
(e.g. --venue ASIACRYPT --year 2026), and run `make verify-bib ARGS='--fix KEY'`
once the proceedings are out. Check the result against the paper; --dry-run
prints it without writing anything.
"""

import argparse
import re
import sys
import urllib.error

import wiki
from format_bib import format_entry, format_items, parse


def fail(msg):
    sys.exit(f"add_scheme: {msg}")


def paper_fields(paper, venue, year):
    """(etype, fields, messages) for a new references.bib entry."""
    notes = []
    ids, doi_match = wiki.eprint_id(paper), wiki.DOI_RE.search(paper)
    record = wiki.eprint_record(*ids) if ids else None
    if ids and not record:
        fail(f"ePrint {ids[0]}/{ids[1]} not found")
    if doi_match:
        work = wiki.crossref_work(doi_match.group(0))
        if not work:
            fail(f"DOI {doi_match.group(0)} not found in Crossref")
    elif record:
        work, status = wiki.find_doi(
            record["title"], record["authors"], year=int(year) if year else None
        )
        if status != "match":
            work = None
            notes.append(
                "No Crossref record matches the ePrint yet (proceedings not out?), "
                "so the entry comes from the ePrint."
            )
    else:
        fail(f"'{paper}' is not an ePrint ID/URL, a DOI, or a references.bib key")

    if work:
        etype, fields = wiki.crossref_fields(work)
        if etype == "inproceedings" and not any(
            re.search(r"\b(?:19|20)\d\d\b", c) for c in work.get("container-title", [])
        ):
            notes.append(
                f"Crossref's year {fields['year']} is when the proceedings were published: "
                "use the conference year (--year) if it differs."
            )
        if etype == "inproceedings" and fields["booktitle"] not in [
            v for _, v in wiki.VENUES
        ]:
            notes.append(
                f"Unknown venue '{fields['booktitle']}': shorten it (see {wiki.DOCS['bibliography']}) "
                "or pass --venue."
            )
    else:
        if not (venue and year):
            fail(
                "the paper isn't in Crossref yet: give --venue (e.g. ASIACRYPT) and --year (conference year)"
            )
        etype, fields = "inproceedings", {
            "author": " and ".join(record["authors"]),
            "title": record["title"],
        }
        notes.append(
            f"Once the proceedings are out, run: make verify-bib ARGS='--fix KEY'"
        )
    if venue:
        fields["journal" if etype == "article" else "booktitle"] = venue
    if year:
        fields["year"] = str(year)
    fields["url"] = record["url"] if record else f"https://doi.org/{fields['doi']}"
    if not record:
        notes.append(
            "url is the DOI link: if the paper has an IACR ePrint, set url to it."
        )
    return etype, fields, notes


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog="Details and examples: see the top of site/tools/add_scheme.py.",
    )
    ap.add_argument(
        "paper", help="ePrint ID or URL, DOI, or existing references.bib key"
    )
    ap.add_argument(
        "names",
        nargs="+",
        metavar="name",
        help="scheme name(s), exactly as the paper writes them",
    )
    ap.add_argument("--list", required=True, choices=wiki.LISTS)
    ap.add_argument(
        "--disc",
        required=True,
        help='technique shares, e.g. "torsion=50 quaternion=50" (techniques: '
        + ", ".join(wiki.technique_keys())
        + ")",
    )
    ap.add_argument("--broken", help="year the scheme was broken beyond repair")
    ap.add_argument(
        "--venue", help="short venue name (CRYPTO, PKC, ...), if not in Crossref yet"
    )
    ap.add_argument("--year", help="conference year, if not in Crossref yet")
    ap.add_argument(
        "--dry-run", action="store_true", help="print the changes without writing them"
    )
    args = ap.parse_args()

    if wiki.disc_problem(args.disc):
        fail(wiki.disc_problem(args.disc))
    for name in args.names:
        if wiki.value_problem(name):
            fail(f"name {wiki.value_problem(name)}")
        if wiki.lua_slug(name) != wiki.normalize(name):
            fail(
                f"'{name}' has a letter site/filters/schemes.lua can't fold; add it to FOLD there and in site/tools/wiki.py"
            )

    yml_text = wiki.SCHEMES_YML.read_text(encoding="utf-8")
    listed, _ = wiki.parse_schemes(yml_text)
    taken = {wiki.normalize(e["name"]): e for e in listed}
    for name in args.names:
        if wiki.normalize(name) in taken:
            fail(
                f"'{name}' is already in schemes.yml (line {taken[wiki.normalize(name)]['line']})"
            )

    items = list(parse(wiki.BIB.read_text(encoding="utf-8")))
    entries = {it[2]: it for it in items if it[0] == "entry"}
    slugs = [wiki.normalize(n) for n in args.names]
    notes, new_entry = [], None
    if args.paper in entries:
        key = args.paper
        missing = [n for n, s in zip(args.names, slugs) if s not in key.split("-")]
        if missing:
            fail(
                f"key '{key}' should contain {', '.join(wiki.normalize(n) for n in missing)}: "
                "rename it to a joint key (msidh-mdsidh style) and update schemes.yml"
            )
    else:
        key = "-".join(slugs)
        if key in entries:
            fail(
                f"references.bib already has [{key}]; pass the key as PAPER to reuse it"
            )
        etype, fields, notes = paper_fields(args.paper, args.venue, args.year)
        for it in entries.values():
            same = {dict(it[3]).get("doi"), dict(it[3]).get("url")} & {
                fields.get("doi"),
                fields.get("url"),
            }
            if same - {None}:
                fail(
                    f"this paper is already [{it[2]}] in references.bib; pass that key as PAPER"
                )
        new_entry = ("entry", etype, key, list(fields.items()))
        # Year order: after the last entry of the same or an earlier year.
        year = int(fields.get("year") or 0)
        pos = (
            max(
                [
                    i
                    for i, it in enumerate(items)
                    if it[0] == "entry"
                    and int(dict(it[3]).get("year", "0") or 0) <= year
                ],
                default=-1,
            )
            + 1
        )
        items.insert(pos, new_entry)

    lines = [
        wiki.scheme_line(
            {"name": n, "bib": key, "disc": args.disc, "broken": args.broken}
        )
        for n in args.names
    ]
    yml_lines = yml_text.splitlines()
    in_list = [e["line"] for e in listed if e["list"] == args.list]
    heading = next(
        i for i, l in enumerate(yml_lines, 1) if l.rstrip() == f"{args.list}:"
    )
    at = max(in_list, default=heading)  # append at the end of the list
    yml_lines[at:at] = lines

    if new_entry:
        print("references.bib:\n" + format_entry(*new_entry[1:]) + "\n")
    print("schemes.yml (" + args.list + "):\n" + "\n".join(lines) + "\n")
    for note in notes:
        print("note: " + note.replace("KEY", key))
    if args.dry_run:
        print("Dry run: nothing written.")
        return
    if new_entry:
        wiki.BIB.write_text(format_items(items), encoding="utf-8")
    wiki.SCHEMES_YML.write_text("\n".join(yml_lines) + "\n", encoding="utf-8")
    print("Written. Check the entry against the paper, then run: make lint")
    print(f"To start a page: make new-page ARGS='\"{args.names[0]}\"'")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as e:
        fail(f"network error ({e}); try again later")
