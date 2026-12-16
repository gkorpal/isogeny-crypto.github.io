#!/usr/bin/env python3
"""Build the wiki with Pandoc.

  make build          (runs: python3 site/build.py docs)
  make clean          (runs: python3 site/build.py --clean docs)

Renders index and every scheme page with site/template.html and the
Lua filters in site/filters/, and the 404 page from site/404.md; then writes
search.json (one entry per section), sitemap.xml and robots.txt, and copies
site/css/ and site/js/ and the fonts in site/fonts/. Maths is MathML, set in
the shipped TeX Gyre Pagella Math font: readers need no JavaScript. Any
warning from Pandoc stops the build.

The Makefile passes the tool paths (PANDOC, LATEX, DVISVGM, GIT), the
minimum versions (MIN_PANDOC, MIN_PYTHON, MIN_TEXLIVE) and PAGE_TIME_LIMIT in
the environment; the build checks them first and says what is missing.

Every Pandoc run is stopped after PAGE_TIME_LIMIT seconds, with LaTeX and
dvisvgm, so a diagram that never finishes can't hang the build. Pandoc reads
no YAML from pages: the build reads each page's frontmatter itself.
"""

import argparse
import html
import html.parser
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn

SITE = Path(__file__).resolve().parent  # <root>/site
ROOT = SITE.parent
sys.path.insert(0, str(SITE / "tools"))
from wiki import (  # noqa: E402
    GIT,
    REPO_URL,
    SITE_URL,
    Problem,
    frontmatter,
    message,
    normalize,
    parse_frontmatter,
    parse_schemes,
    read_messages,
    show,
)

SITE_TITLE = "Isogeny-based Cryptography Wiki"
# (folder under schemes/, label); the label's list on the home page has the
# folder's name as its id.
SECTIONS = [
    ("key-establishment", "Key Establishment"),
    ("digital-signature", "Digital Signature"),
]
# Folders of site/ copied to the output (without README.md).
ASSETS = ["css", "js", "fonts"]
FILTERS = ["maths", "schemes", "tikz", "discs", "links", "refs", "layout"]
# The 404 page: served by GitHub Pages at any missing address.
NOT_FOUND = SITE / "404.md"
# Optional: each author's GitHub username, by commit email. Written by
# site/tools/github_profiles.py (`make profiles`, run in CI); without it, the
# credits show git names.
PROFILES = ROOT / ".github-profiles.json"

PANDOC = os.environ.get("PANDOC", "pandoc")
# Pages are Pandoc Markdown without raw HTML: HTML a page contains shows as text,
# so a page cannot add scripts, styles or frames. No YAML either: Pandoc would
# read a YAML block anywhere in a page, aliases and all.
READER = "markdown-raw_html-raw_attribute-yaml_metadata_block"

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


def as_version(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in text.split("."))


def reported_version(cmd: str, pattern: str) -> str | None:
    """The version `cmd --version` reports, matched by pattern, or None."""
    try:
        out = subprocess.run(
            [cmd, "--version"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        ).stdout
    except OSError:
        return None
    m = re.search(pattern, out)
    return m.group(1) if m else None


def fail(where: str, error: str, fix: str) -> NoReturn:
    """Stop the build with one message."""
    sys.exit(message(where, Problem(error, fix)))


def check_tools() -> None:
    """Exit with a plain explanation if a tool is missing or too old."""
    found_need = {
        k: os.environ.get(k)
        for k in ("MIN_PANDOC", "MIN_PYTHON", "MIN_TEXLIVE", "PAGE_TIME_LIMIT")
    }
    need = {k: v for k, v in found_need.items() if v}
    if len(need) != len(found_need):
        fail(
            "build",
            "build.py was run on its own, so it doesn't know which tool versions the "
            "wiki needs.",
            "run the build with `make build`: the Makefile holds them.",
        )
    problems: list[Problem] = []
    notes: list[str] = []
    try:
        time_limit()
    except ValueError:
        problems.append(
            Problem(
                f"PAGE_TIME_LIMIT is '{need['PAGE_TIME_LIMIT']}', not a number of "
                "seconds above 0.",
                "set it to a number, such as 60: make PAGE_TIME_LIMIT=60 build.",
            )
        )

    python = ".".join(map(str, sys.version_info[:3]))
    if sys.version_info[:2] < as_version(need["MIN_PYTHON"]):
        problems.append(
            Problem(
                f"Python {python} is too old: the wiki needs Python "
                f"{need['MIN_PYTHON']} or later.",
                f"install a newer Python ({DOWNLOADS['Python']}).",
            )
        )

    for var, default, name, source in TOOLS:
        cmd = os.environ.get(var, default)
        if not shutil.which(cmd):
            get = f"install {source}" if source == name else f"it comes with {source}"
            problems.append(
                Problem(
                    f"{name} was not found (looked for '{cmd}').",
                    f"{get} ({DOWNLOADS[source]}). If it is installed somewhere "
                    f"else, tell make where: make {var}=/path/to/{default} build.",
                )
            )
            continue
        if var == "PANDOC":
            found = reported_version(cmd, r"pandoc(?:\.exe)? (\d+(?:\.\d+)*)")
            if found and as_version(found) < as_version(need["MIN_PANDOC"]):
                problems.append(
                    Problem(
                        f"Pandoc {found} is too old: the wiki needs Pandoc "
                        f"{need['MIN_PANDOC']} or later.",
                        f"install a newer Pandoc ({DOWNLOADS['Pandoc']}).",
                    )
                )
            elif not found:
                notes.append(
                    f"could not tell which version of Pandoc '{cmd}' is; "
                    f"the wiki needs {need['MIN_PANDOC']} or later."
                )
        if var == "LATEX":
            # Only TeX Live: the diagram filter's safety settings use its -cnf-line
            # option.
            found = reported_version(cmd, r"TeX Live (\d{4})")
            if found and int(found) < int(need["MIN_TEXLIVE"]):
                problems.append(
                    Problem(
                        f"TeX Live {found} is too old: the wiki needs TeX Live "
                        f"{need['MIN_TEXLIVE']} or later.",
                        f"install a newer TeX Live ({DOWNLOADS['TeX Live']}).",
                    )
                )
            elif not found:
                first = (reported_version(cmd, r"([^\n]+)") or "nothing").strip()
                problems.append(
                    Problem(
                        f"'{cmd}' is not TeX Live's LaTeX (it reports: {first}); "
                        "MiKTeX and other TeX distributions are not supported.",
                        f"install TeX Live {need['MIN_TEXLIVE']} or later "
                        f"({DOWNLOADS['TeX Live']}), and tell make where its latex "
                        "is if needed: make LATEX=/path/to/latex build.",
                    )
                )

    for note in notes:
        print(f"build: note: {note}", file=sys.stderr)
    if problems:
        sys.exit(show([message("build", p) for p in problems]))


def time_limit() -> float:
    """PAGE_TIME_LIMIT in seconds; ValueError unless it is above 0."""
    limit = float(os.environ.get("PAGE_TIME_LIMIT", ""))
    if not limit > 0:
        raise ValueError(limit)
    return limit


def run_limited(
    args: list[str],
    limit: float,
    input: str | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str] | None:
    """Run a program, reading its output as UTF-8; None if it took longer than
    `limit` seconds, when it is stopped with everything it started (its process
    group on POSIX, its process tree on Windows, untested)."""
    posix = os.name == "posix"
    with subprocess.Popen(
        args,
        stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        cwd=cwd,
        env=env,
        start_new_session=posix,
    ) as proc:
        try:
            out, err = proc.communicate(input, timeout=limit)
        except subprocess.TimeoutExpired:
            stop(proc, posix)
            try:
                proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass  # a survivor holds the output open
            return None
        except BaseException:
            # Ctrl+C doesn't reach the program's own process group.
            stop(proc, posix)
            raise
    return subprocess.CompletedProcess(args, proc.returncode, out, err)


def stop(proc: "subprocess.Popen[str]", posix: bool) -> None:
    """Stop a program started by run_limited, and what it started."""
    try:
        if posix:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            windows = os.environ.get("SystemRoot", r"C:\Windows")
            subprocess.run(
                [
                    os.path.join(windows, "System32", "taskkill.exe"),
                    "/F",
                    "/T",
                    "/PID",
                    str(proc.pid),
                ],
                capture_output=True,
                check=False,
            )
            proc.kill()
    except (ProcessLookupError, OSError):
        pass


def too_slow(where: str, limit: float, diagrams: bool) -> str:
    """The message for a page whose Pandoc run was stopped."""
    fix = (
        "check the page's diagrams: the usual cause is one that never finishes, "
        "such as a loop in its TeX. Try each one on its own, in Overleaf."
        if diagrams
        else "Pandoc itself took that long on the page's text: look for what you "
        "changed last, such as a very long formula or table."
    )
    return message(
        where,
        Problem(
            f"building this page was stopped after {limit:g} seconds, the time "
            "limit (PAGE_TIME_LIMIT in the Makefile).",
            fix,
        ),
    )


# --- output folder -----------------------------------------------------------

# Written into the output folder before anything else, so that even a build
# that fails halfway leaves a folder the next build (or make clean) may empty.
MARKER = ".wiki-build"


def check_output(out: Path) -> None:
    """Refuse an output folder whose contents emptying it would lose."""
    if out == ROOT or out in ROOT.parents:
        fail(
            str(out),
            "the folder holds the wiki's sources, which the build would delete.",
            "choose another output folder.",
        )
    ours = (out / MARKER).exists()
    if out.is_dir() and any(out.iterdir()) and not ours:
        fail(
            str(out),
            "the folder is not empty and is not an earlier build, so emptying it "
            "could lose files.",
            "choose an empty or new folder.",
        )


def empty(folder: Path) -> None:
    """Empty folder in place (it may be a mount point)."""
    for old in folder.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
        else:
            old.unlink()


# --- pages -------------------------------------------------------------------


def meta(page: Path) -> dict[str, str]:
    return frontmatter(page.read_text(encoding="utf-8"))[0]


def title(page: Path) -> str:
    """The page's title as written, maths included: '$k$-SIDH'."""
    return meta(page).get("title", page.stem)


def git(*args: str) -> str:
    """git's output. The credits and dates come from the history, so a failure
    stops the build."""
    result = subprocess.run(
        [GIT, "-C", str(ROOT), *args],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode:
        fail(
            "build",
            f"git {args[0]} failed: {result.stderr.strip()}",
            "build in a clone of the repository (git clone), which has its history: "
            "the page credits and dates come from it.",
        )
    return result.stdout.strip()


def pages() -> list[Path]:
    found = [ROOT / "index.md"]
    for section, _ in SECTIONS:
        found += sorted((ROOT / "schemes" / section).glob("*.md"))
    return found


def out_path(page: Path) -> Path:
    return page.relative_to(ROOT).with_suffix(".html")


def plain_title(page: Path) -> str:
    """The page's title as text: '$k$-SIDH' -> 'k-SIDH'."""
    return title(page).replace("$", "")


def titles_html(all_pages: list[Path]) -> dict[Path, str]:
    """Each page's title as HTML, its maths as MathML, as Pandoc sets it in the page.

    One Pandoc call for all of them: a list with one title per item.
    """
    source = "".join(f"- {title(p)}\n" for p in all_pages)
    limit = time_limit()
    result = run_limited(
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
        limit,
        input=source,
    )
    if result is None:
        fail(
            "build",
            "converting the page titles for the sidebar was stopped after "
            f"{limit:g} seconds (PAGE_TIME_LIMIT in the Makefile).",
            "look at the maths in the titles you changed: a formula Pandoc takes "
            "this long on can be written more simply.",
        )
    items = re.findall(r"<li>(.*?)</li>", result.stdout, re.S)
    if result.returncode or result.stderr.strip() or len(items) != len(all_pages):
        fail(
            "build",
            "Pandoc could not convert the page titles for the sidebar:\n"
            + result.stderr,
            "look at the titles you changed: each one's maths must be TeX that "
            "Pandoc reads, such as $k$-SIDH.",
        )
    return dict(zip(all_pages, map(tex_as_written, items)))


def sort_key(page: Path) -> str:
    """Sidebar order: by title, ignoring maths markup, accents, case and punctuation."""
    return normalize(plain_title(page))


def section_of(page: Path) -> tuple[str, str]:
    """The (folder, label) of the list a scheme page is in."""
    return next((s, label) for s, label in SECTIONS if page.parent.name == s)


def sidebar(
    all_pages: list[Path], titles: dict[Path, str], current: Path, root: str
) -> str:
    def item(page: Path, text: str) -> str:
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


def breadcrumb(page: Path, titles: dict[Path, str], root: str) -> str:
    """Section › page, the section linking to its list on the home page."""
    section, label = section_of(page)
    return (
        f'<nav class="breadcrumb" aria-label="Breadcrumb"><ol>'
        f'<li><a href="{root}index.html#{section}">{label}</a></li>'
        f'<li><span aria-current="page">{titles[page]}</span></li></ol></nav>'
    )


def profiles(path: Path = PROFILES) -> dict[str, str]:
    """{commit email: GitHub username}, if site/tools/github_profiles.py has
    written them."""
    if not path.exists():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(found, dict) or not all(
            isinstance(v, str) for v in found.values()
        ):
            raise ValueError("not a list of emails and usernames")
    except (OSError, ValueError) as e:
        fail(
            path.name,
            f"{path.name} can't be read ({e}).",
            "delete it, or write it again with `make profiles`.",
        )
    return {str(email).lower(): login for email, login in found.items()}


def credits(source: str, logins: dict[str, str]) -> str:
    """The page's authors from git history, following renames: each as @username,
    linked to their GitHub profile, where `logins` knows it, otherwise their git
    name."""
    found: dict[str, str] = {}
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


def source_problems(pages: list[tuple[str, str]], schemes: str) -> list[str]:
    """Frontmatter ([(name, text)]) and schemes.yml lines that aren't plain, as
    messages."""
    problems = [
        message(f"{name}:{n}", p)
        for name, text in pages
        for n, p in parse_frontmatter(text)[2]
    ]
    return problems + [
        message(f"schemes.yml:{n}", p) for n, p in parse_schemes(schemes)[1]
    ]


def check_sources(all_pages: list[Path]) -> None:
    """Exit with lint's messages if source_problems finds any."""
    problems = source_problems(
        [
            (p.relative_to(ROOT).as_posix(), p.read_text(encoding="utf-8"))
            for p in all_pages
        ],
        (ROOT / "schemes.yml").read_text(encoding="utf-8"),
    )
    if problems:
        sys.exit(
            "The build stopped before reading the pages: fix these first.\n\n"
            + show(problems)
        )


def page_input(page: Path, folder: Path) -> tuple[str, Path]:
    """The body for Pandoc, its frontmatter blanked so line numbers stay the
    page's, and a metadata file in `folder` with the frontmatter's fields."""
    text = page.read_text(encoding="utf-8")
    meta, start, _ = parse_frontmatter(text)
    metadata = folder / "frontmatter.json"
    metadata.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return "\n" * text[:start].count("\n") + text[start:], metadata


def build_page(
    page: Path,
    all_pages: list[Path],
    titles: dict[Path, str],
    out: Path,
    env: Mapping[str, str],
    logins: dict[str, str],
    folder: Path,
) -> list[str]:
    """Render one page; return Pandoc's warnings. `folder` holds temporary
    files."""
    body, metadata = page_input(page, folder)
    source: str | None
    if page == NOT_FOUND:
        # Served at any missing address, so its links start from the site root.
        rel, root, source = Path("404.html"), "/", None
    else:
        rel = out_path(page)
        root = "../" * (len(rel.parts) - 1)
        source = page.relative_to(ROOT).as_posix()
    # The body comes on standard input; the filters read PAGE_SOURCE.
    args = [
        PANDOC,
        "--metadata-file",
        str(metadata),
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
        # After citeproc: each reference's title links to its url.
        "--lua-filter",
        str(SITE / "filters" / "biblinks.lua"),
        # English terms in references ("pp.", not the CSL's default German "S.").
        "-M",
        "lang=en",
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
    elif source:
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
    where = source or page.relative_to(ROOT).as_posix()
    limit = time_limit()
    result = run_limited(
        args,
        limit,
        input=body,
        cwd=page.parent,
        env={
            **env,
            "PAGE_ROOT": root,
            "PAGE_SOURCE": page.relative_to(ROOT).as_posix(),
        },
    )
    if result is None:
        diagrams = "{.tikz" in page.read_text(encoding="utf-8")
        sys.exit(too_slow(where, limit, diagrams))
    if result.returncode:
        if read_messages(result.stderr):  # a filter's own message (tikz.lua)
            sys.exit(result.stderr.rstrip())
        fail(
            where,
            f"Pandoc could not build the page:\n{result.stderr.strip()}",
            "the lines above are Pandoc's own words, and usually name the line it "
            "stopped at: correct that line. If they don't help, ask in the pull "
            "request.",
        )
    built = (out / rel).read_text(encoding="utf-8")
    fixed = tex_as_written(built)
    if fixed != built:
        (out / rel).write_text(fixed, encoding="utf-8")
    return [line for line in result.stderr.splitlines() if line.strip()]


ANNOTATION = re.compile(
    r'(<annotation encoding="application/x-tex">)(.*?)(</annotation>)', re.S
)

# What filters/maths.lua writes in place of the TeX as written, and what it
# undoes to; keep in step with it.
REWRITES = [
    # [ as {[}, and so on
    (re.compile(r"\{([()\[\]|])\}"), r"\1"),
    # * as {∗}
    (re.compile(r"\{∗\}"), "*"),
    # \setminus as {\smallsetminus}
    (re.compile(r"\{\\smallsetminus\}"), r"\\setminus"),
    # \tilde as \overset{˜}
    (re.compile(r"\\overset\{˜\}"), r"\\tilde"),
]


def undo_rewrites(text: str) -> str:
    """The TeX as the page has it, before filters/maths.lua rewrote it."""
    for pattern, original in REWRITES:
        text = pattern.sub(original, text)
    return text


def tex_as_written(built: str) -> str:
    """Built HTML whose formulas keep their TeX (for copying and screen readers)
    as written."""
    return ANNOTATION.sub(
        lambda m: m.group(1) + undo_rewrites(m.group(2)) + m.group(3), built
    )


MATH_WARNING = re.compile(
    r"\[WARNING\] Could not convert TeX math (.*?), rendering as TeX:\n", re.S
)


def as_written(lines: list[str]) -> list[str]:
    """Pandoc's warnings, each formula it could not convert quoted as the page
    has it.

    Pandoc quotes the formula after filters/maths.lua braced its brackets, and
    points at the error in a window of it, which cannot be mapped back. So each
    such formula is converted again as written, and Pandoc's own warning about
    it replaces the first one.
    """
    # Each warning: its first line and the indented lines after it.
    blocks: list[list[str]] = []
    for line in lines:
        if line.startswith("[") or not blocks:
            blocks.append([line])
        else:
            blocks[-1].append(line)
    result: list[str] = []
    for block in blocks:
        m = MATH_WARNING.match("\n".join(block) + "\n")
        if m:
            formula = undo_rewrites(m.group(1))
            again = run_limited(
                [PANDOC, "--from", READER, "--to", "html5", "--mathml"],
                time_limit(),
                input=f"$${formula}$$",
            )
            if again is None:  # out of time: keep Pandoc's first warning
                result += block
                continue
            block = [line for line in again.stderr.splitlines() if line.strip()] or [
                f"[WARNING] The formula {formula} converts as written, but not after "
                "site/filters/maths.lua rewrote its brackets: a bug in that filter."
            ]
        result += block
    return result


def stop_on_warnings(warnings: dict[str, list[str]]) -> None:
    """Exit with every page's Pandoc warnings, if there are any."""
    if not warnings:
        return
    sys.exit(
        show(
            [
                message(
                    page,
                    Problem(
                        "Pandoc warned about the page:\n" + "\n".join(as_written(w)),
                        "correct what the warning names. A formula Pandoc can't "
                        "convert would show as TeX on the page: correct its TeX, "
                        "and try it on its own in a TeX editor such as Overleaf.",
                    ),
                )
                for page, w in warnings.items()
            ]
        )
    )


@dataclass
class Section:
    """One part of a page for the search index: before the first heading, or a
    "##" section."""

    id: str = ""
    heading: str = ""
    text: list[str] = field(default_factory=list)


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

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = False
        # (tag, depth) of the element being left out
        self.skipping: tuple[str, int] | None = None
        self.in_heading = False
        self.sections = [Section()]

    def handle_starttag(
        self, tag: str, attr_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = dict(attr_list)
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
            self.sections.append(Section(id=attrs.get("id") or ""))
            self.in_heading = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self.in_main = False
        elif self.skipping and tag == self.skipping[0]:
            depth = self.skipping[1] - 1
            self.skipping = (tag, depth) if depth else None
        elif tag == "h2":
            self.in_heading = False

    def handle_data(self, data: str) -> None:
        if not self.in_main or self.skipping:
            return
        section = self.sections[-1]
        if self.in_heading:
            section.heading += data
        else:
            section.text.append(data)


def search_entries(page: Path, built: str) -> list[dict[str, str]]:
    """One entry per section of the page: before its first heading, then each
    "##"."""
    parser = Sections()
    parser.feed(built)
    url = out_path(page).as_posix()
    entries = []
    for s in parser.sections:
        text = " ".join("".join(s.text).split())
        if not s.id and not text:
            continue
        entries.append(
            {
                "page": plain_title(page),
                "subtitle": meta(page).get("subtitle", ""),
                "section": " ".join(s.heading.split()),
                "url": url + (f"#{s.id}" if s.id else ""),
                "text": text,
            }
        )
    return entries


def sitemap(all_pages: list[Path]) -> str:
    urls = []
    for page in all_pages:
        source = page.relative_to(ROOT).as_posix()
        lastmod = git("log", "-1", "--format=%cs", "--", source)
        loc = html.escape(SITE_URL + out_path(page).as_posix())
        urls.append(
            f"  <url>\n    <loc>{loc}</loc>\n"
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


def main() -> None:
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
                inside = folder.is_relative_to(ROOT)
                print(f"removed {folder.relative_to(ROOT) if inside else folder}")
        return

    check_tools()
    start = time.time()
    out.mkdir(parents=True, exist_ok=True)
    empty(out)
    (out / MARKER).write_text(
        "Built by site/build.py: the next build or `make clean` may empty this "
        "folder.\n",
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "WIKI_ROOT": str(ROOT),
        "TIKZ_CACHE": str(ROOT / ".tikz-cache"),
    }
    all_pages = pages()
    check_sources(all_pages + [NOT_FOUND])
    titles = titles_html(all_pages)
    logins = profiles()
    warnings: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for page in all_pages + [NOT_FOUND]:
            w = build_page(page, all_pages, titles, out, env, logins, Path(tmp))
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
    for asset in ASSETS:
        shutil.copytree(
            SITE / asset, out / asset, ignore=shutil.ignore_patterns("README.md")
        )
    print(f"built {len(all_pages)} pages in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
