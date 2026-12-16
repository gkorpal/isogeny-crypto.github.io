"""Check the repository's text files for characters that hide what the text says.

  python3 site/tools/check_text.py           (make lint: everyone)
  python3 site/tools/check_text.py --code    (make lint-code: maintainers and CI)
  python3 site/tools/check_text.py --code ROOT   another copy of the wiki (the tests)

Every text file git tracks, pages included, must be valid UTF-8 and free of:

  invisible characters   Unicode's format characters (zero-width spaces and
                         joiners, bidirectional controls, the soft hyphen,
                         the byte-order mark, tag characters), private-use
                         characters, variation selectors, and control
                         characters other than tab and newline
  look-alike letters     a Cyrillic letter, or a Greek letter that looks like
                         a Latin one, inside a word written in Latin letters
                         (the Cyrillic "а" in "SIDH"); "ΔE" is fine

These can make text read differently from what it is, so a reviewer, or the AI
assistant a reviewer uses, sees something other than what is merged: hidden
instructions, a different link, code that runs differently ("Trojan Source").
Nobody can see them, so a page can't mean to contain them (SECURITY.md).

File names must be valid UTF-8 too. Each file shows its first MAX_REPORTED
problems, then how many more it has. Each problem is a message saying where,
the Error and its Fix (wiki.message).

With --code, code and configuration files must also have no trailing spaces,
no tabs (except in the Makefile), LF line endings and a final newline, as
.editorconfig says; each code file opens with a comment saying what it does,
and none refers to the launch plan's steps, which are deleted at launch.

Python standard library only. Written from scratch for the wiki.
"""

import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from wiki import GIT, MAX_FILE, Problem, message, show

ROOT = Path(__file__).resolve().parents[2]  # this file is <root>/site/tools/
BINARY = {".otf", ".pdf", ".png"}  # as .gitattributes marks them
# Code and configuration (--code). Not alpha.csl, which keeps its authors' layout.
CODE = {".py", ".lua", ".js", ".css", ".html", ".yml", ".yaml", ".cff"}
CODE_NAMES = {
    "Makefile",
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".git-blame-ignore-revs",
}
GREEK_LOOKALIKES = set("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧαιονρτυχ")
MAX_REPORTED = 10
WORD = re.compile(r"\w+")


def hidden(ch: str) -> bool:
    """A character nobody sees, or one that changes how text around it reads."""
    if ch in "\t\n":
        return False
    code = ord(ch)
    if 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF:  # variation selectors
        return True
    return unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs")


def describe(ch: str) -> str:
    return f"U+{ord(ch):04X} {unicodedata.name(ch, 'unnamed character')}"


def lookalike(word: str) -> str | None:
    """The first letter in a Latin word that only looks Latin, or None."""
    if not re.search(r"[A-Za-z]", word):
        return None
    for ch in word:
        if ord(ch) < 128 or not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        if name.startswith("CYRILLIC") or ch in GREEK_LOOKALIKES:
            return ch
        if name.startswith("FULLWIDTH LATIN"):
            return ch
    return None


def check_characters(path: str, text: str) -> list[str]:
    problems = []
    for n, line in enumerate(text.split("\n"), 1):
        for col, ch in enumerate(line, 1):
            if hidden(ch) and ch != "\r":
                problems.append(
                    message(
                        f"{path}:{n}",
                        Problem(
                            f"column {col} holds an invisible character, "
                            f"{describe(ch)}, which can make the text read "
                            "differently from what it says.",
                            "delete it. As it can't be seen, the simplest way is to "
                            "type the line again.",
                        ),
                    )
                )
        for m in WORD.finditer(line):
            letter = lookalike(m.group())
            if letter:
                problems.append(
                    message(
                        f"{path}:{n}",
                        Problem(
                            f"'{m.group()}', at column {m.start() + 1}, has a letter "
                            f"that only looks Latin, {describe(letter)}.",
                            "type the word again with a Latin keyboard layout.",
                        ),
                    )
                )
    return problems


def is_code(path: str) -> bool:
    return Path(path).suffix in CODE or Path(path).name in CODE_NAMES


# The comment each kind of code file opens with.
OPENING = {".py": '"""', ".lua": "--", ".js": "//", ".css": "/*", ".html": "$--"}
PLAN_STEP = re.compile(r"\bstep \d+[a-z]?\b", re.I)


def opening(path: str) -> str | None:
    p = Path(path)
    if p.name == "Makefile" or p.parent.as_posix() == ".github/workflows":
        return "#"
    return OPENING.get(p.suffix)


def check_layout(path: str, text: str) -> list[str]:
    problems = []

    def found(where: str, error: str, fix: str) -> None:
        problems.append(message(where, Problem(error, fix)))

    lead = opening(path)
    first = next((x for x in text.splitlines() if x and not x.startswith("#!")), "")
    if lead and not first.startswith(lead):
        found(
            path,
            f"the file doesn't open with a {lead} comment saying what it does.",
            "add one before the code: a sentence or two on what the file is for.",
        )
    for n, line in enumerate(text.split("\n"), 1):
        if PLAN_STEP.search(line):
            found(
                f"{path}:{n}",
                "the line refers to a step of the launch plan, which the code "
                "outlives.",
                "say what the code does or why, without the step.",
            )
    if "\r" in text:
        found(
            path,
            "the file has CR (Windows) line endings.",
            "save it with LF line endings, which most editors offer.",
        )
    if text and not text.endswith("\n"):
        found(path, "the file doesn't end with a newline.", "add one at its end.")
    for n, line in enumerate(text.split("\n"), 1):
        if line != line.rstrip():
            found(f"{path}:{n}", "the line ends with spaces.", "delete them.")
        if "\t" in line and Path(path).name != "Makefile":
            found(f"{path}:{n}", "the line holds a tab.", "indent with spaces.")
    return problems


def tracked(root: Path) -> list[str]:
    git = subprocess.run(
        [GIT, "-C", str(root), "ls-files", "-z"], capture_output=True, check=False
    )
    if git.returncode != 0:
        sys.exit(f"check_text: git ls-files failed in {root}: run it in a clone.")
    # A name that isn't UTF-8 keeps its bytes as surrogates; check() reports it.
    names = git.stdout.decode("utf-8", errors="surrogateescape")
    return [p for p in names.split("\0") if p]


def check(root: Path, files: list[str], code: bool) -> list[str]:
    problems = []
    for path in files:
        try:
            path.encode("utf-8")
        except UnicodeEncodeError:
            shown = path.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
            problems.append(
                message(
                    shown,
                    Problem(
                        "the file's name is not valid UTF-8.",
                        "rename the file, retyping its name.",
                    ),
                )
            )
            continue
        if Path(path).suffix in BINARY or not (root / path).is_file():
            continue
        if (root / path).stat().st_size > MAX_FILE:
            continue  # lint.py reports it, over its size limit
        data = (root / path).read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as e:
            problems.append(
                message(
                    path,
                    Problem(
                        f"the file is not valid UTF-8 (at byte {e.start}).",
                        "save it as UTF-8: most editors offer this when saving.",
                    ),
                )
            )
            continue
        found = check_characters(path, text)
        if code and is_code(path):
            found += check_layout(path, text)
        if len(found) > MAX_REPORTED:
            more = len(found) - MAX_REPORTED
            found = found[:MAX_REPORTED] + [
                message(
                    path,
                    Problem(
                        f"the file has {more} more problems like these.",
                        "fix the ones above, then run the check again to see the "
                        "rest.",
                    ),
                )
            ]
        problems += found
    return problems


def main() -> None:
    args = sys.argv[1:]
    code = "--code" in args
    rest = [a for a in args if a != "--code"]
    root = Path(rest[0]).resolve() if rest else ROOT
    files = tracked(root)
    problems = check(root, files, code)
    if problems:
        print(show(problems) + "\n")
    kind = "characters and layout" if code else "characters"
    print(f"check_text: {len(files)} files, {kind}: {len(problems)} problem(s).")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
