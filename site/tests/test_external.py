#!/usr/bin/env python3
"""Test the external link checker (site/tools/check_external.py) without the
internet: it visits a small web server on this machine, which answers each
path as a real site might.

  make test-external     (runs: python3 site/tests/test_external.py)

  /ok          200                        ok
  /moved       301 to /ok                 ok (redirects are followed)
  /no-head     405 to HEAD, 200 to GET    ok (some sites refuse HEAD)
  /gone        404                        dead
  /removed     410                        dead
  /forbidden   403                        could not check
  /busy        429                        could not check
  /broken      500                        could not check
  /slow        answers after the timeout  could not check
  a port where nothing listens            dead (connection refused)
  a .invalid name, which never resolves   dead

Then the report must list the dead links with their pages, say the others
could not be checked, and fail; a site whose links all work must pass.

Last, github_issue.py, which opens the monthly job's issue, posts to the same
server as if it were GitHub's API: the issue must arrive with its title, label,
text and token, and a refusal must end with a plain message.

Python standard library only. Written from scratch for the wiki.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
from check_external import check, external_links, report  # noqa: E402

TIMEOUT = 1.0
STATUS = {
    "/ok": 200,
    "/gone": 404,
    "/removed": 410,
    "/forbidden": 403,
    "/busy": 429,
    "/broken": 500,
}


class Handler(BaseHTTPRequestHandler):
    def answer(self, body: bool) -> None:
        path = self.path
        if path == "/moved":
            self.send_response(301)
            self.send_header("Location", "/ok")
        elif path == "/no-head":
            self.send_response(405 if self.command == "HEAD" else 200)
        elif path == "/slow":
            time.sleep(TIMEOUT * 3)
            self.send_response(200)
        else:
            self.send_response(STATUS.get(path, 404))
        self.send_header("Content-Length", "2")
        self.end_headers()
        if body:
            self.wfile.write(b"ok")

    def do_HEAD(self) -> None:
        self.answer(False)

    def do_GET(self) -> None:
        self.answer(True)

    def log_message(self, format: str, *args: object) -> None:
        pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


EXPECTED = {
    "/ok": "ok",
    "/moved": "ok",
    "/no-head": "ok",
    "/gone": "dead",
    "/removed": "dead",
    "/forbidden": "unchecked",
    "/busy": "unchecked",
    "/broken": "unchecked",
    "/slow": "unchecked",
}


class FakeGitHub(BaseHTTPRequestHandler):
    """GitHub's API for opening issues: accepts repository o/r, refuses others."""

    received: list[tuple[str, dict[str, object], str]] = []  # (path, JSON, token)

    def do_POST(self) -> None:
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGitHub.received.append(
            (self.path, data, self.headers.get("Authorization", ""))
        )
        ok = self.path == "/repos/o/r/issues"
        self.send_response(201 if ok else 422)
        self.end_headers()
        self.wfile.write(b'{"html_url": "https://github.com/o/r/issues/1"}')

    def log_message(self, *args: object) -> None:
        pass


def open_issue(api: str, repo: str, report: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TESTS.parent / "tools" / "github_issue.py")]
        + ["Dead links", "error", str(report)],
        env={
            **os.environ,
            "GITHUB_API_URL": api,
            "GITHUB_REPOSITORY": repo,
            "GITHUB_TOKEN": "t0ken",
            "PYTHONIOENCODING": "utf-8",
        },
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def check_issue() -> list[str]:
    """Problems with opening the issue on a fake GitHub."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    api = f"http://127.0.0.1:{server.server_address[1]}"
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "links.md"
        report.write_text("Checked 3 links: 1 dead.\n", encoding="utf-8")
        opened = open_issue(api, "o/r", report)
        refused = open_issue(api, "o/other", report)
    server.shutdown()
    want = (
        "/repos/o/r/issues",
        {
            "title": "Dead links",
            "body": "Checked 3 links: 1 dead.\n",
            "labels": ["error"],
        },
        "Bearer t0ken",
    )
    problems = []
    if (
        opened.returncode
        or "opened https://github.com/o/r/issues/1" not in opened.stdout
    ):
        problems.append(
            f"the issue was not reported as opened: {opened.stdout}{opened.stderr}"
        )
    if not FakeGitHub.received or FakeGitHub.received[0] != want:
        problems.append(f"GitHub received {FakeGitHub.received[:1]}, not {want}")
    if refused.returncode != 1 or "could not open the issue" not in refused.stderr:
        problems.append(f"a refusal ended with: {refused.stderr}")
    if "Traceback" in opened.stderr + refused.stderr:
        problems.append("a traceback")
    return problems


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    refused = f"http://127.0.0.1:{free_port()}/nothing"
    unresolved = "http://no-such-site.invalid/"
    urls = {base + p: v for p, v in EXPECTED.items()} | {
        refused: "dead",
        unresolved: "dead",
    }
    failures = 0

    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        links = "".join(f'<a href="{u}">x</a>' for u in urls)
        (site / "index.html").write_text(
            f"<!DOCTYPE html><p>{links}<a href='#local'>in page</a></p>",
            encoding="utf-8",
        )
        found = external_links(site)
        results = check(found, timeout=TIMEOUT, delay=0)
    server.shutdown()

    for url, want in urls.items():
        got, reason = results.get(url, ("missing", ""))
        ok = got == want
        failures += not ok
        shown = url.replace(base, "") or url
        print(f"{'ok  ' if ok else 'FAIL'}  {shown}: {got} ({reason})")
        if not ok:
            print(f"        expected {want}")

    text, failed = report(found, results)
    checks = [
        (failed, "the report fails when a link is dead"),
        (
            f"- {base}/gone (HTTP 404): on index.html" in text,
            "the report lists a dead link with its page",
        ),
        (
            "## Could not check" in text and f"{base}/busy (HTTP 429)" in text,
            "the report lists what could not be checked",
        ),
        ("#local" not in text, "links inside the site are left out"),
    ]
    only_ok = {u: r for u, r in results.items() if r[0] != "dead"}
    checks.append((not report(found, only_ok)[1], "a report with no dead links passes"))
    for ok, label in checks:
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
    problems = check_issue()
    failures += bool(problems)
    print(f"{'ok  ' if not problems else 'FAIL'}  the link job's issue is opened")
    for p in problems:
        print(f"        {p}")
    if failures:
        print(text)
        sys.exit(f"{failures} external link test(s) failed.")
    print("all external link tests passed")


if __name__ == "__main__":
    main()
