#!/usr/bin/env python3
"""Build the wiki with Pandoc.

  make build          (runs: python3 site/build.py docs)
  make clean          (runs: python3 site/build.py --clean docs)

Renders index and every scheme page with site/template.html and the
Lua filters in site/filters/, and the 404 page from site/404.md; then writes
search.json (one entry per section), sitemap.xml and robots.txt, and copies
site/css/ and site/js/ and the fonts in site/fonts/. Maths is MathML, set in the shipped TeX Gyre
Pagella Math font: readers need no JavaScript. Any warning from Pandoc stops
the build.

The Makefile passes the tool paths (PANDOC, LATEX, DVISVGM, GIT) and the
minimum versions (MIN_PANDOC, MIN_PYTHON, MIN_TEXLIVE) in the environment;
the build checks them first and says what is missing.
"""
import argparse
import html
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SITE = Path(__file__).resolve().parent  # <root>/site
ROOT = SITE.parent
sys.path.insert(0, str(SITE / "tools"))
from wiki import GIT, REPO_URL, SITE_URL, frontmatter, normalize  # noqa: E402

SITE_TITLE = "Isogeny-based Cryptography Wiki"
# (folder under schemes/, label); the label's list on the home page has the folder's name as its id.
SECTIONS = [
    ("key-establishment", "Key Establishment"),
    ("digital-signature", "Digital Signature"),
]
ASSETS = [
    "css",
    "js",
    "fonts",
]  # folders of site/ copied to the output (without README.md)
FILTERS = ["maths", "schemes", "tikz", "discs", "links", "refs", "layout"]
NOT_FOUND = (
    SITE / "404.md"
)  # the 404 page: served by GitHub Pages at any missing address
# Optional: each author's GitHub username, by commit email. Written by
# site/tools/github_profiles.py (`make profiles`, run in CI); without it, the
# credits show git names.
PROFILES = ROOT / ".github-profiles.json"

PANDOC = os.environ.get("PANDOC", "pandoc")
# Pages are Pandoc Markdown without raw HTML: HTML a page contains shows as text,
# so a page cannot add scripts, styles or frames.
READER = "markdown-raw_html-raw_attribute"

# --- tools -------------------------------------------------------------------

DOWNLOADS = {
    "Pandoc": "https://pandoc.org/installing.html",
    "Python": "https://www.python.org/downloads/",
    "TeX Live": "https://tug.org/texlive/",
    "Git": "https://git-scm.com/downloads",
}
# (make variable, default command, what it is, where it comes from)
TOOLS = [
    ("PANDOC", "pandoc", "Pandoc", "Pandoc"),
    ("LATEX", "latex", "LaTeX", "TeX Live"),
    ("DVISVGM", "dvisvgm", "dvisvgm", "TeX Live"),
    ("GIT", "git", "Git", "Git"),
]


def as_version(text):
    return tuple(int(x) for x in text.split("."))


def reported_version(cmd, pattern):
    """The version `cmd --version` reports, matched by pattern, or None."""
    try:
        out = subprocess.run(
            [cmd, "--version"], capture_output=True, encoding="utf-8", errors="replace"
        ).stdout
    except OSError:
        return None
    m = re.search(pattern, out)
    return m.group(1) if m else None


def check_tools():
    """Exit with a plain explanation if a tool is missing or too old."""
    need = {k: os.environ.get(k) for k in ("MIN_PANDOC", "MIN_PYTHON", "MIN_TEXLIVE")}
    if not all(need.values()):
        sys.exit(
            "build.py: run the build with `make build`: the Makefile says which tool versions it needs."
        )
    problems, notes = [], []

    python = ".".join(map(str, sys.version_info[:3]))
    if sys.version_info[:2] < as_version(need["MIN_PYTHON"]):
        problems.append(
            f"Python {python} is too old: the wiki needs Python {need['MIN_PYTHON']} or later "
            f"({DOWNLOADS['Python']})."
        )

    for var, default, name, source in TOOLS:
        cmd = os.environ.get(var, default)
        if not shutil.which(cmd):
            where = f"Install {source}" if source == name else f"It comes with {source}"
            problems.append(
                f"{name} was not found (looked for '{cmd}'). {where} "
                f"({DOWNLOADS[source]}). If it is installed somewhere else, "
                f"tell make where: make {var}=/path/to/{default} build"
            )
            continue
        if var == "PANDOC":
            found = reported_version(cmd, r"pandoc(?:\.exe)? (\d+(?:\.\d+)*)")
            if found and as_version(found) < as_version(need["MIN_PANDOC"]):
                problems.append(
                    f"Pandoc {found} is too old: the wiki needs Pandoc {need['MIN_PANDOC']} "
                    f"or later ({DOWNLOADS['Pandoc']})."
                )
            elif not found:
                notes.append(
                    f"could not tell which version of Pandoc '{cmd}' is; "
                    f"the wiki needs {need['MIN_PANDOC']} or later."
                )
        if var == "LATEX":
            # Only TeX Live: the diagram filter's safety settings use its -cnf-line option.
            found = reported_version(cmd, r"TeX Live (\d{4})")
            if found and int(found) < int(need["MIN_TEXLIVE"]):
                problems.append(
                    f"TeX Live {found} is too old: the wiki needs TeX Live {need['MIN_TEXLIVE']} "
                    f"or later ({DOWNLOADS['TeX Live']})."
                )
            elif not found:
                first = (reported_version(cmd, r"([^\n]+)") or "nothing").strip()
                problems.append(
                    f"'{cmd}' is not TeX Live's LaTeX (it reports: {first}). The wiki needs "
                    f"TeX Live {need['MIN_TEXLIVE']} or later ({DOWNLOADS['TeX Live']}); "
                    f"MiKTeX and other TeX distributions are not supported."
                )

    for note in notes:
        print(f"build: note: {note}", file=sys.stderr)
    if problems:
        sys.exit(
            "The build needs tools that are missing or too old:\n"
            + "\n".join(f"  - {p}" for p in problems)
        )


# --- output folder -----------------------------------------------------------

# Written into the output folder before anything else, so that even a build
# that fails halfway leaves a folder the next build (or make clean) may empty.
MARKER = ".wiki-build"


def check_output(out):
    """Refuse an output folder whose contents emptying it would lose."""
    if out == ROOT or out in ROOT.parents:
        sys.exit(
            f"build.py: {out} holds the wiki's sources; choose another output folder."
        )
    ours = (out / MARKER).exists()
    if out.is_dir() and any(out.iterdir()) and not ours:
        sys.exit(
            f"build.py: {out} is not empty and is not an earlier build; "
            "choose an empty or new folder."
        )


def empty(folder):
    """Empty folder in place (it may be a mount point)."""
    for old in folder.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()


# --- pages -------------------------------------------------------------------


def meta(page):
    return frontmatter(page.read_text(encoding="utf-8"))[0]


def title(page):
    """The page's title as written, maths included: '$k$-SIDH'."""
    return meta(page).get("title", page.stem)


def git(*args):
    """git's output. The credits and dates come from the history, so a failure stops the build."""
    result = subprocess.run(
        [GIT, "-C", str(ROOT), *args], capture_output=True, encoding="utf-8"
    )
    if result.returncode:
        sys.exit(
            f"build: git {args[0]} failed: {result.stderr.strip()}\n"
            "The page credits and dates come from the git history: build in a clone of the repository."
        )
    return result.stdout.strip()


def pages():
    found = [ROOT / "index.md"]
    for section, _ in SECTIONS:
        found += sorted((ROOT / "schemes" / section).glob("*.md"))
    return found


def out_path(page):
    return page.relative_to(ROOT).with_suffix(".html")


def plain_title(page):
    """The page's title as text: '$k$-SIDH' -> 'k-SIDH'."""
    return title(page).replace("$", "")


def titles_html(all_pages):
    """Each page's title as HTML, its maths as MathML, as Pandoc sets it in the page.

    One Pandoc call for all of them: a list with one title per item.
    """
    source = "".join(f"- {title(p)}\n" for p in all_pages)
    result = subprocess.run(
        [
            PANDOC,
            "--from",
            READER,
            "--to",
            "html5",
            "--mathml",
            "--wrap=none",
            "--lua-filter",
            str(SITE / "filters" / "maths.lua"),
        ],
        input=source,
        capture_output=True,
        encoding="utf-8",
    )
    items = re.findall(r"<li>(.*?)</li>", result.stdout, re.S)
    if result.returncode or result.stderr.strip() or len(items) != len(all_pages):
        sys.exit(
            f"build: could not convert the page titles for the sidebar\n{result.stderr}"
        )
    return dict(zip(all_pages, map(tex_as_written, items)))


def sort_key(page):
    """Sidebar order: by title, ignoring maths markup, accents, case and punctuation."""
    return normalize(plain_title(page))


def section_of(page):
    return next(((s, label) for s, label in SECTIONS if page.parent.name == s), None)


def sidebar(all_pages, titles, current, root):
    def item(page, text):
        here = ' aria-current="page"' if page == current else ""
        return f'<li><a href="{root}{out_path(page).as_posix()}"{here}>{text}</a></li>'

    parts = ['<ul class="sidebar-home">', item(ROOT / "index.md", "Home"), "</ul>"]
    for section, label in SECTIONS:
        entries = sorted(
            (p for p in all_pages if p.parent.name == section), key=sort_key
        )
        parts += ["<details open>", f"<summary>{label}</summary>", "<ul>"]
        parts += [item(p, titles[p]) for p in entries]
        parts += ["</ul>", "</details>"]
    return "\n".join(parts)


def breadcrumb(page, titles, root):
    """Section › page, the section linking to its list on the home page."""
    section, label = section_of(page)
    return (
        f'<nav class="breadcrumb" aria-label="Breadcrumb"><ol>'
        f'<li><a href="{root}index.html#{section}">{label}</a></li>'
        f'<li><span aria-current="page">{titles[page]}</span></li></ol></nav>'
    )


def profiles():
    """{commit email: GitHub username}, if site/tools/github_profiles.py has written them."""
    if not PROFILES.exists():
        return {}
    return {
        email.lower(): login
        for email, login in json.loads(PROFILES.read_text(encoding="utf-8")).items()
    }


def credits(source, logins):
    """The page's authors from git history, following renames: each as @username,
    linked to their GitHub profile, where `logins` knows it, otherwise their git name.
    """
    found = {}
    for line in git(
        "log", "--follow", "--format=%aE%x09%aN", "--", source
    ).splitlines():
        email, _, name = line.partition("\t")
        login = logins.get(email.lower())
        if login:
            login = html.escape(login)
            found[login.lower()] = f'<a href="https://github.com/{login}">@{login}</a>'
        else:
            found.setdefault(name.lower(), html.escape(name))
    return ", ".join(found[k] for k in sorted(found))


def build_page(page, all_pages, titles, out, env, logins):
    """Render one page; return Pandoc's warnings."""
    if page == NOT_FOUND:
        # Served at any missing address, so its links start from the site root.
        rel, root, source = Path("404.html"), "/", None
    else:
        rel = out_path(page)
        root = "../" * (len(rel.parts) - 1)
        source = page.relative_to(ROOT).as_posix()
    args = [
        PANDOC,
        str(page),
        "--from",
        READER,
        "--to",
        "html5",
        "--standalone",
        "--template",
        str(SITE / "template.html"),
        "--toc",
        "--toc-depth=3",
        "--bibliography",
        str(ROOT / "references.bib"),
        "--csl",
        str(SITE / "alpha.csl"),
        *[
            a
            for f in FILTERS
            for a in ("--lua-filter", str(SITE / "filters" / f"{f}.lua"))
        ],
        "--citeproc",
        "-M",
        "link-citations=true",  # [Cas18] links to its bibliography entry
        "--lua-filter",
        str(SITE / "filters" / "biblinks.lua"),  # after citeproc: titles link to url
        "-M",
        "lang=en",  # English terms in references ("pp.", not the CSL's default German "S.")
        "--mathml",
        "-V",
        f"root={root}",
        "-V",
        f"site-title={SITE_TITLE}",
        "-V",
        f"site-url={SITE_URL}",
        "-V",
        f"repo={REPO_URL}",
        "-V",
        f"sidebar={sidebar(all_pages, titles, page, root)}",
        "-o",
        str(out / rel),
    ]
    if page == NOT_FOUND:
        args += ["-M", "toc=false"]
    elif page.name == "index.md":
        args += ["-V", "is-home=true", "-V", f"source={source}"]
    else:
        args += [
            "-V",
            f"source={source}",
            "-M",
            "numbered=true",
            "-V",
            f"breadcrumb={breadcrumb(page, titles, root)}",
            "-V",
            f"modified={git('log', '-1', '--format=%cs', '--', source)}",
        ]
        authors = credits(source, logins)
        if authors:
            args += ["-V", f"contributors={authors}"]
    (out / rel).parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        args,
        cwd=page.parent,
        env={**env, "PAGE_ROOT": root},
        capture_output=True,
        encoding="utf-8",
    )
    if result.returncode:
        sys.exit(
            f"{source or page.relative_to(ROOT).as_posix()}: pandoc failed\n{result.stderr}"
        )
    built = (out / rel).read_text(encoding="utf-8")
    fixed = tex_as_written(built)
    if fixed != built:
        (out / rel).write_text(fixed, encoding="utf-8")
    return [line for line in result.stderr.splitlines() if line.strip()]


ANNOTATION = re.compile(
    r'(<annotation encoding="application/x-tex">)(.*?)(</annotation>)', re.S
)

# What filters/maths.lua writes in place of the TeX as written; keep in step with it.
REWRITES = [
    (re.compile(r"\{([()\[\]|])\}"), r"\1"),  # [ as {[}, and so on
    (re.compile(r"\{∗\}"), "*"),  # * as {∗}
    (
        re.compile(r"\{\\smallsetminus\}"),
        r"\\setminus",
    ),  # \setminus as {\smallsetminus}
    (re.compile(r"\\overset\{˜\}"), r"\\tilde"),  # \tilde as \overset{˜}
]


def undo_rewrites(text):
    """The TeX as the page has it, before filters/maths.lua rewrote it."""
    for pattern, original in REWRITES:
        text = pattern.sub(original, text)
    return text


def tex_as_written(built):
    """Built HTML whose formulas keep their TeX (for copying and screen readers) as written."""
    return ANNOTATION.sub(
        lambda m: m.group(1) + undo_rewrites(m.group(2)) + m.group(3), built
    )


MATH_WARNING = re.compile(
    r"\[WARNING\] Could not convert TeX math (.*?), rendering as TeX:\n", re.S
)


def as_written(lines):
    """Pandoc's warnings, where each formula it could not convert is quoted as the page has it.

    Pandoc quotes the formula after filters/maths.lua braced its brackets, and
    points at the error in a window of it, which cannot be mapped back. So each
    such formula is converted again as written, and Pandoc's own warning about
    it replaces the first one.
    """
    blocks = []  # each warning: its first line and the indented lines after it
    for line in lines:
        if line.startswith("[") or not blocks:
            blocks.append([line])
        else:
            blocks[-1].append(line)
    result = []
    for block in blocks:
        m = MATH_WARNING.match("\n".join(block) + "\n")
        if m:
            formula = undo_rewrites(m.group(1))
            again = subprocess.run(
                [PANDOC, "--from", READER, "--to", "html5", "--mathml"],
                input=f"$${formula}$$",
                capture_output=True,
                encoding="utf-8",
            ).stderr
            block = [line for line in again.splitlines() if line.strip()] or [
                f"[WARNING] The formula {formula} converts as written, but not after "
                "site/filters/maths.lua rewrote its brackets: a bug in that filter."
            ]
        result += block
    return result


def stop_on_warnings(warnings):
    """Exit with every page's Pandoc warnings, if there are any."""
    if not warnings:
        return
    lines = [
        f"The build stopped: Pandoc warned about {len(warnings)} page(s). "
        "Fix each problem below."
    ]
    for page, w in warnings.items():
        lines.append(f"  {page}:")
        lines += [f"    {line}" for line in as_written(w)]
    sys.exit("\n".join(lines))


class Sections(html.parser.HTMLParser):
    """The text of a built page's <main>, split at its "##" headings.

    Leaves out what is not the page's own text: the breadcrumb, the title block,
    the contributors and page links, diagrams, the TeX kept in each formula, and
    heading numbers.
    """

    SKIP = {
        ("nav", "breadcrumb"),
        ("header", "title-block"),
        ("footer", "contributors"),
        ("ul", "page-actions"),
        ("svg", None),
        ("annotation", None),
        ("span", "header-section-number"),
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_main = False
        self.skipping = None  # (tag, depth) of the element being left out
        self.in_heading = False
        self.sections = [{"id": "", "heading": "", "text": []}]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "main":
            self.in_main = True
        if not self.in_main:
            return
        if self.skipping:
            if tag == self.skipping[0]:
                self.skipping = (tag, self.skipping[1] + 1)
            return
        classes = (attrs.get("class") or "").split()
        if any(tag == t and (c is None or c in classes) for t, c in self.SKIP):
            self.skipping = (tag, 1)
        elif tag == "h2":
            self.sections.append({"id": attrs.get("id", ""), "heading": "", "text": []})
            self.in_heading = True

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_main = False
        elif self.skipping and tag == self.skipping[0]:
            depth = self.skipping[1] - 1
            self.skipping = (tag, depth) if depth else None
        elif tag == "h2":
            self.in_heading = False

    def handle_data(self, data):
        if not self.in_main or self.skipping:
            return
        section = self.sections[-1]
        if self.in_heading:
            section["heading"] += data
        else:
            section["text"].append(data)


def search_entries(page, built):
    """One entry per section of the page: before its first heading, then each "##"."""
    parser = Sections()
    parser.feed(built)
    url = out_path(page).as_posix()
    entries = []
    for s in parser.sections:
        text = " ".join("".join(s["text"]).split())
        if not s["id"] and not text:
            continue
        entries.append(
            {
                "page": plain_title(page),
                "subtitle": meta(page).get("subtitle", ""),
                "section": " ".join(s["heading"].split()),
                "url": url + (f"#{s['id']}" if s["id"] else ""),
                "text": text,
            }
        )
    return entries


def sitemap(all_pages):
    urls = []
    for page in all_pages:
        source = page.relative_to(ROOT).as_posix()
        lastmod = git("log", "-1", "--format=%cs", "--", source)
        urls.append(
            f"  <url>\n    <loc>{html.escape(SITE_URL + out_path(page).as_posix())}</loc>\n"
            + (f"    <lastmod>{lastmod}</lastmod>\n" if lastmod else "")
            + "  </url>\n"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(urls)
        + "</urlset>\n"
    )


# --- main --------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description="Build the wiki into OUTPUT_DIR.")
    ap.add_argument("output_dir", help="where to write the site (make uses docs)")
    ap.add_argument(
        "--clean",
        action="store_true",
        help="delete OUTPUT_DIR and the diagram cache instead of building",
    )
    args = ap.parse_args()
    out = Path(args.output_dir).resolve()
    check_output(out)

    if args.clean:
        for folder in (out, ROOT / ".tikz-cache"):
            if folder.is_dir():
                shutil.rmtree(folder)
                print(
                    f"removed {folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}"
                )
        return

    check_tools()
    start = time.time()
    out.mkdir(parents=True, exist_ok=True)
    empty(out)
    (out / MARKER).write_text(
        "Built by site/build.py: the next build or `make clean` may empty this folder.\n",
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "WIKI_ROOT": str(ROOT),
        "TIKZ_CACHE": str(ROOT / ".tikz-cache"),
    }
    all_pages = pages()
    titles = titles_html(all_pages)
    logins = profiles()
    warnings = {}
    for page in all_pages + [NOT_FOUND]:
        w = build_page(page, all_pages, titles, out, env, logins)
        if w:
            warnings[page.relative_to(ROOT).as_posix()] = w
    stop_on_warnings(warnings)
    index = [
        e
        for p in all_pages
        for e in search_entries(p, (out / out_path(p)).read_text(encoding="utf-8"))
    ]
    (out / "search.json").write_text(
        json.dumps(index, ensure_ascii=False), encoding="utf-8"
    )
    (out / "sitemap.xml").write_text(sitemap(all_pages), encoding="utf-8")
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8"
    )
    for folder in ASSETS:
        shutil.copytree(
            SITE / folder, out / folder, ignore=shutil.ignore_patterns("README.md")
        )
    print(f"built {len(all_pages)} pages in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
