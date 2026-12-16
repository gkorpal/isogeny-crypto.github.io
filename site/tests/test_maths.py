#!/usr/bin/env python3
"""Test the maths: the filter (site/filters/maths.lua), which fixes brackets
and a few symbols, and how the build reports maths Pandoc cannot convert.

  make test-maths     (runs: python3 site/tests/test_maths.py)

1. Each case in CASES is converted with and without the filter:
   - the filter changes nothing but brackets and the symbols it fixes: both
     outputs have the same symbols in the same order and the same structures
     (fractions, scripts, roots, tables). Only grouping may differ; for
     brackets, whether they stretch and their form; and the fixed symbols
     (see SAME). A script after a bracket attaches to the bracket,
     as in LaTeX, rather than to the whole bracketed group;
   - its brackets stretch as listed (True: stretches, as after \\left), or,
     where nothing is listed, the output is exactly Pandoc's own;
   - the TeX kept in the MathML comes back exactly as written;
   - Pandoc does not warn.
   A control checks that Pandoc alone still makes plain brackets stretch, so
   the test is not passing for some other reason. If it fails after a Pandoc
   upgrade, the filter may no longer be needed.
2. Every page of the wiki gets the same first and third checks, and its
   stretching brackets must be exactly those after \\left, \\right and \\middle,
   and those of matrices and binomials.
3. Each symbol fix in FIXES gives the MathML listed, and its TeX comes back
   as written. A control checks that Pandoc alone still writes it otherwise;
   if one fails after a Pandoc upgrade, that fix may no longer be needed.
4. A formula Pandoc cannot convert stops the build, and the message names the
   page and gives Pandoc's own warning about the formula as written.

Python standard library only. Written from scratch for the wiki.
"""
import html
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SITE = TESTS.parent
FILTER = SITE / "filters" / "maths.lua"
sys.path.insert(0, str(SITE))
from build import (  # noqa: E402
    ROOT,
    check_tools,
    pages,
    stop_on_warnings,
    undo_rewrites,
)
from wiki import read_messages  # noqa: E402

PANDOC = os.environ.get("PANDOC", "pandoc")

T, F = True, False
# (TeX, how its brackets stretch in order, or None for "exactly as Pandoc
# alone").
CASES: list[tuple[str, list[bool] | None]] = [
    (r"E_0[2^{2a}]", [F, F]),
    (r"f(x) = |x|", [F, F, F, F]),
    (r"\mathrm{End}(E) \cong \mathcal{O}", [F, F]),
    (r"\left(\frac{1}{2}\right)", [T, T]),
    (r"\left. \frac{df}{dx} \right|_{x=0}", [T]),
    (r"\left\{ x \middle| x^2 = 1 \right\}", [T, T, T]),
    (r"\left[ (a, b) \right]", [T, F, F, T]),
    (r"\left \langle P, Q \right \rangle", [T, T]),
    (r"\bigl( x \bigr) \Big[ y \Big]", None),
    (r"\{ x \} \| y \| \langle z \rangle", None),
    (r"\sqrt[3]{x} + \sqrt[(n)]{y}", [F, F]),
    (r"\text{(a) or [b] | c} \quad \operatorname{deg}(\phi)", [F, F]),
    (r"\begin{array}{c|c} (a) & [b] \\ c & d \end{array}", [F, F, F, F]),
    (r"\begin{aligned} a &= (b) \\[2pt] c &= d \end{aligned}", [F, F]),
    (r"\left(\begin{array}{c} P_A \\ Q_A \end{array}\right)", [T, T]),
    (r"50\% \text{ of } [x]", [F, F]),
    (r"(p+1)^2 + [\phi]_* \psi + a_{|c_i|}", [F, F, F, F, F, F]),
    (
        r"\binom{n}{k} \begin{pmatrix} a & (b) \\ c & d \end{pmatrix}",
        [T, T, T, F, F, T],
    ),
    (r"x \pmod{2^e}", None),
]
# The symbol fixes: (TeX, what the filter's MathML must contain, what Pandoc's
# own has instead).
FIXES: list[tuple[str, str | None, str | None]] = [
    (r"a * b", "<mo>∗</mo>", "<mo>*</mo>"),
    (r"E^* + [\phi]_*", "<mo>∗</mo></msub>", "<mo>*</mo></msub>"),
    (r"A \setminus B", "<mo>∖</mo>", "<mo>\\</mo>"),
    (
        r"\tilde{E} + \tilde x",
        '<mo accent="true">˜</mo>',
        '<mo accent="true">\u0303</mo>',
    ),
    (r"\widetilde{xy}", '<mo accent="true">\u0303</mo>', None),
    (
        r"\text{a*b} \operatorname*{arg\,max} \begin{gather*} x \\* y \end{gather*}",
        None,
        None,
    ),
]
# Symbols counted the same in the comparison with Pandoc's own MathML: what Pandoc
# writes, and what the filter makes it write instead.
SAME = {"*": "∗", "\\": "∖", "\u0303": "˜"}

# A formula Pandoc cannot convert, with brackets before the error.
BROKEN = r"E_0[2](x) + \frac{1}"

FENCES = set("()[]|{}⟨⟩‖⌊⌋⌈⌉")
MATH = re.compile(r"<math\b.*?</math>", re.S)
MO = re.compile(r"<mo([^>]*)>([^<]*)</mo>")
ANNOTATION = re.compile(
    r'<annotation encoding="application/x-tex">(.*?)</annotation>', re.S
)
STRETCHING = re.compile(r"\\(?:left|right|middle)(?![A-Za-z])\s*(\\[A-Za-z]+|\\.|.)")
# Matrices and binomials with brackets: each brings a pair that stretches.
PAIRS = re.compile(r"\\begin\{[pbBvV]matrix\}|\\[dt]?binom(?![A-Za-z])")
LEAF = re.compile(r"<(mi|mn|mo|mtext|ms|mspace)\b([^>]*)>([^<]*)")
TAG = re.compile(r"<(m[a-z]+)\b")


def convert(
    source: str | Path, use_filter: bool, from_file: bool = False
) -> tuple[list[str], list[str]]:
    """Pandoc's MathML for source (Markdown text, or a page's path):
    (formulas, warnings)."""
    args = [PANDOC, "--from", "markdown", "--to", "html5", "--mathml"]
    args += ["--lua-filter", str(FILTER)] if use_filter else []
    r = subprocess.run(
        args + ([str(source)] if from_file else []),
        input=None if from_file else str(source),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if r.returncode:
        sys.exit(f"pandoc failed:\n{r.stderr}")
    return MATH.findall(r.stdout), [
        line for line in r.stderr.splitlines() if line.strip()
    ]


def stretch(math: str) -> list[bool]:
    """Whether each bracket in a formula stretches, in order."""
    return [
        (re.search(r'stretchy="true"', attrs) is not None)
        for attrs, text in MO.findall(math)
        if html.unescape(text).strip() in FENCES
    ]


def shape(
    math: str,
) -> tuple[list[tuple[str, str, str]], list[tuple[str, int]]]:
    """What the filter must not change: the symbols in order, and how many of
    each structure."""
    math = ANNOTATION.sub("", math)
    leaves = []
    for tag, attrs, text in LEAF.findall(math):
        attrs = re.sub(r'\s*(stretchy|form)="[^"]*"', "", attrs)
        leaves.append((tag, attrs, SAME.get(html.unescape(text), html.unescape(text))))
    return leaves, sorted(Counter(t for t in TAG.findall(math) if t != "mrow").items())


def tex(math: str) -> str | None:
    m = ANNOTATION.search(math)
    return m.group(1) if m else None


def compare(filtered: list[str], plain: list[str]) -> list[str]:
    """Problems with filtered formulas against Pandoc's own (plain)."""
    if len(filtered) != len(plain):
        return [f"{len(filtered)} formulas with the filter, {len(plain)} without"]
    problems = []
    for n, (f, p) in enumerate(zip(filtered, plain), 1):
        if shape(f) != shape(p):
            problems.append(
                f"formula {n} ({html.unescape(tex(p) or '?')}): the filter changed "
                "more than brackets and the symbols it fixes"
            )
        if undo_rewrites(tex(f) or "") != tex(p):
            problems.append(
                f"formula {n}: its TeX does not come back as written: "
                f"{html.unescape(undo_rewrites(tex(f) or ''))!r}"
            )
    return problems


# report(ok, label, problems): one test's result.
Report = Callable[..., None]


def check_cases(report: Report) -> None:
    """The cases, all on one page."""
    page = "\n\n".join(f"${t}$" for t, _ in CASES)
    filtered, warned = convert(page, True)
    plain, _ = convert(page, False)
    report(not warned, "cases: Pandoc does not warn", warned)
    report(
        len(filtered) == len(plain) == len(CASES),
        f"cases: {len(CASES)} formulas convert",
        [f"{len(filtered)} with the filter, {len(plain)} without"],
    )
    if len(filtered) == len(plain) == len(CASES):
        for (t, want), f, p in zip(CASES, filtered, plain):
            problems = compare([f], [p])
            if want is None and f != p:
                problems.append(
                    "the filter changed this formula, which it must leave alone"
                )
            if want is not None and stretch(f) != want:
                problems.append(f"brackets stretch as {stretch(f)}, expected {want}")
            report(not problems, f"case: {t}", problems)
        plain_brackets = [
            p for (t, want), p in zip(CASES, plain) if want is not None and F in want
        ]
        report(
            any(T in stretch(p) for p in plain_brackets),
            "control: without the filter, Pandoc makes plain brackets stretch",
            [
                "Pandoc no longer does: check whether site/filters/maths.lua is "
                "still needed"
            ],
        )


def check_pages(report: Report) -> None:
    """Every page of the wiki."""
    for path in pages():
        name = path.relative_to(ROOT).as_posix()
        filtered, warned = convert(path, True, from_file=True)
        plain, _ = convert(path, False, from_file=True)
        problems = list(warned) + compare(filtered, plain)
        stretching = sum(stretch(f).count(True) for f in filtered)
        sources = [html.unescape(tex(p) or "") for p in plain]
        expected = sum(
            sum(d != "." for d in STRETCHING.findall(t)) + 2 * len(PAIRS.findall(t))
            for t in sources
        )
        if stretching != expected:
            problems.append(
                f"{stretching} brackets stretch, but \\left, \\right, \\middle, "
                f"matrices and binomials account for {expected}"
            )
        report(not problems, f"{name}: {len(filtered)} formulas", problems)


def check_fixes(report: Report) -> None:
    """The symbol fixes."""
    page = "\n\n".join(f"${t}$" for t, _, _ in FIXES)
    filtered, warned = convert(page, True)
    plain, _ = convert(page, False)
    report(
        not warned and len(filtered) == len(plain) == len(FIXES),
        f"fixes: {len(FIXES)} formulas convert without warnings",
        warned,
    )
    if len(filtered) == len(plain) == len(FIXES):
        for (t, contains, before), f, p in zip(FIXES, filtered, plain):
            problems = compare([f], [p])
            text = html.unescape(ANNOTATION.sub("", f))
            if contains and contains not in text:
                problems.append(f"the MathML does not contain {contains}")
            if before and before not in html.unescape(ANNOTATION.sub("", p)):
                problems.append(
                    f"control: Pandoc alone no longer writes {before}; "
                    "check whether this fix is still needed"
                )
            if not contains and not before and f != p:
                problems.append(
                    "the filter changed this formula, which it must leave alone"
                )
            report(not problems, f"fix: {t}", problems)


def check_broken(report: Report) -> None:
    """A formula Pandoc cannot convert stops the build."""
    _, warned = convert(f"${BROKEN}$", True)
    _, plain_warned = convert(f"$${BROKEN}$$", False)
    try:
        stop_on_warnings({"schemes/example.md": warned})
        message, problems = "", ["the build did not stop"]
    except SystemExit as stop:
        message, problems = str(stop.code), []
    if not warned:
        problems.append("Pandoc did not warn")
    if not any(m.where == "schemes/example.md" for m in read_messages(message)):
        problems.append("the message does not name the page, as where, Error and Fix")
    if not plain_warned or "\n".join(plain_warned) + "\n" not in message + "\n":
        problems.append(
            "the message does not quote Pandoc's warning for the formula as written"
        )
    if problems:
        problems.append("message:\n          " + message.replace("\n", "\n          "))
    report(not problems, "a formula Pandoc cannot convert stops the build", problems)


def main() -> None:
    check_tools()
    failures = 0

    def report(ok: bool, label: str, problems: Iterable[str] = ()) -> None:
        nonlocal failures
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for p in () if ok else problems:
            print(f"        {p}")
        failures += not ok

    check_cases(report)
    check_pages(report)
    check_fixes(report)
    check_broken(report)

    if failures:
        sys.exit(f"{failures} maths test(s) failed.")
    print("all maths tests passed")


if __name__ == "__main__":
    main()
