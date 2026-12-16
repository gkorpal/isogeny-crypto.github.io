"""The GitHub layer of the authorship check (run in CI only).

  python3 site/tools/github_authorship.py
      (in GitHub Actions: .github/workflows/authorship.yml)

Reads the event GitHub Actions describes in GITHUB_EVENT_PATH and runs
check_authorship.py's checks on it, adding what only GitHub knows:

  pull request  its title and description are checked like commit messages;
                its commits and files come from GitHub's API; a commit is by a
                bot if GitHub says its author's type is "Bot" or the login ends
                in [bot]; and every commit must be by the person who opened the
                pull request, as GitHub's API reports the account behind each
                commit's email. That copes with one person using several
                emails.
                A commit from an email linked to no account fails, saying how
                to link it. So no pull request is co-authored. GitHub's API
                lists at most 250 commits and 3,000 files of a pull request:
                one with more fails, since not all of it could be checked.
  push          the pushed commits (from the event, or from git when GitHub
                lists only some of them), as check_authorship.py checks them.

If GitHub's API can't be read, the check fails, saying so. Uses
GITHUB_REPOSITORY and GITHUB_TOKEN. Python standard library only.
Written from scratch for the wiki.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from check_authorship import (
    SEE,
    Commit,
    check,
    commits_in,
    is_bot,
    is_exempt_bot,
    only_exempt_paths,
)
from wiki import Problem, message, show

API = "https://api.github.com"
ZERO = "0" * 40
LINK_EMAIL = (
    "add the email to your GitHub account (in Settings, under Emails), or set git's "
    "user.email to your GitHub noreply address, and make the commit again."
)

# GitHub's JSON: the event Actions describes, and the API's answers.
Json = dict[str, Any]
# A function that GETs a path of GitHub's API.
Api = Callable[[str], Any]


def github_api(token: str | None) -> Api:
    def get(path: str) -> Any:
        req = urllib.request.Request(
            API + path,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                **({"Authorization": f"Bearer {token}"} if token else {}),
            },
        )
        # Only API, https://api.github.com.
        with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310
            return json.load(r)

    return get


def paged(api: Api, path: str) -> list[Json]:
    items: list[Json] = []
    page = 1
    while True:
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def check_pull_request(event: Json, repo: str, api: Api) -> tuple[int, list[str]]:
    pr = event["pull_request"]
    opener = pr["user"]["login"]
    number = pr["number"]
    raw = paged(api, f"/repos/{repo}/pulls/{number}/commits")
    files = {f["filename"] for f in paged(api, f"/repos/{repo}/pulls/{number}/files")}
    commits: list[Commit] = [
        {
            "sha": c["sha"],
            "name": c["commit"]["author"]["name"],
            "email": c["commit"]["author"]["email"],
            "message": c["commit"]["message"],
        }
        for c in raw
    ]
    texts = [
        ("the pull request's title", pr.get("title") or ""),
        ("the pull request's description", pr.get("body") or ""),
    ]
    problems = check(commits, texts, files)
    # The event says how many there are; the API lists 250 commits and 3,000
    # files at most.
    if (pr.get("commits") or 0) > len(raw):
        problems.append(
            message(
                "the pull request",
                Problem(
                    f"it has {pr['commits']} commits, but GitHub's API lists only "
                    f"{len(raw)}, so not all could be checked.",
                    "split the change into smaller pull requests. " + SEE,
                ),
            )
        )
    if (pr.get("changed_files") or 0) > len(files):
        problems.append(
            message(
                "the pull request",
                Problem(
                    f"it changes {pr['changed_files']} files, but GitHub's API lists "
                    f"only {len(files)}, so not all could be checked.",
                    "split the change into smaller pull requests.",
                ),
            )
        )
    exempt = is_exempt_bot(opener, "") and only_exempt_paths(files)
    if pr["user"].get("type") == "Bot" and not exempt:
        problems.append(
            message(
                "the pull request",
                Problem(
                    f"it was opened by a bot, @{opener}, but only people author "
                    "changes.",
                    "open the pull request yourself, from your own account. " + SEE,
                ),
            )
        )
    for c, commit in zip(raw, commits):
        where = f"commit {c['sha'][:7]}"
        account = c.get("author")
        if account is None:
            problems.append(
                message(
                    where,
                    Problem(
                        f"its email, {commit['email']}, belongs to no GitHub "
                        "account, so GitHub can't tell who made it.",
                        f"{LINK_EMAIL} {SEE}",
                    ),
                )
            )
            continue
        login = account.get("login", "")
        bot = account.get("type") == "Bot" or login.lower().endswith("[bot]")
        if (
            bot
            and not is_bot(commit["name"], commit["email"])
            and not (is_exempt_bot(login, "") and only_exempt_paths(files))
        ):
            problems.append(
                message(
                    where,
                    Problem(
                        f"GitHub says its author, @{login}, is a bot, but only "
                        "people author changes.",
                        "make the change again yourself, as a commit of your own. "
                        + SEE,
                    ),
                )
            )
        if login.lower() != opener.lower():
            problems.append(
                message(
                    where,
                    Problem(
                        f"it is by @{login}, but @{opener} opened the pull request: "
                        "every commit in a pull request is by the person who "
                        "opened it.",
                        f"make the change again in commits of your own, or ask "
                        f"@{login} to open the pull request. " + SEE,
                    ),
                )
            )
    return len(commits), problems


def check_push(event: Json) -> tuple[int, list[str]]:
    listed: list[Json] = event.get("commits") or []
    commits: list[Commit]
    files: set[str]
    before, after = event.get("before", ZERO), event.get("after", ZERO)
    # GitHub lists at most 20 commits in the event; then ask git for them all.
    if len(listed) >= 20 and before != ZERO:
        commits, files = commits_in(f"{before}..{after}")
    else:
        commits = [
            {
                "sha": c["id"],
                "name": c["author"].get("name", ""),
                "email": c["author"].get("email", ""),
                "message": c.get("message", ""),
            }
            for c in listed
        ]
        files = {
            f
            for c in listed
            for key in ("added", "modified", "removed")
            for f in c.get(key, [])
        }
    return len(commits), check(commits, (), files)


def run(event_name: str, event: Json, repo: str, api: Api) -> tuple[int, list[str]]:
    if event_name in ("pull_request", "pull_request_target"):
        try:
            return check_pull_request(event, repo, api)
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
            return 0, [
                message(
                    "the pull request",
                    Problem(
                        f"it could not be read from GitHub's API ({e!r}), so nothing "
                        "was checked.",
                        "run the check again: Re-run all jobs, on its page. If it "
                        "keeps failing, see https://www.githubstatus.com.",
                    ),
                )
            ]
    if event_name == "push":
        return check_push(event)
    return 0, []


def main() -> None:
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        sys.exit(
            message(
                "github_authorship",
                Problem(
                    "GITHUB_EVENT_PATH is not set: this check runs in GitHub "
                    "Actions.",
                    "on your computer, run `make check-authorship` instead.",
                ),
            )
        )
    try:
        with open(path, encoding="utf-8") as f:
            event = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(
            message(
                "github_authorship",
                Problem(
                    f"the event in {path} can't be read: {e}",
                    "run the check again; if it keeps failing, ask a maintainer.",
                ),
            )
        )
    count, problems = run(
        os.environ.get("GITHUB_EVENT_NAME", ""),
        event,
        os.environ.get("GITHUB_REPOSITORY", ""),
        github_api(os.environ.get("GITHUB_TOKEN")),
    )
    if problems:
        print(show(problems) + "\n")
    print(f"github_authorship: {count} commit(s), {len(problems)} problem(s).")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
