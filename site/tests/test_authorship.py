#!/usr/bin/env python3
"""Test the authorship check (site/tools/check_authorship.py) and its GitHub
layer (site/tools/github_authorship.py).

  make test-authorship     (runs: python3 site/tests/test_authorship.py)

The core is tested on a temporary git repository with one commit per case,
the GitHub layer on made-up events and API answers, so nothing touches the
network or the wiki's own history. Each broken case must fail with its
message; each control must pass:

  core
    human            ordinary commits by a person pass
    co-author        a Co-authored-by line fails, in any case
    generated        a line of an emoji then "Generated with ..." fails
    prose            "generated with Sage" inside a sentence passes
    bot author       a commit by a [bot] email fails
    dependabot       Dependabot changing only .github/ passes
    dependabot page  Dependabot changing a page fails
    text             a description with a Co-authored-by line fails
  GitHub layer
    one person       a pull request whose commits are all the opener's passes,
                     also from two emails of one account
    someone else     a commit by another account fails
    unlinked email   a commit from an email linked to no account fails
    bot type         a commit GitHub calls a Bot fails
    title            a title with "Generated with" fails
    dependabot PR    Dependabot's pull request confined to .github/ passes
    push             a push whose commit has a Co-authored-by line fails

Python standard library only. Written from scratch for the wiki.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
from check_authorship import check, commits_in  # noqa: E402
from github_authorship import run  # noqa: E402
from wiki import GIT  # noqa: E402

PERSON = ("Ada Researcher", "ada@example.org")


def git(repo, *args, author=PERSON):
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


def commit_case(message, author=PERSON, path="schemes/page.md"):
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

CORE = [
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
        "the pull request's description: it names a co-author",
    ),
]


def api_for(commits, files=("schemes/key-establishment/sidh.md",)):
    def api(path):
        if "/commits" in path:
            return commits if "page=1" in path else []
        if "/files" in path:
            return [{"filename": f} for f in files] if "page=1" in path else []
        raise AssertionError(path)

    return api


def gh_commit(sha, login, email, message="Fix a typo", type_="User"):
    return {
        "sha": sha * 40,
        "author": None if login is None else {"login": login, "type": type_},
        "commit": {"author": {"name": "Ada", "email": email}, "message": message},
    }


def pr_event(title="Fix a typo", body="", opener="ada", type_="User"):
    return {
        "pull_request": {
            "number": 7,
            "title": title,
            "body": body,
            "user": {"login": opener, "type": type_},
        }
    }


def layer(event_name, event, api=None):
    return run(event_name, event, "owner/wiki", api)[1]


GITHUB = [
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
        "the pull request's title: it says it was generated",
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
]


def main():
    failures = 0
    for group, cases in (("core", CORE), ("GitHub layer", GITHUB)):
        for label, case, expected in cases:
            problems = case()
            ok = (
                not problems
                if expected is None
                else any(expected in p for p in problems)
            )
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'}  {group}: {label}")
            if not ok:
                want = (
                    "to pass"
                    if expected is None
                    else f"a problem containing {expected!r}"
                )
                print(f"        expected {want}; found:")
                for p in problems or ["(nothing)"]:
                    print(f"        {p}")
    if failures:
        sys.exit(f"{failures} authorship test(s) failed.")
    print("all authorship tests passed")


if __name__ == "__main__":
    main()
