"""The GitHub layer of the authorship check (run in CI only).

  python3 site/tools/github_authorship.py     (in GitHub Actions: .github/workflows/authorship.yml)

Reads the event GitHub Actions describes in GITHUB_EVENT_PATH and runs
check_authorship.py's checks on it, adding what only GitHub knows:

  pull request  its title and description are checked like commit messages;
                its commits and files come from GitHub's API; a commit is by a
                bot if GitHub says its author's type is "Bot" or the login ends
                in [bot]; and every commit must be by the person who opened the
                pull request, as GitHub's API reports the account behind each
                commit's email. That copes with one person using several emails.
                A commit from an email linked to no account fails, saying how
                to link it. So no pull request is co-authored.
  push          the pushed commits (from the event, or from git when GitHub
                lists only some of them), as check_authorship.py checks them.

Uses GITHUB_REPOSITORY and GITHUB_TOKEN. Python standard library only.
Written from scratch for the wiki.
"""

import json
import os
import sys
import urllib.request

from check_authorship import (
    SEE,
    check,
    commits_in,
    is_bot,
    is_exempt_bot,
    only_exempt_paths,
)

API = "https://api.github.com"
ZERO = "0" * 40
LINK_EMAIL = (
    "add the email to your GitHub account (Settings → Emails), or set git's user.email "
    "to your GitHub noreply address, and make the commit again"
)


def github_api(token):
    def get(path):
        req = urllib.request.Request(
            API + path,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                **({"Authorization": f"Bearer {token}"} if token else {}),
            },
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    return get


def paged(api, path):
    items, page = [], 1
    while True:
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def check_pull_request(event, repo, api):
    pr = event["pull_request"]
    opener = pr["user"]["login"]
    number = pr["number"]
    raw = paged(api, f"/repos/{repo}/pulls/{number}/commits")
    files = {f["filename"] for f in paged(api, f"/repos/{repo}/pulls/{number}/files")}
    commits = [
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
    exempt = is_exempt_bot(opener, "") and only_exempt_paths(files)
    if pr["user"].get("type") == "Bot" and not exempt:
        problems.append(
            f"the pull request was opened by a bot, @{opener}. Only people author changes {SEE}."
        )
    for c, commit in zip(raw, commits):
        where = f"commit {c['sha'][:7]}"
        account = c.get("author")
        if account is None:
            problems.append(
                f"{where}: its email, {commit['email']}, belongs to no GitHub account, so GitHub "
                f"can't tell who made it. To fix it, {LINK_EMAIL} {SEE}."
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
                f"{where}: GitHub says its author, @{login}, is a bot. Only people author "
                f"changes {SEE}."
            )
        if login.lower() != opener.lower():
            problems.append(
                f"{where}: it is by @{login}, but @{opener} opened the pull request. Every "
                f"commit in a pull request is by the person who opened it {SEE}."
            )
    return len(commits), problems


def check_push(event):
    listed = event.get("commits") or []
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


def run(event_name, event, repo, api):
    if event_name in ("pull_request", "pull_request_target"):
        return check_pull_request(event, repo, api)
    if event_name == "push":
        return check_push(event)
    return 0, []


def main():
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        sys.exit(
            "github_authorship: GITHUB_EVENT_PATH is not set; this runs in GitHub Actions. "
            "Locally, run `make check-authorship`."
        )
    with open(path, encoding="utf-8") as f:
        event = json.load(f)
    count, problems = run(
        os.environ.get("GITHUB_EVENT_NAME", ""),
        event,
        os.environ.get("GITHUB_REPOSITORY", ""),
        github_api(os.environ.get("GITHUB_TOKEN")),
    )
    for p in problems:
        print(p)
    print(f"github_authorship: {count} commit(s), {len(problems)} problem(s).")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
