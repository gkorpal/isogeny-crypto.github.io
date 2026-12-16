"""Report possible misspellings in the pages, as advice for the reviewer.

  python3 site/tools/spell_pages.py CODESPELL [codespell's options] FILE ...
      (make lint-code runs it on index.md and schemes/)

Runs codespell on the pages and prints each finding as a "warning:" line, so
that CI's Summary page lists it under Warnings. It never fails on a finding:
contributors are not held to a spelling check (MAINTAINING.md, step 10a). It
fails only if codespell can't be run.

Python standard library only. Written from scratch for the wiki.
"""

import subprocess
import sys


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("spell_pages: usage: spell_pages.py CODESPELL [options] FILE ...")
    try:
        run = subprocess.run(
            sys.argv[1:], capture_output=True, encoding="utf-8", check=False
        )
    except OSError as e:
        sys.exit(f"spell_pages: can't run {sys.argv[1]}: {e}")
    # codespell exits 65 when it finds something, 0 when it doesn't.
    if run.returncode not in (0, 65):
        sys.exit(f"spell_pages: {sys.argv[1]} failed:\n{run.stderr}")
    findings = [line for line in run.stdout.splitlines() if line.strip()]
    for line in findings:
        print(f"warning: {line} (a possible misspelling, for the reviewer)")
    print(f"spell_pages: {len(findings)} possible misspelling(s) in the pages.")


if __name__ == "__main__":
    main()
