"""Shared helpers for the wiki's Python scripts (standard library only).

Messages    Problem, message(), show(), read_messages(): every problem the
            tools report, as where, Error (what causes it) and Fix (how to
            make it go away)
Places      ROOT, SITE_URL, REPO, REPO_URL, GIT: where the wiki and its tools are
Names       normalize(), lua_slug(): scheme name -> bib key / page filename
Pages       frontmatter(): a page's title, subtitle, date
Links       link_policy(), link_allowed(): site/external-links.txt
schemes.yml parse_schemes(), scheme_line(), technique_keys(), disc_problem()
Text        clean(), fold(), apply_case(): comparing and fixing titles
Network     crossref_work(), crossref_search(), find_doi(), eprint_record(),
            crossref_fields(): Crossref and IACR ePrint metadata, cached in
            .cache/http.json for a week (set wiki.USE_CACHE = False to skip)
"""

import atexit
import difflib
import html
import http.client
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

# A Crossref record, as its API returns it (JSON).
Work = dict[str, Any]
# A schemes.yml line: its fields, plus "list" and "line" (its line number).
Entry = dict[str, str]

ROOT = Path(__file__).resolve().parents[2]  # this file is <root>/site/tools/wiki.py
BIB = ROOT / "references.bib"
SCHEMES_YML = ROOT / "schemes.yml"
TEMPLATES = ROOT / "site" / "templates"  # page templates, one per list
LISTS = [
    "key-establishment",
    "digital-signature",
]  # schemes.yml lists = schemes/ folders

# The published site and its repository. A move to another address or host
# changes these, and the link rule for leaving the wiki in site/css/style.css
# (MAINTAINING.md, "Moving off GitHub").
SITE_URL = "https://isogeny-crypto.github.io/"
REPO = "isogeny-crypto/isogeny-crypto.github.io"
REPO_URL = "https://github.com/" + REPO

GIT = os.environ.get("GIT", "git")  # set by the Makefile (make GIT=...)

# The sections of the contribution guides that the tools' messages point to.
# Sections are referred to by name, never by number, so that reordering the
# guides breaks nothing. The guides must have exactly these headings.
DOCS = {
    "page structure": 'STYLE.md, "Page structure"',
    "math": 'STYLE.md, "Math and diagrams"',
    "citations": 'STYLE.md, "Links and citations"',
    "progress": 'STYLE.md, "Progress"',
    "adding a scheme": 'CONTRIBUTING.md, "Adding a scheme"',
    "bibliography": 'CONTRIBUTING.md, "Bibliography"',
    "lists": 'CONTRIBUTING.md, "Home-page lists"',
    "authorship": 'CONTRIBUTING.md, "Authorship and AI"',
}


def see(doc: str) -> str:
    """A pointer to the guide's section, to end a Fix with."""
    return f"{DOCS[doc]} says more."


# --- messages ----------------------------------------------------------------


class Problem(NamedTuple):
    """What causes a failure, and how to make it go away: each a sentence or two
    a newcomer can act on (MAINTAINING.md, "Writing code")."""

    error: str
    fix: str


def message(where: str, problem: Problem, warn: bool = False) -> str:
    """The problem as everyone reads it: where (file, or file:line), then
    "Error:" or "Warning:", then "Fix:", each on its own line; more lines may
    follow either (such as an entry to copy, kept exactly), and a blank line
    ends the message:

        index.md:47:
        Error: the page has a comment, <!-- trial -->, which would show as text.
        Fix: delete that line.

    The run's Summary page and GitHub's annotations read messages in this form
    (site/tools/github_summary.py)."""
    kind = "Warning" if warn else "Error"

    def block(label: str, text: str) -> str:
        first, *rest = text.strip("\n").split("\n")
        # No blank line inside: a blank line ends the message.
        return "\n".join([f"{label}: {first}"] + [r for r in rest if r.strip()])

    return f"{where}:\n{block(kind, problem.error)}\n{block('Fix', problem.fix)}"


def show(messages: list[str]) -> str:
    """Messages to print, a blank line between them."""
    return "\n\n".join(messages)


class Message(NamedTuple):
    """A message read back from a tool's output."""

    where: str
    kind: str  # "Error" or "Warning"
    error: str
    fix: str


# A line ending in ":", then "Error:" or "Warning:", then "Fix:", up to a blank
# line. Each attempt starts at a line and fails at its first line unless the
# next one is "Error:" or "Warning:", so reading a long log stays linear.
MESSAGE = re.compile(
    r"^(\S[^\n]*):\n(Error|Warning): ([^\n]*(?:\n(?!Fix: )[^\n]+)*)"
    r"\nFix: ([^\n]*(?:\n[^\n]+)*)",
    re.M,
)


def read_messages(text: str) -> list[Message]:
    """The messages in a tool's output, as message() writes them."""
    return [Message(*m.groups()) for m in MESSAGE.finditer(text)]


# --- size limits -------------------------------------------------------------
# About 8 times the largest of each on 2026-12-16 (a page 13 KB, references.bib
# 26 KB, schemes.yml 5.6 KB, the font 601 KB). A diagram's limit is in tikz.lua.

KB = 1024
MAX_PAGE = 100 * KB  # index.md and each page in schemes/
MAX_BIB = 500 * KB  # references.bib
MAX_SCHEMES = 100 * KB  # schemes.yml
MAX_FILE = 1024 * KB  # any file Git would commit


def size_problem(path: Path, limit: int) -> Problem | None:
    """Why path is too large, or None."""
    size = path.stat().st_size
    if size <= limit:
        return None
    return Problem(
        f"the file is {size // KB} KB, over its size limit of {limit // KB} KB, "
        "so nothing else in it was checked.",
        f"make it smaller than {limit // KB} KB. A page this long can be split "
        "into two pages; if the file must be this large, ask a maintainer.",
    )


# --- names -------------------------------------------------------------------


def normalize(name: str) -> str:
    """Scheme name -> bib key and page filename: 'POKÉ' -> 'poke',
    '$\\Pi$-SIDE' -> 'piside'."""
    name = name.replace("\\Pi", "pi")
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", name.lower())


# site/filters/schemes.lua can't do Unicode normalization, so it folds accented
# letters with this table (keep the two in sync); lint.py checks that it agrees
# with normalize().
FOLD = {
    "a": "àáâãäåÀÁÂÃÄÅ",
    "c": "çÇ",
    "e": "èéêëÈÉÊË",
    "i": "ìíîïÌÍÎÏ",
    "n": "ñÑ",
    "o": "òóôõöÒÓÔÕÖ",
    "u": "ùúûüÙÚÛÜ",
    "y": "ýÿÝ",
}
FOLD_MAP = {c: base for base, chars in FOLD.items() for c in chars}


def lua_slug(name: str) -> str:
    """normalize() as site/filters/schemes.lua computes it."""
    name = "".join(FOLD_MAP.get(c, c) for c in name.replace("\\Pi", "pi"))
    return re.sub(r"[^a-z0-9]", "", name.lower())


# --- pages -------------------------------------------------------------------


# build.py passes these to Pandoc itself, which reads no YAML from pages.
FRONTMATTER_FIELDS = ("title", "subtitle", "date")


def frontmatter_value(raw: str) -> tuple[str | None, Problem | None]:
    """(value, None), or (None, why not): plain, or in one pair of quotes."""
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        inner = raw[1:-1]
        if '"' in inner or "\\" in inner:
            return None, Problem(
                'the value is in double quotes and has a " or \\ inside them.',
                "put the value in single quotes instead, or remove the " '" or \\.',
            )
        return inner, None
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        inner = raw[1:-1]
        if "'" in inner:
            return None, Problem(
                "the value is in single quotes and has a ' inside them.",
                "put the value in double quotes instead.",
            )
        return inner, None
    if raw and (raw[0] in "-?:,[]{}#&*!|>'\"%@`" or ": " in raw or " #" in raw):
        return None, Problem(
            "the value starts with a sign, or holds ': ' or ' #', that the "
            "frontmatter reads as something other than text.",
            "put the value in double quotes.",
        )
    return raw, None


def parse_frontmatter(
    text: str,
) -> tuple[dict[str, str], int, list[tuple[int, Problem]]]:
    """(fields, where the body starts, problems as (line, Problem)): "---", one
    "name: value" line per field of FRONTMATTER_FIELDS, "---"."""
    names = ", ".join(FRONTMATTER_FIELDS)
    if not text.startswith("---\n"):
        return (
            {},
            0,
            [
                (
                    1,
                    Problem(
                        "the page doesn't start with its frontmatter: a line ---, its "
                        f"{names} lines, and another line ---.",
                        "make the page start with those lines, as the other pages do. "
                        + see("page structure"),
                    ),
                )
            ],
        )
    end = text.find("\n---\n", 3)
    if end < 0:
        return (
            {},
            0,
            [
                (
                    1,
                    Problem(
                        "the frontmatter is never closed.",
                        "add a line --- after its last field.",
                    ),
                )
            ],
        )
    meta: dict[str, str] = {}
    problems: list[tuple[int, Problem]] = []
    for n, line in enumerate(text[4:end].split("\n"), 2):
        if not line.strip():
            continue
        field = re.fullmatch(r"([a-z]+): ?(.*)", line)
        if not field or field[1] not in FRONTMATTER_FIELDS:
            problems.append(
                (
                    n,
                    Problem(
                        f"the frontmatter can hold only {names}, each as "
                        f"'name: value'; this line is '{line.strip()[:40]}'.",
                        f"delete the line, or write it as one of {names}.",
                    ),
                )
            )
            continue
        if field[1] in meta:
            problems.append(
                (
                    n,
                    Problem(
                        f"{field[1]} is set twice.", "delete one of the two lines."
                    ),
                )
            )
        value, why = frontmatter_value(field[2].strip())
        if why:
            problems.append((n, Problem(f"{field[1]}: {why.error}", why.fix)))
        meta[field[1]] = value or ""
    return meta, end + 5, problems


def frontmatter(text: str) -> tuple[dict[str, str], int]:
    """(fields, where the body starts), as parse_frontmatter."""
    meta, start, _ = parse_frontmatter(text)
    return meta, start


# --- links that leave the wiki ----------------------------------------------

EXTERNAL_LINKS = ROOT / "site" / "external-links.txt"
HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


@dataclass
class LinkPolicy:
    """Allowed sites; exceptions as {(url, page): line}; problems as (line, Problem)."""

    sites: list[str] = field(default_factory=list)
    exceptions: dict[tuple[str, str], int] = field(default_factory=dict)
    problems: list[tuple[int, Problem]] = field(default_factory=list)


def link_policy(text: str) -> LinkPolicy:
    policy = LinkPolicy()
    for n, line in enumerate(text.splitlines(), 1):
        words = line.split()
        if not words or words[0].startswith("#"):
            continue
        if words[0] == "site" and len(words) == 2 and HOST.fullmatch(words[1]):
            policy.sites.append(words[1])
        elif words[0] == "link" and len(words) >= 4:
            url, page = words[1], words[2]
            if not re.match(r"https?://", url):
                policy.problems.append(
                    (
                        n,
                        Problem(
                            f"'{url}' is not an http or https link.",
                            "write the link in full, starting with https://.",
                        ),
                    )
                )
            elif (url, page) in policy.exceptions:
                policy.problems.append(
                    (
                        n,
                        Problem(
                            f"{url} on {page} is listed twice.",
                            "delete one of the two lines.",
                        ),
                    )
                )
            policy.exceptions[(url, page)] = n
        else:
            policy.problems.append(
                (
                    n,
                    Problem(
                        "the line is neither 'site HOST' nor 'link URL PAGE REASON'.",
                        "write it in one of those forms, as the file's first lines "
                        "explain, or delete it.",
                    ),
                )
            )
    for (url, page), n in policy.exceptions.items():
        if own_link(url) or on_site(policy, url):
            policy.problems.append(
                (
                    n,
                    Problem(
                        f"{url} needs no exception: the wiki may link to it anyway.",
                        "delete the line.",
                    ),
                )
            )
    return policy


def own_link(url: str) -> bool:
    return url.startswith(SITE_URL) or url == REPO_URL or url.startswith(REPO_URL + "/")


def on_site(policy: LinkPolicy, url: str) -> bool:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return any(host == s or host.endswith("." + s) for s in policy.sites)


def link_allowed(policy: LinkPolicy, url: str, page: str) -> bool:
    """Whether page ('index.md', 'references.bib', ...) may link to url."""
    if not re.match(r"https?://", url, re.I):
        return True
    return own_link(url) or on_site(policy, url) or (url, page) in policy.exceptions


# How to fix a link to a site the wiki doesn't link to.
LINK_ADVICE = (
    "link the paper's ePrint, HAL, arXiv or DOI page instead. If this link is "
    "needed, say so in the pull request: a maintainer can allow it in "
    "site/external-links.txt."
)


# --- schemes.yml -------------------------------------------------------------
# A strict subset of YAML, so the standard library reads it exactly as Pandoc
# (site/filters/schemes.lua) does: "<list>:" headings, then one
# "  - {field: value, ...}" line per scheme, with plain (unquoted) values.

SCHEME_FIELDS = ["name", "bib", "disc", "broken"]
REQUIRED_FIELDS = ["name", "bib", "disc"]


def value_problem(value: str) -> Problem | None:
    """Why value can't be a plain YAML flow value, or None."""
    if not value:
        return Problem("a field has no value.", "write its value after the ': '.")
    if re.search(r"[{}\[\],]|: | #", value) or value[0] in "-?:!&*|>'\"%@`":
        return Problem(
            f"the value '{value}' is quoted, or holds {{ }} [ ] , ': ' or ' #', "
            "which this file can't hold.",
            "write it without quotes and without those characters.",
        )
    return None


DISCS_LUA = ROOT / "site" / "filters" / "discs.lua"


def technique_keys() -> list[str]:
    """The disc's technique keys, in order, from TECHNIQUES in site/filters/discs.lua,
    the one list of techniques: ['torsion', 'quaternion', 'group-action']."""
    text = DISCS_LUA.read_text(encoding="utf-8")
    keys = re.findall(r'\{\s*key\s*=\s*"([a-z-]+)",', text)
    if not keys:
        raise SystemExit(
            f"wiki.py: no techniques found in {DISCS_LUA.relative_to(ROOT)}"
        )
    return keys


def disc_problem(disc: str) -> Problem | None:
    """Why disc is invalid ('torsion=50 quaternion=50': technique percentages
    summing to 100, each technique once), or None."""
    keys = technique_keys()
    found = [re.fullmatch(r"([a-z-]+)=(\d+)", p) for p in disc.split(" ")]
    pct = [m for m in found if m]
    if (
        len(pct) != len(found)
        or any(m[1] not in keys for m in pct)
        or len({m[1] for m in pct}) != len(pct)
        or sum(int(m[2]) for m in pct) != 100
    ):
        return Problem(
            f"the disc '{disc}' is not technique percentages that sum to 100.",
            "write it like 'torsion=50 quaternion=50', with each of "
            f"{', '.join(keys)} at most once. " + see("lists"),
        )
    return None


def parse_schemes(text: str) -> tuple[list[Entry], list[tuple[int, Problem]]]:
    """Return (entries, problems). Each entry: {"list", "line", and its fields};
    each problem: (line number, Problem)."""
    entries: list[Entry] = []
    problems: list[tuple[int, Problem]] = []
    current: str | None = None
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        heading = re.fullmatch(r"([a-z-]+):\s*", line)
        if heading:
            current = heading.group(1)
            if current not in LISTS:
                expected = ", ".join(LISTS)
                problems.append(
                    (
                        lineno,
                        Problem(
                            f"there is no list '{current}'.",
                            f"use one of: {expected}.",
                        ),
                    )
                )
                current = None
            continue
        entry = re.fullmatch(r"  - \{(.*)\}\s*", line)
        if not entry or current is None:
            problems.append(
                (
                    lineno,
                    Problem(
                        "the line is not a scheme, written as "
                        "'  - {name: ..., bib: ..., disc: ...}' under a list's name.",
                        "write it in that form, like the lines around it. "
                        + see("lists"),
                    ),
                )
            )
            continue
        fields: Entry = {"list": current, "line": str(lineno)}
        for part in entry.group(1).split(", "):
            kv = re.fullmatch(r"(\w+): (\S.*)", part.strip())
            if not kv:
                problems.append(
                    (
                        lineno,
                        Problem(
                            f"'{part.strip()}' is not a field.",
                            "write each field as 'field: value', with ', ' between "
                            "fields.",
                        ),
                    )
                )
                continue
            name, value = kv.group(1), kv.group(2).strip()
            if name not in SCHEME_FIELDS:
                expected = ", ".join(SCHEME_FIELDS)
                problems.append(
                    (
                        lineno,
                        Problem(
                            f"there is no field '{name}'.", f"use only {expected}."
                        ),
                    )
                )
            elif name in fields:
                problems.append(
                    (
                        lineno,
                        Problem(
                            f"the field '{name}' is given twice.",
                            "delete one of them.",
                        ),
                    )
                )
            problem = value_problem(value)
            if problem:
                problems.append((lineno, problem))
            fields[name] = value
        for name in REQUIRED_FIELDS:
            if name not in fields:
                problems.append(
                    (
                        lineno,
                        Problem(
                            f"the field '{name}' is missing.",
                            f"add '{name}: ...' to the line. " + see("lists"),
                        ),
                    )
                )
        if "name" in fields and "bib" in fields:
            entries.append(fields)
    return entries, problems


def scheme_line(fields: dict[str, str | None]) -> str:
    """One schemes.yml line, fields in the canonical order."""
    return (
        "  - {"
        + ", ".join(f"{k}: {fields[k]}" for k in SCHEME_FIELDS if fields.get(k))
        + "}"
    )


# --- text --------------------------------------------------------------------

# An HTML tag in Crossref's titles. [^<>], not [^>], keeps it linear.
TAG = re.compile(r"<[^<>]+>")


def clean(s: str | None) -> str:
    """Readable form: no BibTeX braces, maths dollars or HTML tags."""
    s = html.unescape(re.sub(TAG, "", s or ""))
    s = re.sub(r"[{}$^]|\\[a-zA-Z]+\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def fold(s: str | None) -> str:
    """Comparison key: no case, accents, spaces or punctuation."""
    s = unicodedata.normalize("NFKD", clean(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


def strip_braces(s: str) -> str:
    """Remove BibTeX braces outside $maths$."""
    parts = re.split(r"(\$[^$]*\$)", s)
    return "".join(
        p if i % 2 else p.replace("{", "").replace("}", "") for i, p in enumerate(parts)
    )


def _base(c: str) -> str:
    return unicodedata.normalize("NFKD", c)[0].lower()


def apply_case(ours: str, theirs: str) -> str | None:
    """ours with the letter case of theirs, keeping our punctuation and maths.
    None if the two don't have the same letters (the wording differs)."""
    src = [c for c in html.unescape(re.sub(TAG, "", theirs)) if c.isalpha()]
    out: list[str] = []
    k = 0
    for i, part in enumerate(re.split(r"(\$[^$]*\$)", strip_braces(ours))):
        if i % 2:  # maths: keep as is; give up if it has letters to align
            if re.search(r"[A-Za-z]", re.sub(r"\\[a-zA-Z]+", "", part)):
                return None
            out.append(part)
            continue
        for c in part:
            if c.isalpha():
                if k >= len(src):
                    return None
                if _base(c) != _base(src[k]):
                    return None
                c = c.upper() if src[k].isupper() else c.lower()
                k += 1
            out.append(c)
    return "".join(out) if k == len(src) else None


# --- network -----------------------------------------------------------------

MAILTO = os.environ.get("BIBCHECK_MAILTO", "").strip()
USER_AGENT = (
    f"isogeny-crypto-wiki scripts ({REPO_URL}"
    + (f"; mailto:{MAILTO}" if MAILTO else "")
    + ")"
)
CACHE_FILE = ROOT / ".cache" / "http.json"
CACHE_DAYS = 7
USE_CACHE = True
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s?#\"<>{}]+")
EPRINT_RE = re.compile(r"eprint\.iacr\.org/(?:archive/)?(\d{4})/(\d+)")


def eprint_id(s: str) -> tuple[str, str] | None:
    """(year, number) from an ePrint URL or a bare ID like 2026/1014, or None."""
    m = EPRINT_RE.search(s) or re.fullmatch(r"\s*((?:19|20)\d\d)/(\d{3,5})\s*", s)
    return (m[1], m[2]) if m else None


# Crossref record types for each BibTeX type (Springer proceedings papers are
# "book-chapter").
TYPES = {
    "inproceedings": {"proceedings-article", "book-chapter"},
    "article": {"journal-article"},
}

_cache: dict[str, list[Any]] | None = None
_cache_dirty, _last_request = False, 0.0


def _load_cache() -> dict[str, list[Any]]:
    global _cache
    if _cache is None:
        try:
            loaded = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            _cache = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            _cache = {}
        atexit.register(_save_cache)
    return _cache


def _save_cache() -> None:
    if _cache_dirty:
        CACHE_FILE.parent.mkdir(exist_ok=True)
        CACHE_FILE.write_text(json.dumps(_cache), encoding="utf-8")


def fetch(url: str) -> str | None:
    """GET url as text (None if 404), cached, and at most about 4 requests a second."""
    global _cache_dirty, _last_request
    cache = _load_cache()
    hit = cache.get(url)
    if USE_CACHE and hit and time.time() - hit[0] < CACHE_DAYS * 86400:
        cached: str | None = hit[1]
        return cached
    body: str | None = None
    for attempt in range(4):
        wait = 0.25 - (time.time() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            # Only the https addresses of Crossref and IACR ePrint (callers).
            with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310
                body = r.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                body = None
                break
            if e.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            ConnectionError,
            TimeoutError,
        ) as e:
            # Dropped connections and timeouts: retry, then report a network error.
            if attempt == 3:
                raise urllib.error.URLError(str(e)) from e
        time.sleep(2**attempt)
    cache[url] = [time.time(), body]
    _cache_dirty = True
    return body


def _crossref(path: str, **params: str) -> Work | None:
    if MAILTO:
        params["mailto"] = MAILTO
    query = ("?" + urllib.parse.urlencode(sorted(params.items()))) if params else ""
    body = fetch("https://api.crossref.org/" + path + query)
    if not body:
        return None
    try:
        message: Work = json.loads(body)["message"]
    except (ValueError, KeyError, TypeError) as e:
        raise urllib.error.URLError(f"Crossref's answer could not be read: {e!r}")
    return message


def crossref_work(doi: str) -> Work | None:
    return _crossref("works/" + urllib.parse.quote(doi, safe="/"))


def crossref_search(query: str, rows: int = 15) -> list[Work]:
    found = _crossref(
        "works",
        **{
            "query.bibliographic": query,
            "rows": str(rows),
            "select": "DOI,title,subtitle,author,container-title,page,published,"
            "issued,published-print,type,volume,issue,publisher",
        },
    )
    items: list[Work] = (found or {}).get("items", [])
    return items


def eprint_record(year: str, number: str) -> dict[str, Any] | None:
    """{"title", "authors", "url"} of an IACR ePrint, or None."""
    body = fetch(
        "https://eprint.iacr.org/oai?verb=GetRecord&metadataPrefix=oai_dc"
        f"&identifier=oai:eprint.iacr.org:{year}/{number}"
    )
    if not body:
        return None
    ns = {"dc": "http://purl.org/dc/elements/1.1/"}
    try:
        record = ET.fromstring(body)
    except ET.ParseError as e:
        raise urllib.error.URLError(f"IACR ePrint's answer could not be read: {e}")
    title = record.find(".//dc:title", ns)
    if title is None:
        return None
    return {
        "title": re.sub(r"\s+", " ", title.text or "").strip(),
        "authors": [
            re.sub(r"\s+", " ", c.text or "").strip()
            for c in record.findall(".//dc:creator", ns)
        ],
        "url": f"https://eprint.iacr.org/{year}/{number}",
    }


def full_title(work: Work) -> str:
    """The title with its subtitle, which Crossref keeps separately:
    'SQIsign2D-West' + 'The Fast, the Small, ...'."""
    title: str = (work.get("title") or [""])[0]
    subtitle: str = (work.get("subtitle") or [""])[0]
    return (
        f"{title}: {subtitle}"
        if subtitle and fold(subtitle) not in fold(title)
        else title
    )


def crossref_authors(work: Work) -> list[tuple[str, str]]:
    """[(full name, family name)] in order."""
    return [
        (
            " ".join(filter(None, [a.get("given"), a.get("family")]))
            or a.get("name", ""),
            a.get("family", ""),
        )
        for a in work.get("author", [])
    ]


def crossref_year(work: Work, etype: str) -> int | None:
    """The conference year from the proceedings title if it has one, else the
    year of the issue."""
    if etype == "inproceedings":
        for title in work.get("container-title", []):
            years = re.findall(r"\b(?:19|20)\d\d\b", title)
            if years:
                return int(years[-1])
    for key in ("published-print", "issued", "published-online", "published"):
        try:
            return int(work[key]["date-parts"][0][0])
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    return None


def find_doi(
    title: str, authors: list[str], etype: str | None = None, year: int | None = None
) -> tuple[Work | None, str]:
    """Search Crossref for a paper. Returns (work, status): status is 'match'
    (same title and first author), 'check' (similar title) or 'none'."""
    query = clean(title) + " " + " ".join(a.split()[-1] for a in authors)
    first = fold(authors[0]) if authors else ""
    best: Work | None = None
    best_ratio = 0.0
    for it in crossref_search(query):
        # Same kind of publication (not a later journal version), same year give
        # or take one, and the first author among its authors.
        if it.get("type") not in TYPES.get(
            etype or "", TYPES["inproceedings"] | TYPES["article"]
        ):
            continue
        cyear = crossref_year(it, etype or "inproceedings")
        if year and cyear and abs(cyear - year) > 1:
            continue
        if first and not any(
            f and first.endswith(fold(f)) for _, f in crossref_authors(it)
        ):
            continue
        ratio = difflib.SequenceMatcher(None, fold(title), fold(full_title(it))).ratio()
        if ratio > best_ratio:
            best, best_ratio = it, ratio
    if best_ratio >= 0.95:
        return best, "match"
    if best_ratio >= 0.8:
        return best, "check"
    return None, "none"


# Crossref container titles -> the short venue names used in references.bib.
VENUES = [
    (r"\bASIACRYPT\b", "ASIACRYPT"),
    (r"\bEUROCRYPT\b", "EUROCRYPT"),
    (r"\bCRYPTO\b", "CRYPTO"),
    (r"\bPKC\b|Public-Key Cryptography", "PKC"),
    (r"Post-Quantum Cryptography|PQCrypto", "PQCrypto"),
    (r"\bSAC\b|Selected Areas in Cryptography", "SAC"),
    (r"Financial Cryptography", "FC"),
    (r"\bICISC\b|Information Security and Cryptology", "ICISC"),
    (r"\bProvSec\b|Provable (and Practical )?Security", "ProvSec"),
    (r"\bACISP\b|Information Security and Privacy", "ACISP"),
    (r"\bCANS\b|Cryptology and Network Security", "CANS"),
    (r"\bTCC\b|Theory of Cryptography", "TCC"),
    (r"\bCHES\b|Cryptographic Hardware", "CHES"),
    (r"\bANTS\b|Algorithmic Number Theory", "ANTS"),
    (r"\bACNS\b|Applied Cryptography and Network", "ACNS"),
    (r"\bAFRICACRYPT\b", "AFRICACRYPT"),
    (r"\bINDOCRYPT\b", "INDOCRYPT"),
    (r"\bLATINCRYPT\b", "LATINCRYPT"),
    (r"\bCT-RSA\b", "CT-RSA"),
    (r"\bESORICS\b", "ESORICS"),
    (r"\bWAIFI\b|Arithmetic of Finite Fields", "WAIFI"),
]


def short_venue(containers: list[str]) -> str | None:
    text = " / ".join(containers)
    for pattern, short in VENUES:
        if re.search(pattern, text):
            return short
    return None


def short_publisher(publisher: str | None) -> str:
    if re.search(r"springer", publisher or "", re.I):
        return "Springer"
    if re.search(r"gruyter", publisher or "", re.I):
        return "De Gruyter"
    return publisher or ""


def crossref_fields(work: Work) -> tuple[str, dict[str, str]]:
    """(BibTeX type, {field: value}) for a Crossref record, in references.bib's
    conventions. Unknown venues keep Crossref's name; the caller should shorten it."""
    etype = "article" if work.get("type") == "journal-article" else "inproceedings"
    containers = [
        c
        for c in work.get("container-title", [])
        if c != "Lecture Notes in Computer Science"
    ]
    fields = {
        "author": " and ".join(full for full, _ in crossref_authors(work)),
        "title": re.sub(
            r"\s+", " ", html.unescape(re.sub(TAG, "", full_title(work)))
        ).strip(),
    }
    if etype == "article":
        fields["journal"] = (work.get("container-title") or [""])[0]
        for name, key in (("volume", "volume"), ("number", "issue")):
            if work.get(key):
                fields[name] = str(work[key])
    else:
        fields["booktitle"] = short_venue(containers) or (
            containers[-1] if containers else ""
        )
    page = re.sub(
        r"^(\d+)\s*[-–]+\s*(\d+)$", r"\1--\2", (work.get("page") or "").strip()
    )
    if page:
        fields["pages"] = page
    fields["year"] = str(crossref_year(work, etype) or "")
    if work.get("publisher"):
        fields["publisher"] = short_publisher(work["publisher"])
    fields["doi"] = work["DOI"]
    return etype, fields
