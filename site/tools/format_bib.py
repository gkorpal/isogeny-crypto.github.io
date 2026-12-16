"""Rewrite references.bib in the canonical layout.

  make format     # rewrite in place (lint.py imports the same functions to check it)

Canonical layout: lowercase entry types and field names, two-space indent,
`name = {value}`, fields in FIELD_ORDER, no trailing comma, page ranges with
`--`, whitespace inside values collapsed, one blank line between entries.
Titles are wrapped in one extra pair of braces, `title = {{...}}`, and any
other braces outside $maths$ are removed. Pandoc otherwise rewrites BibTeX
titles in sentence case; this way each title shows exactly as published.
Entry order and `%` comment lines are preserved.
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from wiki import BIB, strip_braces

FIELD_ORDER = [
    "author",
    "title",
    "booktitle",
    "journal",
    "volume",
    "number",
    "pages",
    "year",
    "publisher",
    "doi",
    "url",
]


@dataclass
class Text:
    """What lies between entries: blank lines and % comments."""

    text: str


@dataclass
class BibEntry:
    """One entry: @type{key, name = {value}, ...}, its fields in the file's order,
    and the line it starts on (0 for an entry not read from a file)."""

    type: str
    key: str
    fields: list[tuple[str, str]]
    line: int = field(default=0, compare=False)


Item = Text | BibEntry

FIELD = re.compile(r"\s*(\w+)\s*=\s*")
BARE = re.compile(r"[^,}\s]+")
COMMA = re.compile(r"\s*,?")
CLOSE = re.compile(r"\s*\}")


def unclosed(key: str) -> SystemExit:
    return SystemExit(
        f"format_bib: entry '{key}' isn't closed: check its braces and quotes"
    )


def braced_value(text: str, i: int, key: str) -> tuple[str, int]:
    """The value starting at text[i], '{' or '"', and the position after it.
    {...} ends at the matching brace; "..." at the first quote outside braces."""
    quoted = text[i] == '"'
    depth, j = (0 if quoted else 1), i + 1
    while j < len(text):
        c = text[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if (depth == 0 and not quoted and c == "}") or (
            quoted and c == '"' and depth == 0
        ):
            return text[i + 1 : j], j + 1
        j += 1
    raise unclosed(key)


def parse(text: str) -> Iterator[Item]:
    """The file as Text chunks and BibEntry entries, in order."""
    pos = 0
    line, counted = 1, 0  # line of text[counted], counted as we go
    # A key never spans a brace; this also keeps the search linear.
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s{}]+)\s*,", text):
        if m.start() < pos:
            continue
        line += text.count("\n", counted, m.start())
        counted = m.start()
        yield Text(text[pos : m.start()])
        key = m.group(2)
        i, fields = m.end(), []
        while f := FIELD.match(text, i):
            name, i = f.group(1), f.end()
            if i >= len(text):
                raise unclosed(key)
            if text[i] in '{"':
                value, i = braced_value(text, i, key)
            else:
                v = BARE.match(text, i)
                if not v:
                    raise unclosed(key)
                value, i = v.group(0), v.end()
            fields.append((name.lower(), value))
            comma = COMMA.match(text, i)  # always matches, perhaps empty
            i = comma.end() if comma else i
        end = CLOSE.match(text, i)
        if not end:
            raise unclosed(key)
        pos = end.end()
        yield BibEntry(m.group(1).lower(), key, fields, line)
    yield Text(text[pos:])


def protect_title(title: str) -> str:
    """'{CSIDH}: An Efficient ...' -> '{CSIDH: An Efficient ...}': one pair of
    braces around the whole title, none inside it except in $maths$."""
    return "{" + strip_braces(title).strip() + "}"


def format_entry(entry: BibEntry) -> str:
    """One entry as text, in the canonical layout."""
    rank = {n: i for i, n in enumerate(FIELD_ORDER)}
    lines = []
    for name, value in sorted(
        entry.fields, key=lambda f: (rank.get(f[0], len(rank)), f[0])
    ):
        value = re.sub(r"\s+", " ", value).strip()
        if name == "pages":
            value = re.sub(r"^(\d+)\s*-+\s*(\d+)$", r"\1--\2", value)
        if name == "title":
            value = protect_title(value)
        lines.append(f"  {name} = {{{value}}}")
    return f"@{entry.type}{{{entry.key},\n" + ",\n".join(lines) + "\n}"


def format_items(items: Iterable[Item]) -> str:
    """Text of a whole file from parse()'s items (entries may be edited in between)."""
    blocks = []
    for item in items:
        if isinstance(item, Text):
            lines = item.text.strip().splitlines()
            chunk = "\n".join(line.rstrip() for line in lines)
            if chunk:
                blocks.append(chunk)
        else:
            blocks.append(format_entry(item))
    return "\n\n".join(blocks) + "\n"


def format_bib(text: str) -> str:
    return format_items(parse(text))


def main() -> None:
    original = BIB.read_text(encoding="utf-8")
    formatted = format_bib(original)
    BIB.write_text(formatted, encoding="utf-8")
    state = "unchanged." if formatted == original else "reformatted."
    print(f"format_bib: references.bib {state}")


if __name__ == "__main__":
    main()
