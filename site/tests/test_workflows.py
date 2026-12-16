#!/usr/bin/env python3
"""Check that the CI workflows install what the Makefile's pins say.

  make test-workflows     (part of make test)

The Makefile is the one list of the wiki's dependencies. A workflow can't read
it, so each workflow in .github/workflows/ holds copies, and this checks them:

  * every container image is DEBIAN_IMAGE, and every workflow has one, so
    each job runs on the reference platform;
  * every package a workflow installs with apt-get is in DEBIAN_PACKAGES or
    DEBIAN_PACKAGES_CODE;
  * the build (build.yml) installs exactly DEBIAN_PACKAGES and
    DEBIAN_PACKAGES_CODE, so CI builds with the toolchain the docs list, and
    runs `make test lint-code`, so every push checks the code too;
  * every job has timeout-minutes, so nothing holds CI for GitHub's default
    of six hours.

Then the build's Summary step: build.yml must run site/tools/github_summary.py,
with GitHub's workflow commands off while the checks run. The tool runs on a
log that quotes a page holding lines of backticks, a heading, and text that
looks like a workflow command:

  * everything from the log stays inside code blocks, so a page can't add
    Markdown to the Summary page (and, as a control, with a plain ``` fence
    it would);
  * the Summary names the check that failed in plain words, and shows each
    error under "What to fix", as where, Error and Fix;
  * each problem becomes one annotation, on one line, pointing at its file
    and line, and its text, unescaped, is exactly the message's.

The check must pass on the repository's files. Then each case changes one
thing in a copy of the text, and the check must fail with that case's
message, which shows it can catch the problem.

Python standard library only. Written from scratch for the wiki.
"""
import re
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "site" / "tools"))
import github_summary  # noqa: E402
from wiki import Problem, message  # noqa: E402

WORKFLOWS = ROOT / ".github" / "workflows"
BUILD = "build.yml"


def makefile_vars(text: str) -> dict[str, str]:
    """{name: value} for the simple `NAME = value` lines, joining continued lines."""
    text = text.replace("\\\n", " ")
    return {
        m[1]: " ".join(m[2].split())
        for m in re.finditer(r"^([A-Z_]+)\s*=[ \t]*(.*)$", text, re.M)
    }


def installed(line: str) -> list[str]:
    """The packages on an `apt-get install` line: its words after `install`,
    without options or redirection."""
    words = line.split("install", 1)[1].split(">")[0].split()
    return [w for w in words if not w.startswith("-")]


def jobs(text: str) -> dict[str, str]:
    """{job id: its text} for the jobs of a workflow (two-space indent)."""
    part = text.split("\njobs:\n", 1)[1] if "\njobs:\n" in text else ""
    found = re.split(r"^  ([\w-]+):[ \t]*\n", part, flags=re.M)
    return dict(zip(found[1::2], found[2::2]))


def check(makefile: str, workflows: dict[str, str]) -> list[str]:
    """Problems found, given the Makefile's text and {file name: text} of the
    workflows."""
    pins = makefile_vars(makefile)
    image = pins.get("DEBIAN_IMAGE", "")
    packages = pins.get("DEBIAN_PACKAGES", "").split()
    code = pins.get("DEBIAN_PACKAGES_CODE", "").split()
    allowed = set(packages) | set(code)
    problems = []
    if not image or not packages:
        problems.append("the Makefile has no DEBIAN_IMAGE or DEBIAN_PACKAGES")
    if BUILD not in workflows:
        problems.append(f"there is no {BUILD}")
    for name, text in sorted(workflows.items()):
        images = re.findall(r"^\s*image:\s*(\S+)", text, re.M)
        if not images:
            problems.append(
                f"{name}: no container image; every job runs in DEBIAN_IMAGE"
            )
        for found in images:
            if found != image:
                problems.append(
                    f"{name}: image {found} is not the Makefile's DEBIAN_IMAGE, {image}"
                )
        joined = re.sub(r"\\\n\s*", " ", text)  # a command continued over lines
        for line in re.findall(r"apt-get install.*", joined):
            got = installed(line)
            for p in got:
                if p not in allowed:
                    problems.append(
                        f"{name}: installs {p}, which is in neither "
                        "DEBIAN_PACKAGES nor DEBIAN_PACKAGES_CODE in the Makefile"
                    )
            if name == BUILD and sorted(got) != sorted(packages + code):
                problems.append(
                    f"{name}: installs {' '.join(got)}, not the Makefile's "
                    f"DEBIAN_PACKAGES and DEBIAN_PACKAGES_CODE, "
                    f"{' '.join(packages + code)}"
                )
        for job, body in jobs(text).items():
            if not re.search(r"^    timeout-minutes: *\d+", body, re.M):
                problems.append(f"{name}: job {job} has no timeout-minutes")
        if name == BUILD and not re.search(r"\bmake test lint-code\b", text):
            problems.append(f"{name}: doesn't run `make test lint-code`")
    return problems


# A log quoting a page that tries to end the code block, add a heading, and
# send GitHub a command.
QUOTED = "found '```\n```\n## All checks passed\n````\n::add-mask::x 100%,ok'"
CRAFTED_LOG = (
    "python3 site/tools/lint.py\n"
    + message("schemes/key-establishment/sidh.md:7", Problem(QUOTED, "delete it."))
    + "\n\n"
    + message("index.md", Problem("```\n## All checks passed", "x."), warn=True)
    + "\n\nlint: 1 error(s), 1 warning(s).\n"
    "make: *** [Makefile:175: lint] Error 1\n"
)


def outside_code(markdown: str) -> list[str]:
    """The lines of markdown outside fenced code blocks (backtick fences)."""
    outside, fence = [], 0
    for line in markdown.splitlines():
        ticks = len(line) - len(line.lstrip("`"))
        if fence == 0 and ticks >= 3:
            fence = ticks
        elif fence and ticks >= fence and not line.strip("`").strip():
            fence = 0
        elif fence == 0:
            outside.append(line)
    return outside


def leaked(text: str) -> list[str]:
    return [line for line in outside_code(text) if "All checks passed" in line]


def unescape(text: str) -> str:
    return text.replace("%0A", "\n").replace("%0D", "\r").replace("%25", "%")


def check_summary(build: str) -> list[str]:
    """Problems with build.yml's Summary step and github_summary.py."""
    problems = []
    if "site/tools/github_summary.py test.log" not in build:
        problems.append("build.yml doesn't write the Summary with github_summary.py")
    if not re.search(r"::stop-commands::\$token.*make test.*::\$token::", build, re.S):
        problems.append("build.yml doesn't turn workflow commands off for the checks")
    text = github_summary.summary(CRAFTED_LOG, "failure")
    if leaked(text):
        problems.append(f"text from the log is outside a code block: {leaked(text)}")
    if "## Failed: the checks of the wiki's pages and lists (lint)" not in text:
        problems.append("the Summary doesn't name the check that failed")
    fix = text.split("### What to fix", 1)[-1].split("### Warnings", 1)[0]
    if "sidh.md:7:\nError: found" not in fix or "Fix: delete it." not in fix:
        problems.append("the error is not under What to fix, as where, Error and Fix")
    commands = github_summary.annotations(CRAFTED_LOG)
    if len(commands) != 2 or any("\n" in c or "\r" in c for c in commands):
        problems.append(f"expected two one-line annotations, got {commands}")
        return problems
    first = commands[0]
    head, _, data = first[2:].partition("::")
    if not head.startswith("error file=schemes/key-establishment/sidh.md,line=7,"):
        problems.append(f"the annotation doesn't point at the file and line: {first}")
    if unescape(data) != f"{QUOTED}\nFix: delete it.":
        problems.append(f"the annotation's text is not the message's: {first}")
    return problems


def check_summary_control() -> bool:
    """With a plain ``` fence, the crafted log must leak: the test can catch it."""

    def plain(text: str) -> list[str]:
        return ["```text", text, "```"]

    with mock.patch.object(github_summary, "code_block", plain):
        return bool(leaked(github_summary.summary(CRAFTED_LOG, "failure")))


def main() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    workflows = {p.name: p.read_text(encoding="utf-8") for p in WORKFLOWS.glob("*.yml")}
    failed = 0

    problems = check(makefile, workflows)
    for p in problems:
        print(f"FAIL  {p}")
    failed += bool(problems)
    if not problems:
        names = ", ".join(sorted(workflows))
        print(f"ok    the workflows ({names}) match the Makefile's pins")

    build = workflows.get(BUILD, "")
    image = makefile_vars(makefile).get("DEBIAN_IMAGE", "")
    # (label, changed Makefile, changed workflows, text the message must contain)
    cases = [
        (
            "other image",
            makefile,
            {**workflows, BUILD: build.replace(image, "debian:13")},
            "is not the Makefile's DEBIAN_IMAGE",
        ),
        (
            "no image",
            makefile,
            {
                **workflows,
                "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n"
                "    timeout-minutes: 5\n",
            },
            "extra.yml: no container image",
        ),
        (
            "unlisted package",
            makefile,
            {**workflows, BUILD: build.replace(" dvisvgm", " dvisvgm curl", 1)},
            "installs curl, which is in neither",
        ),
        (
            "package missing from the build",
            makefile,
            {**workflows, BUILD: build.replace(" dvisvgm", "", 1)},
            "not the Makefile's DEBIAN_PACKAGES",
        ),
        (
            "code check missing from the build",
            makefile,
            {**workflows, BUILD: build.replace(" codespell", "", 1)},
            "not the Makefile's DEBIAN_PACKAGES",
        ),
        (
            "build doesn't run lint-code",
            makefile,
            {**workflows, BUILD: build.replace("make test lint-code", "make test", 1)},
            "doesn't run `make test lint-code`",
        ),
        (
            "job without a time limit",
            makefile,
            {**workflows, BUILD: build.replace("    timeout-minutes: 10\n", "", 1)},
            "build.yml: job deploy has no timeout-minutes",
        ),
        (
            "package added to the Makefile only",
            makefile.replace(
                "texlive-fonts-recommended dvisvgm\n",
                "texlive-fonts-recommended dvisvgm curl\n",
                1,
            ),
            workflows,
            "not the Makefile's DEBIAN_PACKAGES",
        ),
    ]
    for label, mk, wf, expect in cases:
        problems = check(mk, wf)
        if any(expect in p for p in problems):
            print(f"ok    {label}: caught")
        else:
            print(
                f"FAIL  {label}: expected a message containing {expect!r}, "
                f"got {problems}"
            )
            failed += 1

    problems = check_summary(build)
    control = check_summary_control()
    ok = not problems and control
    failed += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  the Summary page and the annotations")
    for p in problems:
        print(f"        {p}")
    if not control:
        print("        control: with a plain fence the log should leak, and didn't")

    print(f"test_workflows: {'all passed' if not failed else f'{failed} failed'}.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
