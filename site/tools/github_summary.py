"""Write a build's Summary page, and a GitHub annotation for each problem.

  python3 site/tools/github_summary.py LOG OUTCOME    (build.yml, after the checks)

LOG is the output of `make test lint-code`; OUTCOME is the step's outcome,
"success" or "failure". The Summary page (the file GITHUB_STEP_SUMMARY names)
shows, in order:

  * the result: "All checks passed", or "Failed:" and the check that failed,
    named in plain words, with its make target;
  * What to fix: each error, as where, Error and Fix (wiki.message);
  * Warnings, for the reviewer: the same form, and they never fail the checks;
  * the full output, folded.

Each error and warning is also printed as a GitHub annotation, which shows at
the end of the run's page and, in a pull request, on the line it names. The
log quotes contributors' text: the Summary keeps it inside code blocks, and
the annotations escape it, so a page can add neither Markdown to the Summary
nor commands for GitHub (SECURITY.md).

This is GitHub's layer: off GitHub, the same messages are in the output of
`make test`. Python standard library only. Written from scratch for the wiki.
"""

import os
import re
import sys
from pathlib import Path

from wiki import ROOT, Message, read_messages

# What each make target checks, in plain words (the Makefile's `test` and
# `lint-code`).
TARGETS = {
    "lint": "the checks of the wiki's pages and lists",
    "test-text": "the check for hidden characters",
    "verify-changed": "the check of new bibliography entries",
    "check-authorship": "the authorship check",
    "build": "the build",
    "check": "the check of links in the built site",
    "test-links": "the tests of the link check",
    "test-html": "the checks of the built pages' HTML",
    "test-accessibility": "the accessibility checks",
    "test-layout": "the layout checks",
    "test-maths": "the maths checks",
    "test-diagrams": "the diagram checks",
    "test-colors": "the checks of the color palette",
    "test-lint": "the tests of the checks",
    "test-authorship": "the tests of the authorship check",
    "test-workflows": "the checks of the workflows",
    "test-external": "the tests of the outside-link check",
    "lint-code": "the checks of the code (for maintainers)",
}
FAILED_TARGET = re.compile(r"make: \*\*\* \[[^]]*?: ([\w-]+)\]")
WHERE = re.compile(r"([^\s:,]+)(?::(\d+))?")


def failed_target(log: str) -> str | None:
    found = FAILED_TARGET.findall(log)
    return found[-1] if found else None


def code_block(text: str) -> list[str]:
    """text in a fenced code block: the fence is longer than any run of
    backticks in it, so nothing inside can end the block."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [fence + "text", text, fence]


def as_text(m: Message) -> str:
    return f"{m.where}:\n{m.kind}: {m.error}\nFix: {m.fix}"


def summary(log: str | None, outcome: str) -> str:
    """The Summary page's Markdown, for the log (None: no log was written)."""
    lines: list[str] = []
    messages = read_messages(log or "")
    errors = [m for m in messages if m.kind == "Error"]
    warnings = [m for m in messages if m.kind == "Warning"]
    if outcome == "success":
        lines.append("## All checks passed")
    elif log is None:
        lines += ["## Failed before the checks ran", "", "See the run's log."]
    else:
        target = failed_target(log)
        name = TARGETS.get(target or "", "")
        if name:
            lines.append(f"## Failed: {name} ({target})")
        else:
            lines.append(f"## Failed: {target}" if target else "## Failed")
        lines += ["", "### What to fix", ""]
        if errors:
            lines += code_block("\n\n".join(as_text(m) for m in errors))
        else:
            lines.append(
                "The check stopped without saying what to fix: the end of the full "
                "output says why. If it doesn't help, ask in the pull request."
            )
    if warnings:
        lines += [
            "",
            "### Warnings",
            "",
            "For the reviewer: these never fail the checks.",
            "",
        ]
        lines += code_block("\n\n".join(as_text(m) for m in warnings))
    if log is not None:
        lines += ["", "<details><summary>Full output</summary>", ""]
        lines += code_block(log.rstrip("\n"))
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n"


def escape(text: str, property_value: bool = False) -> str:
    """text as GitHub's workflow commands carry it: no line break or % can end
    or change the command."""
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        text = text.replace(":", "%3A").replace(",", "%2C")
    return text


def annotations(log: str) -> list[str]:
    """One workflow command per error and warning in the log. A message whose
    where is a file of the repository points at that file, and line if given."""
    commands = []
    for m in read_messages(log):
        # GitHub shows the file and line itself; otherwise the title says where.
        where = WHERE.match(m.where)
        props = []
        if where and (ROOT / where.group(1)).is_file():
            props.append(f"file={escape(where.group(1), True)}")
            if where.group(2):
                props.append(f"line={where.group(2)}")
            props.append(f"title={m.kind}")
        else:
            props.append(f"title={escape(m.kind + ': ' + m.where, True)}")
        level = "error" if m.kind == "Error" else "warning"
        text = escape(f"{m.error}\nFix: {m.fix}")
        commands.append(f"::{level} {','.join(props)}::{text}")
    return commands


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: github_summary.py LOG OUTCOME")
    path, outcome = Path(sys.argv[1]), sys.argv[2]
    log = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(summary(log, outcome))
    else:
        print(summary(log, outcome))
    for command in annotations(log or ""):
        print(command)


if __name__ == "__main__":
    main()
