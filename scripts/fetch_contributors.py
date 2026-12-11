"""Pre-render step: page dates from git, and contributor credits from GitHub.

Runs on full renders (`npm run build`, `npm test`, CI), not in `npm run preview`.

  1. Each scheme page's mtime := its last commit, which Quarto shows as the
     "Modified" date. Local git only; always runs.
  2. Contributor credits: the GitHub API maps each page's commits to GitHub
     handles (local git only has names and emails), written to
     .contributors/<page path>.md for contributors.lua to append to the page.
     This runs only in CI, where GitHub Actions supplies a token, so nobody
     needs one locally. Local builds keep any snippet already fetched and show
     a placeholder otherwise. To fetch locally anyway (60 requests/hour
     without a token): FETCH_CONTRIBUTORS=1 npm run build
"""
import os
import json
import urllib.request
import subprocess
from pathlib import Path

REPO = "isogeny-crypto/isogeny-crypto.github.io"
os.chdir(Path(__file__).resolve().parent.parent)  # paths below are relative to the repo root
CONTRIBUTORS_DIR = Path(".contributors")

QUARTO_FULL_RENDER = os.environ.get("QUARTO_PROJECT_RENDER_ALL") == "1"
CALLED_DIRECTLY    = os.environ.get("QUARTO_PROJECT_OUTPUT_DIR") is None

if not (QUARTO_FULL_RENDER or CALLED_DIRECTLY):
    print("fetch_contributors.py: skipping in preview mode.")
    raise SystemExit(0)

if CALLED_DIRECTLY:
    print("fetch_contributors.py: running standalone.")

# Contributor credits come from CI; locally only on request (see the docstring).
FETCH = os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("FETCH_CONTRIBUTORS") == "1"

def snippet_path_for(file_path):
    """Map schemes/key-establishment/sidh.qmd -> .contributors/schemes/key-establishment/sidh.md.

    Keyed by source path (not title) so that pages whose titles contain one
    another, e.g. FESTA / QFESTA, can never pick up each other's snippet.
    contributors.lua computes the same path from the page being rendered.
    """
    return CONTRIBUTORS_DIR / file_path.with_suffix(".md")

def write_snippet(path, markdown):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8")

PENDING = "\n\n**Contributors:** Pending GitHub sync...\n"           # CI: fetch failed
LOCAL = "\n\n**Contributors:** listed on the published site.\n"     # local builds

scheme_files = sorted(Path("schemes").rglob("*.qmd"))

# Give every page a snippet, so it renders even if the fetch below is skipped
# or fails. Locally, replace CI's "Pending" text with the local placeholder.
placeholder = PENDING if FETCH else LOCAL
for file_path in scheme_files:
    snippet_path = snippet_path_for(file_path)
    if not snippet_path.exists() or (not FETCH and snippet_path.read_text(encoding="utf-8") == PENDING):
        write_snippet(snippet_path, placeholder)

# Remove snippets whose page no longer exists (renamed or deleted pages).
wanted = {snippet_path_for(f) for f in scheme_files}
for snippet in CONTRIBUTORS_DIR.rglob("*.md"):
    if snippet not in wanted:
        snippet.unlink()

github_token = os.environ.get("GITHUB_TOKEN")
headers = {"User-Agent": "isogeny-crypto-wiki-build"}
if github_token:
    headers["Authorization"] = f"token {github_token}"

for file_path in scheme_files:
    # 1. Sync mtime to last git commit (drives the page's "Modified" date)
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", str(file_path)],
            capture_output=True, text=True
        )
        if result.stdout.strip():
            ts = float(result.stdout.strip())
            os.utime(file_path, (ts, ts))
    except Exception:
        pass

    # 2. Fetch contributors, under every path the file has had: the API's
    #    ?path= filter does not follow renames (e.g. schemes/key-exchange/).
    if not FETCH:
        continue
    snippet_path = snippet_path_for(file_path)
    result = subprocess.run(
        ["git", "log", "--follow", "--name-only", "--format=", "--", str(file_path)],
        capture_output=True, text=True
    )
    paths = {file_path.as_posix(), *result.stdout.split()}

    try:
        handles = set()
        for path in sorted(paths):
            url = (f"https://api.github.com/repos/{REPO}/commits"
                   f"?path={path}&per_page=100")
            req = urllib.request.Request(url, headers=headers)
            response = urllib.request.urlopen(req)
            commits = json.loads(response.read())

            for commit in commits:
                if isinstance(commit, dict) and commit.get("author"):
                    login = commit["author"].get("login")
                    if login:
                        handles.add(login)

        if handles:
            links = [f"[\\@{h}](https://github.com/{h})" for h in sorted(handles)]
            markdown = f"\n\n**Contributors:** {', '.join(links)}\n"
        else:
            markdown = "\n\n**Contributors:** No GitHub history found yet.\n"

        write_snippet(snippet_path, markdown)

    except Exception as e:
        print(f"Warning: could not fetch contributors for {file_path}: {e}")
