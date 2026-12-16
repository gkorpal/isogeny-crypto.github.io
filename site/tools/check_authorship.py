"""Check that every change has one human author.

  make check-authorship                    the commits on origin/main..HEAD
                                           (make test runs it)
  make check-authorship ARGS='BASE..HEAD'  another range of commits
  python3 site/tools/check_authorship.py RANGE --text "PR title" FILE ...

Only humans are authors (CONTRIBUTING.md, "Authorship and AI"): AI may help,
but a person is responsible for every statement. So this fails on:

  * a line starting "Co-authored-by:" (in any case), in a commit message or
    a text given with --text: every change has one author;
  * a line starting "Generated with", ignoring emoji and punctuation before
    it (an emoji, then "Generated with ..."), as AI tools sign their work.
    Prose such as "the figure was generated with Sage" is fine;
  * a commit whose author is a bot: a name or email containing "[bot]".
    Dependabot is the one exception, and only for a change confined to
    .github/ (its security updates of the workflows' actions);
  * an invisible character (check_text.py's definition: zero-width spaces,
    bidirectional controls, ...) in a commit message or a text given with
    --text: it can make the text read differently from what it says.

This is the portable core: it reads git and plain text, nothing else. On
GitHub, github_authorship.py adds the pull request's title and description,
and checks with GitHub's API that every commit is by the person who opened
the pull request.

Each problem is a message saying where, the Error and its Fix (wiki.message).
If the start of the range doesn't exist here (a clone without origin/main),
this says so and checks nothing. Python standard library only. Written from
scratch for the wiki.
"""

import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import NoReturn

from check_text import describe, hidden
from wiki import GIT, ROOT, Problem, message, see, show

DEFAULT_RANGE = "origin/main..HEAD"
SEE = see("authorship")
EXEMPT_BOT = "dependabot[bot]"
EXEMPT_PATHS = (".github/",)

CO_AUTHOR = re.compile(r"^\s*co-authored-by\s*:", re.I)
GENERATED = re.compile(r"^[^A-Za-z]*generated with\b", re.I)

# A commit: its sha, author name and email, and message.
Commit = dict[str, str]


def rewrite(where: str, what: str) -> str:
    """How to change `where` (a commit, or the pull request's title or
    description) so that `what` goes."""
    if where.startswith("commit "):
        return (
            f"{what}. A commit's message can't be changed in the browser: make "
            "the change again on a new branch and open a new pull request. On "
            "your computer, `git commit --amend` changes the last commit's "
            "message (`git rebase -i` an older one); then push with "
            "`git push --force-with-lease`."
        )
    return (
        f"{what}: click Edit next to the pull request's title, or on its "
        "description, and save. The check runs again by itself."
    )


def text_problems(where: str, text: str) -> list[str]:
    """Problems in one commit message, title or description."""
    problems = []
    invisible = [
        (n, ch)
        for n, line in enumerate(text.splitlines(), 1)
        for ch in line
        if hidden(ch) and ch != "\r"
    ]
    if invisible:
        n, ch = invisible[0]
        more = f", and {len(invisible) - 1} more" if len(invisible) > 1 else ""
        problems.append(
            message(
                where,
                Problem(
                    f"line {n} has an invisible character, {describe(ch)}{more}, "
                    "which can make the text read differently from what it says.",
                    rewrite(where, "type the line again, without it"),
                ),
            )
        )
    for line in text.splitlines():
        quoted = repr(line.strip()[:70])
        if CO_AUTHOR.match(line):
            problems.append(
                message(
                    where,
                    Problem(
                        f"it names a co-author ({quoted}), but every change has one "
                        "human author.",
                        rewrite(where, "delete the line") + " " + SEE,
                    ),
                )
            )
        elif GENERATED.match(line):
            problems.append(
                message(
                    where,
                    Problem(
                        f"it says it was generated ({quoted}), but a person writes "
                        "and answers for every change.",
                        rewrite(where, "delete the line") + " " + SEE,
                    ),
                )
            )
    return problems


def is_bot(name: str | None, email: str | None) -> bool:
    return "[bot]" in (name or "").lower() or "[bot]" in (email or "").lower()


def is_exempt_bot(name: str | None, email: str | None) -> bool:
    return EXEMPT_BOT in (name or "").lower() or EXEMPT_BOT in (email or "").lower()


def only_exempt_paths(files: Iterable[str] | None) -> bool:
    """Whether a change touches only what the exempt bot may change."""
    return files is not None and all(f.startswith(EXEMPT_PATHS) for f in files)


def check(
    commits: list[Commit],
    texts: Iterable[tuple[str, str]] = (),
    files: Iterable[str] | None = None,
) -> list[str]:
    """Problems in `commits` (dicts: sha, name, email, message), the `texts`
    ((label, text) pairs) and the change as a whole (`files`: every path it
    touches, for the Dependabot exception)."""
    problems = []
    for label, text in texts:
        problems += text_problems(label, text)
    only_github = only_exempt_paths(files)
    for c in commits:
        where = f"commit {c['sha'][:7]}"
        problems += text_problems(where, c["message"])
        if is_bot(c["name"], c["email"]) and not (
            is_exempt_bot(c["name"], c["email"]) and only_github
        ):
            problems.append(
                message(
                    where,
                    Problem(
                        f"its author, {c['name']} <{c['email']}>, is a bot, but only "
                        "people author changes.",
                        "make the change again yourself, as a commit of your own. "
                        + SEE,
                    ),
                )
            )
    return problems


def git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(
        [GIT, *args], cwd=cwd, capture_output=True, encoding="utf-8", check=True
    ).stdout


def commits_in(revision_range: str, cwd: Path = ROOT) -> tuple[list[Commit], set[str]]:
    """The commits in a git range, oldest first, and every path they touch.

    Each commit is read on its own: its message may hold any character, but
    git allows no NUL in a name or an email, so NUL separates them safely."""
    commits: list[Commit] = []
    for sha in git("rev-list", "--reverse", revision_range, cwd=cwd).split():
        name, email, message = git(
            "show", "-s", "--format=%aN%x00%aE%x00%B", sha, cwd=cwd
        ).split("\x00", 2)
        commits.append(
            {"sha": sha, "name": name, "email": email, "message": message.rstrip("\n")}
        )
    files: set[str] = set()
    for c in commits:
        files |= {
            f
            for f in git(
                "show", "--format=", "--name-only", c["sha"], cwd=cwd
            ).splitlines()
            if f
        }
    return commits, files


USAGE = "check_authorship.py [RANGE] [--text LABEL FILE] ..."


def fail(error: str, fix: str) -> NoReturn:
    sys.exit(message("check_authorship", Problem(error, fix)))


def main() -> None:
    args = sys.argv[1:]
    texts: list[tuple[str, str]] = []
    while "--text" in args:
        i = args.index("--text")
        if i + 2 >= len(args):
            fail("--text needs a label and a file.", f"run it as: {USAGE}")
        label, path = args[i + 1], args[i + 2]
        try:
            texts.append((label, Path(path).read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError) as e:
            fail(f"{path} can't be read: {e}", "check the file's name.")
        del args[i : i + 3]
    if len(args) > 1:
        fail("it was given more than one range of commits.", f"run it as: {USAGE}")
    revision_range = args[0] if args else DEFAULT_RANGE
    base = revision_range.split("..")[0] if ".." in revision_range else None
    if (
        base
        and subprocess.run(
            [GIT, "rev-parse", "--verify", "--quiet", base + "^{commit}"],
            cwd=ROOT,
            capture_output=True,
        ).returncode
    ):
        print(
            f"check_authorship: can't find {base} here, so no commits were checked "
            f"(run `git fetch origin` to check them)."
        )
        commits: list[Commit] = []
        files: set[str] | None = None
    else:
        try:
            commits, files = commits_in(revision_range)
        except subprocess.CalledProcessError as e:
            fail(
                f"git can't read the commits {revision_range}: "
                f"{(e.stderr or '').strip()}",
                "run it in a clone of the repository, with a range such as "
                "origin/main..HEAD.",
            )
    problems = check(commits, texts, files)
    if problems:
        print(show(problems) + "\n")
    print(
        f"check_authorship: {len(commits)} commit(s), {len(texts)} text(s), "
        f"{len(problems)} problem(s)."
    )
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
