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
    runs `make test lint-code`, so every push checks the code too.

The check must pass on the repository's files. Then each case changes one
thing in a copy of the text, and the check must fail with that case's
message, which shows it can catch the problem.

Python standard library only. Written from scratch for the wiki.
"""
import re
import sys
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
        if name == BUILD and not re.search(r"\bmake test lint-code\b", text):
            problems.append(f"{name}: doesn't run `make test lint-code`")
    return problems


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
            {**workflows, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n"},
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

    print(f"test_workflows: {'all passed' if not failed else f'{failed} failed'}.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
