"""Start a scheme page from its template.

  make new-page ARGS='NAME'    (quote a NAME with spaces: ARGS='"Updatable FESTA"')

NAME is the scheme's name as listed in schemes.yml (add it first with
`make add-scheme`). Creates schemes/<list>/<name>.md from
site/templates/<list>.md, with the title, today's date and the citation key
filled in. Each section starts as a TODO line saying what to write. The page
is published as soon as it is merged, so write at least the subtitle and the
Overview: `make lint` fails until both are done. A section not yet written
keeps its TODO. Rules: STYLE.md, "Page structure". Preview with `make preview`.
(A broken scheme's banner is added when the site renders, from schemes.yml.)
"""

import argparse
import datetime
import sys
from typing import NoReturn

import wiki


def page_text(scheme: wiki.Entry, today: str) -> str:
    """The new page for a schemes.yml entry, from its list's template."""
    text = (wiki.TEMPLATES / f"{scheme['list']}.md").read_text(encoding="utf-8")
    name = scheme["name"]
    # YAML: no escapes in '...'
    title = f"'{name}'" if "\\" in name or '"' in name else f'"{name}"'
    text = text.replace('title: "SHORTNAME"', f"title: {title}", 1)
    text = text.replace("date: YYYY-MM-DD", f"date: {today}", 1)
    return text.replace("[@key]", f"[@{scheme['bib']}]", 1)


def fail(msg: str) -> NoReturn:
    sys.exit(f"new_page: {msg}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").split("\n\n")[0],
        epilog="Details: see the top of site/tools/new_page.py.",
    )
    ap.add_argument("name", help="the scheme's name, as in schemes.yml")
    args = ap.parse_args()

    entries, _ = wiki.parse_schemes(wiki.SCHEMES_YML.read_text(encoding="utf-8"))
    slug = wiki.normalize(args.name)
    match = [e for e in entries if wiki.normalize(e["name"]) == slug]
    if not match:
        fail(f"'{args.name}' is not in schemes.yml; add it first with: make add-scheme")
    scheme = match[0]
    path = wiki.ROOT / "schemes" / scheme["list"] / f"{slug}.md"
    if path.exists():
        fail(f"{path.relative_to(wiki.ROOT)} already exists")

    text = page_text(scheme, datetime.date.today().isoformat())
    problems = wiki.parse_frontmatter(text)[2]
    if problems:
        problem = problems[0][1]
        sys.exit(
            wiki.message(
                "new_page",
                wiki.Problem(
                    f"the title '{scheme['name']}' can't go into the frontmatter "
                    f"as it is: {problem.error}",
                    "write the page's frontmatter by hand: " + problem.fix,
                ),
            )
        )
    path.write_text(text, encoding="utf-8")
    rel = path.relative_to(wiki.ROOT).as_posix()
    print(
        f"Created {rel}. Write the subtitle and the Overview: the page is published "
        "as soon as it is merged."
    )
    print(
        "Each section's TODO says what to write; keep it where a section is not yet "
        f"written (see {wiki.DOCS['page structure']}). Then: make lint, make preview"
    )


if __name__ == "__main__":
    main()
