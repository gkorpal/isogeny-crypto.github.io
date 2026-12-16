#!/usr/bin/env python3
"""Test the check for hidden characters and code layout (site/tools/check_text.py).

  make test-text     (runs: python3 site/tests/test_text.py; part of make test)

Each case is a line of text, or a whole file, given to the check. A broken
case must be caught with its message, written as where, Error and Fix
(wiki.message); a control must pass, which shows the
check doesn't reject text the wiki really uses (accents, arrows, "ΔE", maths
symbols, tabs in the Makefile). Then the check runs on a copy of a small git
repository holding a hidden character, which must fail, and on the wiki itself,
which must pass.

Python standard library only. Written from scratch for the wiki.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from check_text import (  # noqa: E402
    MAX_REPORTED,
    check,
    check_characters,
    check_layout,
    tracked,
)
from wiki import GIT, read_messages  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

# (label, text of one page, part of the expected message, or None: must pass)
CHARACTERS: list[tuple[str, str, str | None]] = [
    ("zero-width space", "SIDH\u200b is broken.", "U+200B ZERO WIDTH SPACE"),
    ("zero-width joiner", "a\u200db", "U+200D ZERO WIDTH JOINER"),
    ("right-to-left override", "x = \u202eevil\u202c", "U+202E RIGHT-TO-LEFT OVERRIDE"),
    ("right-to-left isolate", "\u2067text\u2069", "U+2067 RIGHT-TO-LEFT ISOLATE"),
    ("soft hyphen", "iso\u00adgeny", "U+00AD SOFT HYPHEN"),
    ("byte-order mark", "\ufeff# Title", "U+FEFF ZERO WIDTH NO-BREAK SPACE"),
    ("tag character", "text\U000e0041\U000e0042", "U+E0041 TAG LATIN CAPITAL LETTER A"),
    ("variation selector", "text\ufe0f", "U+FE0F VARIATION SELECTOR-16"),
    ("private use", "x\ue000", "U+E000"),
    ("control character", "bell\x07", "U+0007"),
    ("escape sequence", "\x1b[31mred", "U+001B"),
    ("Cyrillic look-alike", "S\u0406DH", "U+0406 CYRILLIC CAPITAL LETTER BYELORUSSIAN"),
    ("control: a Greek letter alone", "SQIsign uses \u03bf", None),
    (
        "Greek look-alike in a word",
        "SQIsign v\u03bfl",
        "U+03BF GREEK SMALL LETTER OMICRON",
    ),
    ("fullwidth look-alike", "C\uff33IDH", "FULLWIDTH LATIN CAPITAL LETTER S"),
    ("control: accents", "Séta, POKÉ, AprèsSQI, Łukasz", None),
    ("control: Delta E", "at least ΔE 32 apart", None),
    ("control: symbols", "→ ↗ – … § ∗ ˜ ∖ › ⟨x⟩ ⌊x⌋", None),
    ("control: tab", "a\tb", None),
]

# (label, file name, whole text, part of the expected message, or None)
LAYOUT: list[tuple[str, str, str, str | None]] = [
    ("no opening comment", "x.py", "x = 1\n", 'open with a """ comment'),
    ("no opening comment, Lua", "x.lua", "local x = 1\n", "open with a -- comment"),
    (
        "plan reference",
        "x.py",
        '"""A file."""\n# st' "ep 10a\n",
        "refers to a step of the launch plan",
    ),
    ("trailing spaces", "x.py", "x = 1  \n", "the line ends with spaces"),
    ("no final newline", "x.py", "x = 1", "doesn't end with a newline"),
    ("CR line endings", "x.py", "x = 1\r\n", "CR (Windows) line endings"),
    ("tab", "x.lua", "\tlocal x = 1\n", "the line holds a tab"),
    ("control: Makefile tab", "Makefile", "# Build.\nbuild:\n\tpython3 x\n", None),
    (
        "control: clean file",
        "x.py",
        '#!/usr/bin/env python3\n"""A file."""\nx = 1\n',
        None,
    ),
]


def report(label: str, problems: list[str], expected: str | None) -> bool:
    malformed = [p for p in problems if len(read_messages(p)) != 1]
    if malformed:
        ok = False
        detail = f"expected each problem as where, Error and Fix, got {malformed[0]!r}"
    elif expected is None:
        ok = not problems
        detail = f"expected no problem, got {problems}"
    else:
        ok = any(expected in p for p in problems)
        detail = f"expected a message containing {expected!r}, got {problems}"
    print(f"{'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"        {detail}")
    return ok


def in_repository(data: bytes) -> list[str]:
    """Problems found in a new git repository holding one page with these bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "page.md").write_bytes(data)
        for cmd in (["init", "-q"], ["add", "page.md"]):
            subprocess.run([GIT, "-C", tmp, *cmd], check=True, capture_output=True)
        return check(root, ["page.md"], code=False)


def name_not_utf8() -> list[str] | None:
    """Problems found in a repository holding a file whose name isn't UTF-8;
    None where the file system refuses such a name (macOS, Windows)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            (root / b"POK\xc9.md".decode("utf-8", "surrogateescape")).touch()
        except (OSError, UnicodeEncodeError):
            return None
        # The bytes POK\xc9.md, as Python holds a name that isn't UTF-8.
        (root / b"POK\xc9.md".decode("utf-8", "surrogateescape")).write_text(
            "x\n", encoding="utf-8"
        )
        subprocess.run([GIT, "-C", tmp, "init", "-q"], check=True, capture_output=True)
        subprocess.run([GIT, "-C", tmp, "add", "."], check=True, capture_output=True)
        return check(root, tracked(root), code=False)


def main() -> None:
    failed = 0
    for label, text, expected in CHARACTERS:
        failed += not report(label, check_characters("page.md", text), expected)
    for label, name, text, expected in LAYOUT:
        failed += not report(label, check_layout(name, text), expected)
    failed += not report("not UTF-8", in_repository(b"POK\xc9\n"), "not valid UTF-8")
    failed += not report(
        "a repository with a hidden character",
        in_repository("a\u200bb\n".encode()),
        "U+200B",
    )
    failed += not report(
        "control: a clean repository", in_repository("S\u00e9ta\n".encode()), None
    )
    many = in_repository(("a\u200bb\n" * 100).encode())
    failed += not report(
        f"many hidden characters: the first {MAX_REPORTED} shown",
        many if len(many) == MAX_REPORTED + 1 else [],
        "page.md:\nError: the file has 90 more problems like these.",
    )
    found = name_not_utf8()
    if found is None:
        print("skip  a file name not UTF-8: this file system refuses one")
    else:
        failed += not report("a file name not UTF-8", found, "is not valid UTF-8")
    for mode in ([], ["--code"]):
        run = subprocess.run(
            [sys.executable, str(ROOT / "site" / "tools" / "check_text.py"), *mode],
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            check=False,
        )
        failed += not report(
            f"the wiki passes ({' '.join(mode) or 'characters'})",
            [] if run.returncode == 0 else run.stdout.splitlines(),
            None,
        )
    print(f"test_text: {'all passed' if not failed else f'{failed} failed'}.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
