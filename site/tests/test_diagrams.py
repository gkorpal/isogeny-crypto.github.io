#!/usr/bin/env python3
"""Test the diagram filter (site/filters/tikz.lua): its safety settings, its
SVG check, and the ids and sizes it gives diagrams on a page.

  make test-diagrams     (runs: python3 site/tests/test_diagrams.py)

Each site/tests/diagrams/*.md file holds ```{.tikz ...} blocks with two extra
attributes, which the filter ignores:

  expect="build"    the block must build. All such blocks in a file are built
                    together as one page, so their ids must not clash.
  expect="reject"   the block must fail on its own page, with `error="..."`
                    in the message, and leave nothing in the cache.

In the source, @SECRET@ becomes the absolute path of a file holding a random
secret, and @MARKER@ the absolute path of a file that must never appear. The
secret must appear nowhere: not in the messages, the output or the cache.
`control="read"` also compiles the block with plain LaTeX, without the
protection, which must succeed: this proves the file is really readable, so
the test is not passing for some other reason.

Every test uses fresh temporary folders, never the real diagram cache.
Python standard library only. Written from scratch for the wiki.
"""
import os
import re
import secrets
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SITE = TESTS.parent
FILTER = SITE / "filters" / "tikz.lua"
sys.path.insert(0, str(SITE))
from build import check_tools  # noqa: E402

PANDOC = os.environ.get("PANDOC", "pandoc")
LATEX = os.environ.get("LATEX", "latex")

BLOCK = re.compile(r"^```\{\.tikz([^\n]*)\}\n(.*?)\n```", re.M | re.S)
ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def blocks(md: Path) -> Iterator[tuple[str, dict[str, str], str]]:
    for header, src in BLOCK.findall(md.read_text(encoding="utf-8")):
        attrs = dict(ATTR.findall(header))
        yield header, attrs, src


def preamble() -> str:
    """The filter's LaTeX preamble, so the control compiles exactly what the
    filter does."""
    m = re.search(
        r"local PREAMBLE = \[\[\n(.*?)\]\]", FILTER.read_text(encoding="utf-8"), re.S
    )
    if not m:
        sys.exit("test_diagrams: no PREAMBLE found in site/filters/tikz.lua")
    return m.group(1)


def files_in(folder: Path) -> list[Path]:
    return [p for p in Path(folder).rglob("*") if p.is_file()]


def run_page(
    name: str, body: str, fill: Callable[[str], str]
) -> tuple[int, str, str, list[str]]:
    """Build one page with the filter alone. Returns (code, messages, html, the
    cached files' text)."""
    with tempfile.TemporaryDirectory() as tmp:
        root, cache = Path(tmp) / "wiki", Path(tmp) / "cache"
        root.mkdir()
        page = root / name
        page.write_text(fill(body), encoding="utf-8")
        out = root / "out.html"
        env = {**os.environ, "TIKZ_CACHE": str(cache), "WIKI_ROOT": str(root)}
        for var in ("openin_any", "openout_any", "shell_escape"):
            env.pop(var, None)
        r = subprocess.run(
            [
                PANDOC,
                str(page),
                "--from",
                "markdown",
                "--to",
                "html5",
                "--lua-filter",
                str(FILTER),
                "-o",
                str(out),
            ],
            cwd=root,
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        html = out.read_text(encoding="utf-8") if out.exists() else ""
        cached = (
            [p.read_text(encoding="utf-8", errors="replace") for p in files_in(cache)]
            if cache.exists()
            else []
        )
        return r.returncode, r.stdout + r.stderr, html, cached


def control(src: str, fill: Callable[[str], str]) -> bool:
    """Compile with plain LaTeX: shell escape off, but no openin_any setting."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "d.tex").write_text(
            preamble() + fill(src) + "\n\\end{document}\n", encoding="utf-8"
        )
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("openin_any", "openout_any")
        }
        r = subprocess.run(
            [
                LATEX,
                "-no-shell-escape",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "d.tex",
            ],
            cwd=tmp,
            env=env,
            capture_output=True,
            encoding="utf-8",
        )
        return r.returncode == 0


def check_built(html: str, count: int) -> list[str]:
    """Problems with the diagrams on a built page."""
    problems = []
    figures = re.findall(r'<figure class="tikz-diagram".*?</figure>', html, re.S)
    if len(figures) != count:
        return [f"expected {count} diagrams on the page, found {len(figures)}"]
    ids = re.findall(r"\sid=['\"]([^'\"]+)", html)
    dup = sorted(k for k, v in Counter(ids).items() if v > 1)
    if dup:
        problems.append(f"ids used twice on the page: {', '.join(dup[:5])}")
    for n, fig in enumerate(figures, 1):
        fig_ids = re.findall(r"\sid=['\"]([^'\"]+)", fig)
        wrong = [i for i in fig_ids if not i.startswith(f"tikz{n}-")]
        if wrong:
            problems.append(
                f"diagram {n}: ids without the prefix tikz{n}-: {', '.join(wrong[:5])}"
            )
        missing = set(re.findall(r"href=['\"]#([^'\"]+)", fig)) - set(fig_ids)
        if missing:
            names = ", ".join(sorted(missing)[:5])
            problems.append(f"diagram {n}: links to ids it does not have: {names}")
        size = re.search(r"<svg[^>]*\swidth='([^']*)'[^>]*\sheight='([^']*)'", fig)
        if not size or not all(re.fullmatch(r"\d+\.\d+em", v) for v in size.groups()):
            problems.append(f"diagram {n}: width and height are not in em")
        for bad in ("<style", "<script", "<?xml", "<!--"):
            if bad in fig:
                problems.append(f"diagram {n}: contains {bad}")
    return problems


def main() -> None:
    check_tools()
    failures = 0

    def report(ok: bool, label: str, problems: Iterable[str] = ()) -> None:
        nonlocal failures
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for p in problems:
            print(f"        {p}")
        failures += not ok

    with tempfile.TemporaryDirectory() as tmp:
        secret = secrets.token_hex(16)
        secret_file = Path(tmp) / "outside" / "secret.tex"
        secret_file.parent.mkdir()
        secret_file.write_text(secret + "\n", encoding="utf-8")
        marker = Path(tmp) / "outside" / "marker.tex"

        def fill(text: str) -> str:
            return text.replace("@SECRET@", secret_file.as_posix()).replace(
                "@MARKER@", marker.as_posix()
            )

        files = sorted((TESTS / "diagrams").glob("*.md"))
        if not files:
            report(False, "no test diagrams found in site/tests/diagrams/")
        for md in files:
            cases = list(blocks(md))
            if not cases:
                report(False, f"{md.name}: no ```{{.tikz}} blocks found")
                continue
            good = [(h, a, s) for h, a, s in cases if a.get("expect") == "build"]
            bad = [(h, a, s) for h, a, s in cases if a.get("expect") == "reject"]
            for h, a, s in cases:
                if a.get("expect") not in ("build", "reject"):
                    report(
                        False,
                        f'{md.name}: block without expect="build" or "reject": '
                        + h.strip(),
                    )

            if good:
                body = "\n\n".join(f"```{{.tikz{h}}}\n{s}\n```" for h, _, s in good)
                code, messages, html, _ = run_page(md.name, body, fill)
                problems = (
                    [f"the build failed:\n{messages.strip()}"]
                    if code
                    else check_built(html, len(good))
                )
                report(
                    not problems,
                    f"{md.name}: {len(good)} diagram(s) build together",
                    problems,
                )

            for h, a, s in bad:
                label = f"{md.name}: {a.get('fig-alt', h.strip())}"
                marker.unlink(missing_ok=True)
                code, messages, html, cached = run_page(
                    md.name, f"```{{.tikz{h}}}\n{s}\n```", fill
                )
                problems = []
                if code == 0:
                    problems.append("the diagram built, but it must be rejected")
                if f"{md.name}, diagram 1 (" not in messages:
                    problems.append(
                        "the message does not name the page and the diagram"
                    )
                if a.get("error", "") not in messages:
                    problems.append(f"the message does not contain {a.get('error')!r}")
                if cached:
                    problems.append("the rejected diagram was cached")
                if any(secret in t for t in (messages, html, *cached)):
                    problems.append("the secret leaked")
                if marker.exists():
                    problems.append("the file the diagram tried to create exists")
                if a.get("control") == "read" and not control(s, fill):
                    problems.append(
                        "control: plain LaTeX could not read the file either, so this "
                        "test proves nothing on this system"
                    )
                if problems:
                    problems.append(
                        "messages:\n          "
                        + messages.strip().replace("\n", "\n          ")
                    )
                report(not problems, label, problems)

    if failures:
        sys.exit(f"{failures} diagram test(s) failed.")
    print("all diagram tests passed")


if __name__ == "__main__":
    main()
