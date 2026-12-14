"""Start a scheme page from its template.

  make new-page ARGS='NAME'      (quote a NAME with spaces: ARGS='"Updatable FESTA"')

NAME is the scheme's name as listed in schemes.yml (add it first with
`make add-scheme`). Creates schemes/<list>/<name>.qmd from
site/templates/<list>.qmd, with the title, today's date and the citation key
filled in, and `draft: true` so it stays hidden from the site until it is
ready. Then write it following CONTRIBUTING.md §6 and preview it with
`make preview`. (A broken scheme's banner is added when the site renders,
from schemes.yml.)
"""
import argparse
import datetime
import sys

import wiki

def fail(msg):
    sys.exit(f"new_page: {msg}")

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 epilog="Details: see the top of site/tools/new_page.py.")
    ap.add_argument("name", help="the scheme's name, as in schemes.yml")
    args = ap.parse_args()

    entries, _ = wiki.parse_schemes(wiki.SCHEMES_YML.read_text(encoding="utf-8"))
    slug = wiki.normalize(args.name)
    match = [e for e in entries if wiki.normalize(e["name"]) == slug]
    if not match:
        fail(f"'{args.name}' is not in schemes.yml; add it first with: make add-scheme")
    scheme = match[0]
    path = wiki.ROOT / "schemes" / scheme["list"] / f"{slug}.qmd"
    if path.exists():
        fail(f"{path.relative_to(wiki.ROOT)} already exists")

    text = (wiki.TEMPLATES / f"{scheme['list']}.qmd").read_text(encoding="utf-8")
    name = scheme["name"]
    title = f"'{name}'" if "\\" in name or '"' in name else f'"{name}"'  # YAML: no escapes in '...'
    text = text.replace('title: "SHORTNAME"', f"title: {title}", 1)
    text = text.replace("date: YYYY-MM-DD", f"date: {datetime.date.today().isoformat()}", 1)
    text = text.replace("Cite [@key].", f"Cite [@{scheme['bib']}].", 1)

    path.write_text(text, encoding="utf-8")
    rel = path.relative_to(wiki.ROOT).as_posix()
    print(f"Created {rel} (a draft: hidden from the site until you delete `draft: true`).")
    print("Fill in the subtitle and sections (CONTRIBUTING.md §6), then: make preview, make lint")

if __name__ == "__main__":
    main()
