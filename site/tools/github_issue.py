"""Open an issue on GitHub: the monthly link job's report (CI only).

  python3 site/tools/github_issue.py TITLE LABEL FILE

The issue's text is FILE. Uses GITHUB_REPOSITORY and GITHUB_TOKEN, and
GITHUB_API_URL (all set by GitHub Actions). Python standard library only.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def open_issue(
    api: str, repo: str, token: str, title: str, label: str, body: str
) -> str:
    """The new issue's address."""
    req = urllib.request.Request(
        f"{api}/repos/{repo}/issues",
        data=json.dumps({"title": title, "body": body, "labels": [label]}).encode(),
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    # Only GitHub's API, from GITHUB_API_URL.
    with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310
        url: str = json.load(r).get("html_url", "")
        return url


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit("usage: github_issue.py TITLE LABEL FILE")
    title, label, path = sys.argv[1:]
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        sys.exit("github_issue: GITHUB_REPOSITORY and GITHUB_TOKEN must be set")
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    try:
        body = Path(path).read_text(encoding="utf-8")
        url = open_issue(api, repo, token, title, label, body)
    except (OSError, ValueError, urllib.error.URLError) as e:
        sys.exit(f"github_issue: could not open the issue: {e}")
    print(f"github_issue: opened {url}")


if __name__ == "__main__":
    main()
