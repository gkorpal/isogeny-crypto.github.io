"""Find each author's GitHub username, for the credits on each page.

  make profiles     (run in CI before `make build`; optional anywhere else)

Git history knows each author's name and email, not their GitHub account. For
each email that authored a commit to a scheme page (the pages that show
credits), this asks GitHub's API which account made that email's latest such
commit, and writes {email: username} to .github-profiles.json at the
repository root (not committed). site/build.py then credits each page's
authors as @username, linked to their GitHub profile; without the file, it
shows their git names.

The repository asked is GITHUB_REPOSITORY (set by GitHub Actions, so a fork's
run asks the fork), otherwise the wiki's own (wiki.REPO). It
makes one request per page author on each run; the token in GITHUB_TOKEN, if
set, raises GitHub's limit of 60 requests an hour. An email GitHub can't match
to an account, a bot, or a commit GitHub doesn't have is left out: that
author keeps their git name. If GitHub can't be reached, this warns, writes
what it found, and exits 0: the credits then fall back to git names, and the
build goes on.

The build needs the full history (in CI, a checkout with fetch-depth 0), or
each page credits only its last author.

Python standard library only. Written from scratch for the wiki.
"""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

import wiki
from wiki import GIT, ROOT

OUT = ROOT / ".github-profiles.json"
REPO = os.environ.get("GITHUB_REPOSITORY") or wiki.REPO
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")


def latest_commits() -> dict[str, str]:
    """{author email, lowercased: the hash of their latest commit to a scheme page}.

    Renamed pages stay under schemes/, so their old paths are covered too."""
    log = subprocess.run(
        [GIT, "-C", str(ROOT), "log", "--format=%aE%x09%H", "--", "schemes"],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    commits: dict[str, str] = {}
    for line in log.splitlines():
        email, _, sha = line.partition("\t")
        commits.setdefault(email.lower(), sha)
    return commits


def login_of(sha: str, headers: dict[str, str]) -> str | None:
    """The GitHub username that made the commit, or None."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/commits/{sha}", headers=headers
    )
    try:
        # Only https://api.github.com.
        with urllib.request.urlopen(req, timeout=30) as response:  # nosec B310
            author: dict[str, str] = json.load(response).get("author") or {}
    except urllib.error.HTTPError as e:
        if e.code in (404, 422):  # GitHub doesn't have this commit
            return None
        raise
    login = author.get("login") or ""
    if (
        author.get("type") == "Bot"
        or login.endswith("[bot]")
        or not LOGIN.fullmatch(login)
    ):
        return None
    return login


def main() -> None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "isogeny-crypto-wiki-build",
    }
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    found: dict[str, str] = {}
    try:
        commits = latest_commits()
    except (OSError, subprocess.CalledProcessError) as e:
        sys.exit(
            f"github_profiles: git can't read the history ({e}); run it in a clone of "
            "the repository."
        )
    try:
        for email, sha in commits.items():
            login = login_of(sha, headers)
            if login:
                found[email] = login
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(
            f"github_profiles: warning: stopped after {len(found)} of {len(commits)} "
            f"authors, so the rest are credited by their git names: {e}",
            file=sys.stderr,
        )
    OUT.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"github_profiles: {len(found)} of {len(commits)} author emails matched to "
        f"GitHub accounts; written to {OUT.name}."
    )


if __name__ == "__main__":
    main()
