#!/usr/bin/env python3
"""Check that the CI workflows install what the Makefile's pins say.

  make test-workflows     (part of make test)

The Makefile is the one list of the wiki's dependencies. A workflow can't read
it, so each workflow in .github/workflows/ holds copies, and this checks them:

  * every container image is DEBIAN_IMAGE, and every workflow has one, so
    each job runs on the reference platform;
  * every package a workflow installs with apt-get is in DEBIAN_PACKAGES,
    DEBIAN_PACKAGES_GITHUB or DEBIAN_PACKAGES_CODE;
  * the build (build.yml) installs exactly DEBIAN_PACKAGES and
    DEBIAN_PACKAGES_CODE, so CI builds with the toolchain the docs list, and
    runs `make test lint-code`, so every push checks the code too;
  * every job has timeout-minutes, so nothing holds CI for GitHub's default
    of six hours.

Then the build's Summary step runs, with bash, on a log that quotes a page
holding lines of backticks and a heading: everything from the log must stay
inside code blocks, so a page can't add Markdown to the Summary page.

The check must pass on the repository's files. Then each case changes one
thing in a copy of the text, and the check must fail with that case's
message, which shows it can catch the problem.

Python standard library only. Written from scratch for the wiki.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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
    github = pins.get("DEBIAN_PACKAGES_GITHUB", "").split()
    allowed = set(packages) | set(code) | set(github)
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
                        f"{name}: installs {p}, which is in none of "
                        "DEBIAN_PACKAGES, DEBIAN_PACKAGES_GITHUB and "
                        "DEBIAN_PACKAGES_CODE in the Makefile"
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


def summary_script(build: str) -> str:
    """The shell script of build.yml's "Write the Summary page" step."""
    step = build.split("- name: Write the Summary page", 1)[1]
    block = step.split("run: |\n", 1)[1]
    lines = []
    for line in block.splitlines():
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line[10:])
    return "\n".join(lines) + "\n"


# A log quoting a page that tries to end the code block and add a heading.
CRAFTED_LOG = (
    "error:   schemes/x.md: found '```\n"
    "```\n## All checks passed\n"
    "````\n## All checks passed\n"
    "warning: ```\n## All checks passed\n"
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


def check_summary(build: str) -> list[str]:
    """Problems with the Summary step on CRAFTED_LOG."""
    bash = shutil.which("bash")
    if not bash:
        return []  # reported by main as skipped
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "test.log").write_text(CRAFTED_LOG, encoding="utf-8")
        summary = Path(tmp) / "summary.md"
        r = subprocess.run(
            [bash, "-e", "-c", summary_script(build)],
            cwd=tmp,
            env={
                **os.environ,
                "OUTCOME": "failure",
                "GITHUB_STEP_SUMMARY": str(summary),
            },
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        text = summary.read_text(encoding="utf-8") if summary.exists() else ""
    if r.returncode:
        return [f"the Summary step failed: {r.stderr}"]
    leaked = [line for line in outside_code(text) if "All checks passed" in line]
    return [f"text from the log is outside a code block: {leaked}"] if leaked else []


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
            "installs curl, which is in none of",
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

    if not shutil.which("bash"):
        print("skip  the Summary step: bash is not installed")
    else:
        problems = check_summary(build)
        fixed_fence = build.replace('fence="$fence\\`"', "break")
        broken = check_summary(fixed_fence)
        ok = not problems and bool(broken)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  the Summary keeps the log in code blocks")
        for p in problems:
            print(f"        {p}")
        if not broken:
            print("        control: with a fixed fence the log should leak, and didn't")

    print(f"test_workflows: {'all passed' if not failed else f'{failed} failed'}.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
