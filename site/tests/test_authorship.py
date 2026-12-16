#!/usr/bin/env python3
"""Test the authorship check (site/tools/check_authorship.py) and its GitHub
layer (site/tools/github_authorship.py).

  make test-authorship     (runs: python3 site/tests/test_authorship.py)

The core is tested on a temporary git repository with one commit per case,
the GitHub layer on made-up events and API answers, so nothing touches the
network or the wiki's own history. Each broken case must fail with its
message, written as where, Error and Fix (wiki.message); each control must
pass:

  core
    human            ordinary commits by a person pass
    co-author        a Co-authored-by line fails, in any case
    generated        a line of an emoji then "Generated with ..." fails
    prose            "generated with Sage" inside a sentence passes
    bot author       a commit by a [bot] email fails
    dependabot       Dependabot changing only .github/ passes
    dependabot page  Dependabot changing a page fails
    text             a description with a Co-authored-by line fails
    invisible        a commit message with a zero-width space fails
    separator        a commit message holding git log's old record separator
                     (0x1E) is read as one commit, and passes
    bad range        a range git can't read ends with a plain message
    --text alone     --text without its label and file ends with usage
  GitHub layer
    one person       a pull request whose commits are all the opener's passes,
                     also from two emails of one account
    someone else     a commit by another account fails
    unlinked email   a commit from an email linked to no account fails
    bot type         a commit GitHub calls a Bot fails
    title            a title with "Generated with" fails
    dependabot PR    Dependabot's pull request confined to .github/ passes
    push             a push whose commit has a Co-authored-by line fails
    hidden in text   a description with a bidirectional control fails
    many commits     more commits than the API lists fails
    many files       more files than the API lists fails
    API error        an API that can't be read fails, with a plain message

Python standard library only. Written from scratch for the wiki.
"""
import os
import subprocess
import sys
import tempfile
import urllib.error
from email.message import Message
from collections.abc import Callable
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
from check_authorship import check, commits_in  # noqa: E402
from github_authorship import Api, Json, run  # noqa: E402
from wiki import GIT, ROOT, read_messages  # noqa: E402

CHECK = TESTS.parent / "tools" / "check_authorship.py"

PERSON = ("Ada Researcher", "ada@example.org")
# (label, the case: it returns the problems found, part of the expected message
# or None: no problem)
Case = tuple[str, Callable[[], list[str]], str | None]


def git(repo: Path, *args: str, author: tuple[str, str] = PERSON) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": author[0],
        "GIT_AUTHOR_EMAIL": author[1],
        "GIT_COMMITTER_NAME": author[0],
        "GIT_COMMITTER_EMAIL": author[1],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    return subprocess.run(
        [GIT, *args],
        cwd=repo,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout


def commit_case(
    message: str, author: tuple[str, str] = PERSON, path: str = "schemes/page.md"
) -> list[str]:
    """Problems the core finds in a repository with one commit on top of a base."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        git(repo, "init", "-q", "-b", "main")
        (repo / "README.md").write_text("base\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "Base")
        base = git(repo, "rev-parse", "HEAD").strip()
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("change\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", message, author=author)
        commits, files = commits_in(f"{base}..HEAD", cwd=repo)
        return check(commits, (), files)


BOT = ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com")


def run_check(*args: str) -> list[str]:
    """The output of check_authorship.py run on the wiki with args, as problems
    when it fails; a traceback is a problem in itself."""
    r = subprocess.run(
        [sys.executable, str(CHECK), *args],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    out = (r.stdout + r.stderr).strip()
    if "Traceback" in out:
        return [f"a traceback: {out}"]
    return [out] if r.returncode else []


def one_commit(message: str) -> list[str]:
    """commit_case, and a problem if it didn't read exactly one commit."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        git(repo, "init", "-q", "-b", "main")
        (repo / "a.md").write_text("a\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "Base")
        base = git(repo, "rev-parse", "HEAD").strip()
        (repo / "a.md").write_text("b\n", encoding="utf-8")
        git(repo, "commit", "-q", "-am", message)
        commits, files = commits_in(f"{base}..HEAD", cwd=repo)
    if len(commits) != 1 or commits[0]["message"] != message:
        return [f"read as {commits}"]
    return check(commits, (), files)


CORE: list[Case] = [
    ("human", lambda: commit_case("Fix a typo in SIDH\n\nThe degree was wrong."), None),
    (
        "co-author",
        lambda: commit_case("Add CSIDH\n\nco-authored-by: Someone <s@example.org>"),
        "it names a co-author",
    ),
    (
        "generated",
        lambda: commit_case(
            "Add CSIDH\n\n\U0001f916 Generated with [a tool](https://example.org)"
        ),
        "it says it was generated",
    ),
    (
        "prose",
        lambda: commit_case(
            "Redraw the diagram\n\nThe old one was generated with Sage."
        ),
        None,
    ),
    (
        "bot author",
        lambda: commit_case(
            "Update", author=("helper[bot]", "1+helper[bot]@users.noreply.github.com")
        ),
        "is a bot",
    ),
    (
        "dependabot",
        lambda: commit_case(
            "Bump an action", author=BOT, path=".github/workflows/build.yml"
        ),
        None,
    ),
    ("dependabot page", lambda: commit_case("Bump", author=BOT), "is a bot"),
    (
        "text",
        lambda: check(
            [],
            [("the pull request's description", "Thanks!\nCo-Authored-By: X <x@y.z>")],
        ),
        "the pull request's description:\nError: it names a co-author",
    ),
    (
        "invisible",
        lambda: commit_case("Fix a typo\u200b in SIDH"),
        "line 1 has an invisible character, U+200B ZERO WIDTH SPACE",
    ),
    (
        "separator",
        lambda: one_commit("Fix a typo\x1e\nin SIDH"),
        None,
    ),
    (
        "bad range",
        lambda: run_check("HEAD..no-such-branch"),
        "git can't read the commits",
    ),
    ("--text alone", lambda: run_check("--text"), "--text needs a label and a file"),
]


def api_for(
    commits: list[Json], files: tuple[str, ...] = ("schemes/key-establishment/sidh.md",)
) -> Api:
    def api(path: str) -> list[Json]:
        if "/commits" in path:
            return commits if "page=1" in path else []
        if "/files" in path:
            return [{"filename": f} for f in files] if "page=1" in path else []
        raise AssertionError(path)

    return api


def gh_commit(
    sha: str,
    login: str | None,
    email: str,
    message: str = "Fix a typo",
    type_: str = "User",
) -> Json:
    return {
        "sha": sha * 40,
        "author": None if login is None else {"login": login, "type": type_},
        "commit": {"author": {"name": "Ada", "email": email}, "message": message},
    }


def pr_event(
    title: str = "Fix a typo", body: str = "", opener: str = "ada", type_: str = "User"
) -> Json:
    return {
        "pull_request": {
            "number": 7,
            "title": title,
            "body": body,
            "user": {"login": opener, "type": type_},
        }
    }


def broken_api(path: str) -> Json:
    raise urllib.error.HTTPError(path, 403, "rate limit exceeded", Message(), None)


def no_api(path: str) -> Json:
    raise AssertionError(f"the check asked GitHub's API for {path}")


def layer(event_name: str, event: Json, api: Api = no_api) -> list[str]:
    return run(event_name, event, "owner/wiki", api)[1]


GITHUB: list[Case] = [
    (
        "one person",
        lambda: layer(
            "pull_request",
            pr_event(),
            api_for(
                [
                    gh_commit("a", "ada", "ada@example.org"),
                    gh_commit("b", "ada", "1+ada@users.noreply.github.com"),
                ]
            ),
        ),
        None,
    ),
    (
        "someone else",
        lambda: layer(
            "pull_request",
            pr_event(),
            api_for(
                [
                    gh_commit("a", "ada", "ada@example.org"),
                    gh_commit("b", "bob", "bob@example.org"),
                ]
            ),
        ),
        "it is by @bob, but @ada opened the pull request",
    ),
    (
        "unlinked email",
        lambda: layer(
            "pull_request", pr_event(), api_for([gh_commit("a", None, "ada@laptop")])
        ),
        "belongs to no GitHub account",
    ),
    (
        "bot type",
        lambda: layer(
            "pull_request",
            pr_event(),
            api_for(
                [
                    gh_commit("a", "ada", "ada@example.org"),
                    gh_commit("b", "helper", "h@example.org", type_="Bot"),
                ]
            ),
        ),
        "GitHub says its author, @helper, is a bot",
    ),
    (
        "title",
        lambda: layer(
            "pull_request",
            pr_event(title="Generated with a tool"),
            api_for([gh_commit("a", "ada", "ada@example.org")]),
        ),
        "the pull request's title:\nError: it says it was generated",
    ),
    (
        "dependabot PR",
        lambda: layer(
            "pull_request",
            pr_event(opener="dependabot[bot]", type_="Bot"),
            api_for(
                [
                    {
                        **gh_commit("a", "dependabot[bot]", BOT[1], type_="Bot"),
                        "commit": {
                            "author": {"name": BOT[0], "email": BOT[1]},
                            "message": "Bump an action",
                        },
                    }
                ],
                files=(".github/workflows/build.yml",),
            ),
        ),
        None,
    ),
    (
        "push",
        lambda: layer(
            "push",
            {
                "before": "1" * 40,
                "after": "2" * 40,
                "commits": [
                    {
                        "id": "3" * 40,
                        "author": {"name": "Ada", "email": "ada@example.org"},
                        "message": "Merge\n\nCo-authored-by: X <x@y.z>",
                        "modified": ["schemes/page.md"],
                    }
                ],
            },
        ),
        "it names a co-author",
    ),
    (
        "hidden in text",
        lambda: layer(
            "pull_request",
            pr_event(body="Fixes the degree.\u202e"),
            api_for([gh_commit("a", "ada", "ada@example.org")]),
        ),
        "the pull request's description:\n"
        "Error: line 1 has an invisible character, U+202E",
    ),
    (
        "many commits",
        lambda: layer(
            "pull_request",
            {"pull_request": {**pr_event()["pull_request"], "commits": 300}},
            api_for([gh_commit("a", "ada", "ada@example.org")]),
        ),
        "the pull request:\nError: it has 300 commits, but GitHub's API lists only 1",
    ),
    (
        "many files",
        lambda: layer(
            "pull_request",
            {"pull_request": {**pr_event()["pull_request"], "changed_files": 3500}},
            api_for([gh_commit("a", "ada", "ada@example.org")]),
        ),
        "the pull request:\n"
        "Error: it changes 3500 files, but GitHub's API lists only 1",
    ),
    (
        "API error",
        lambda: layer("pull_request", pr_event(), broken_api),
        "it could not be read from GitHub's API",
    ),
]


def main() -> None:
    failures = 0
    for group, cases in (("core", CORE), ("GitHub layer", GITHUB)):
        for label, case, expected in cases:
            problems = case()
            malformed = [p for p in problems if len(read_messages(p)) != 1]
            ok = not malformed and (
                not problems
                if expected is None
                else any(expected in p for p in problems)
            )
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'}  {group}: {label}")
            if not ok:
                want = (
                    "each problem as where, Error and Fix"
                    if malformed
                    else (
                        "to pass"
                        if expected is None
                        else f"a problem containing {expected!r}"
                    )
                )
                print(f"        expected {want}; found:")
                for p in problems or ["(nothing)"]:
                    print(f"        {p}")
    if failures:
        sys.exit(f"{failures} authorship test(s) failed.")
    print("all authorship tests passed")


if __name__ == "__main__":
    main()
