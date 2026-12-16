#!/usr/bin/env python3
"""Check the wiki's colors: those of site/css/style.css, the palette diagrams
use (site/filters/tikz.lua) and the discs (site/filters/discs.lua), whose
techniques the Propose a scheme form must list. Target:
WCAG 2.2, level AA, and a palette anyone can tell apart, whatever their color
vision.

  make test-colors     (runs: python3 site/tests/test_colors.py; no build needed)

What each check means:

  contrast          Text must stand out from what is behind it. WCAG measures
                    this as a contrast ratio, from 1:1 (the same color) to 21:1
                    (black on white): at least 4.5:1 for text, 3:1 for what
                    identifies a control or a graphic (WCAG 1.4.3, 1.4.11).
                    CONTRAST lists every pair the site uses, each checked in
                    light and in dark mode.
  every color      Every color variable the CSS uses is in CONTRAST or
                    NOT_CHECKED, so a new color cannot skip the contrast check.
  palette           The five palette colors (blue, teal, brown, purple,
                    magenta) are the same in style.css and in tikz.lua, and each
                    is at least 5:1 against the page in both modes. Any two of
                    them, black included, look clearly different: at least
                    MIN_DELTA_E apart. ΔE measures how different two colors
                    look to people: about 2 is the smallest difference anyone
                    notices, 30 or more cannot be mistaken. It is checked with
                    normal vision and as the colors look with each kind of
                    color blindness (WCAG 1.4.1). Each dark value is what the
                    diagrams' dark-mode filter makes of the light one, so text
                    and diagrams show the same colors.
  dark filter       style.css still darkens diagrams with DARK_FILTER, which
                    the palette check assumes.
  disc techniques   Each technique in discs.lua has a label, its own pattern
                    (at most one is solid) and a CSS rule giving it a palette
                    color, so a disc reads in grayscale and to screen readers.
                    The Propose a scheme form (.github/ISSUE_TEMPLATE/
                    propose-scheme.yml) offers each one, as its label with a
                    capital first letter, and no other.

Then each check runs on a copy broken on purpose and must fail, which shows it
can catch the problem.

How to change a color:

  * A gray (--fg, --muted, --line, ...): change it in style.css and run
    `make test-colors`. A failure names the pair and the mode: make the
    color darker or lighter until it passes.
  * A palette color: change its light value in style.css and in its
    \\definecolor line in tikz.lua. Run `make test-colors`: the message gives
    the dark value to write in style.css. If the color is too close to
    another, the message names both and the kind of color vision: choose a
    color further from the other. Then look at the diagrams and the discs on
    `make preview`.
  * A new color variable: add it to CONTRAST, with what it is used for, or to
    NOT_CHECKED, with why it needs no contrast.

The formulas below are standard, and each cites its source. Their numbers are
copied from those sources: never edit them.

Python standard library only. Written from scratch for the wiki.
"""
import itertools
import math
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
CSS = SITE / "css" / "style.css"
TIKZ = SITE / "filters" / "tikz.lua"
DISCS = SITE / "filters" / "discs.lua"
FORM = SITE.parent / ".github" / "ISSUE_TEMPLATE" / "propose-scheme.yml"

PALETTE = ["blue", "teal", "brown", "purple", "magenta"]
MIN_PALETTE_CONTRAST = 5.0  # palette colors against the page; WCAG asks 4.5 for text
MIN_DELTA_E = 30  # any two palette colors, black included
# What style.css applies to diagrams in dark mode.
DARK_FILTER = "invert(0.9) hue-rotate(180deg)"

# A color: (r, g, b), each from 0 to 255, as in #rrggbb.
RGB = tuple[float, float, float]
# A 3 x 3 matrix acting on linear RGB.
Matrix = list[list[float]]
# The four files the checks read: style.css, tikz.lua, discs.lua and the form.
Texts = tuple[str, str, str, str]
Check = Callable[[str, str, str, str], list[str]]

# (foreground, background, minimum, where it is used). Checked in light and dark
# mode.
CONTRAST = [
    ("fg", "bg", 4.5, "body text"),
    ("fg", "panel", 4.5, "text in panels, the search box, buttons"),
    ("muted", "bg", 4.5, "breadcrumb, subtitles, dates, sidebar headings, footer"),
    ("muted", "panel", 4.5, "the search box's placeholder"),
    ("link", "bg", 4.5, "links"),
    ("link", "panel", 4.5, "links in the broken-scheme banner"),
    ("accent", "bg", 4.5, "the current page in the sidebar"),
    ("cite", "bg", 4.5, "citations"),
    ("cite", "panel", 4.5, "citations in the broken-scheme banner"),
    (
        "fg",
        "mark",
        4.5,
        "search highlights (in the text color, also in muted snippets)",
    ),
    ("accent", "bg", 3.0, "the keyboard focus outline"),
    ("accent", "panel", 3.0, "the focus outline on the search box"),
    ("muted", "panel", 3.0, "the search box's border"),
    ("fg", "bg", 3.0, "the ring around each disc"),
    ("magenta", "bg", 3.0, "discs: torsion points"),
    ("blue", "bg", 3.0, "discs: quaternion algebra"),
    ("teal", "bg", 3.0, "discs: group action"),
]
# Color variables used without a contrast requirement, and why.
NOT_CHECKED = {
    "line": "rules between sections and around results; they identify nothing "
    "(1.4.11 does not apply)",
    "bg": "the page itself: checked as the background of every pair",
    "panel": "a background: checked under every pair on it",
    "mark": "a background: checked under the text on it",
    "brown": "a palette color: checked by the palette check; used in diagrams",
    "purple": "a palette color: checked by the palette check; used in diagrams",
}

# --- color science ------------------------------------------------------------
# Colors are (r, g, b) with each from 0 to 255, as in #rrggbb.


def hex_rgb(h: str) -> tuple[int, int, int]:
    """'#0000ff' or '#00f' -> (0, 0, 255)."""
    h = h.lstrip("#").lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def to_linear(value: float) -> float:
    """A screen value (0-255) as light intensity (0-1): the sRGB curve,
    IEC 61966-2-1, as WCAG 2.2 uses it."""
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def from_linear(v: float) -> float:
    """The inverse of to_linear, clipped to what a screen can show."""
    v = min(max(v, 0.0), 1.0)
    return 255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def luminance(rgb: RGB) -> float:
    """WCAG 2.2's relative luminance: 0 for black, 1 for white."""
    r, g, b = (to_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: RGB, b: RGB) -> float:
    """WCAG 2.2's contrast ratio, from 1 (the same) to 21 (black and white)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def dark_filter(rgb: RGB) -> tuple[int, int, int]:
    """What CSS invert(0.9) then hue-rotate(180deg) make of a color: the matrices
    of the Filter Effects Module Level 1, applied in sRGB as browsers apply them."""
    c = [0.9 - 0.8 * x / 255 for x in rgb]  # invert(0.9)
    a = math.radians(180)
    co, si = math.cos(a), math.sin(a)
    m = [
        [
            0.213 + co * 0.787 - si * 0.213,
            0.715 - co * 0.715 - si * 0.715,
            0.072 - co * 0.072 + si * 0.928,
        ],
        [
            0.213 - co * 0.213 + si * 0.143,
            0.715 + co * 0.285 + si * 0.140,
            0.072 - co * 0.072 - si * 0.283,
        ],
        [
            0.213 - co * 0.213 - si * 0.787,
            0.715 - co * 0.715 + si * 0.715,
            0.072 + co * 0.928 + si * 0.072,
        ],
    ]
    r, g, b = (
        round(min(max(sum(m[i][j] * c[j] for j in range(3)), 0), 1) * 255)
        for i in range(3)
    )
    return r, g, b


# How colors look with each kind of color blindness, at full severity: the
# matrices of Machado, Oliveira and Fernandes, "A Physiologically-based Model
# for Simulation of Color Vision Deficiency" (IEEE TVCG, 2009), on linear RGB.
VISION: dict[str, Matrix | None] = {
    "normal vision": None,
    "protanopia (red-blind)": [
        [0.152286, 1.052583, -0.204868],
        [0.114503, 0.786281, 0.099216],
        [-0.003882, -0.048116, 1.051998],
    ],
    "deuteranopia (green-blind)": [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ],
    "tritanopia (blue-blind)": [
        [1.255528, -0.076749, -0.178779],
        [-0.078411, 0.930809, 0.147602],
        [0.004733, 0.691367, 0.303900],
    ],
}


def simulate(rgb: RGB, m: Matrix | None) -> RGB:
    """The color as someone with the vision of matrix m sees it."""
    if m is None:
        return rgb
    lin = [to_linear(c) for c in rgb]
    r, g, b = (from_linear(sum(m[i][j] * lin[j] for j in range(3))) for i in range(3))
    return r, g, b


def lab(rgb: RGB) -> RGB:
    """CIE 1976 L*a*b*, a space in which distance follows how different colors
    look: sRGB to XYZ by IEC 61966-2-1, white point D65."""
    r, g, b = (to_linear(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    return (116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z)))


def delta_e(a: RGB, b: RGB, m: Matrix | None) -> float:
    """How different a and b look with the vision of matrix m: CIE 1976 ΔE, the
    distance between them in L*a*b*."""
    return math.dist(lab(simulate(a, m)), lab(simulate(b, m)))


# --- reading the colors ---------------------------------------------------------


def css_vars(css: str) -> dict[str, str]:
    """{name: value} from the :root block."""
    block = re.search(r":root\s*\{(.*?)\n\}", css, re.S)
    if not block:
        raise ValueError("style.css has no :root block")
    root = re.sub(r"/\*.*?\*/", "", block.group(1), flags=re.S)
    return {
        m.group(1): m.group(2).strip()
        for m in re.finditer(r"--([\w-]+)\s*:\s*([^;]+);", root)
    }


def resolve(
    name: str, mode: str, variables: dict[str, str], seen: tuple[str, ...] = ()
) -> RGB:
    """The color of --name in mode ("light" or "dark"), as (r, g, b)."""
    if name in seen:
        raise ValueError(f"--{name} refers to itself")
    return color(variables[name], mode, variables, seen + (name,))


def color(
    value: str, mode: str, variables: dict[str, str], seen: tuple[str, ...] = ()
) -> RGB:
    """A CSS color value as (r, g, b): #hex, var(--x), light-dark(a, b),
    color-mix(in srgb, a p%, b)."""
    value = value.strip()
    m = re.fullmatch(r"light-dark\((.*),(.*)\)", value)
    if m:
        return color(m.group(1 if mode == "light" else 2), mode, variables, seen)
    m = re.fullmatch(r"var\(--([\w-]+)\)", value)
    if m:
        return resolve(m.group(1), mode, variables, seen)
    m = re.fullmatch(r"color-mix\(in srgb,\s*(.+?)\s+([\d.]+)%,\s*(.+)\)", value)
    if m:
        a, b = color(m.group(1), mode, variables, seen), color(
            m.group(3), mode, variables, seen
        )
        p = float(m.group(2)) / 100
        r, g, bl = (round(p * x + (1 - p) * y) for x, y in zip(a, b))
        return r, g, bl
    if re.fullmatch(r"#[0-9a-fA-F]{3,6}", value):
        return hex_rgb(value)
    raise ValueError(f"cannot read the color {value!r}")


def used_vars(css: str) -> set[str]:
    """Variables used in color declarations outside :root, and what those refer
    to."""
    rest = re.sub(r":root\s*\{.*?\n\}", "", css, count=1, flags=re.S)
    rest = re.sub(r"/\*.*?\*/", "", rest, flags=re.S)
    found: set[str] = set()
    for prop, value in re.findall(r"([\w-]+)\s*:\s*([^;{}]+)", rest):
        if any(
            k in prop
            for k in (
                "color",
                "background",
                "border",
                "outline",
                "fill",
                "stroke",
                "shadow",
            )
        ):
            found |= set(re.findall(r"var\(--([\w-]+)\)", value))
    variables = css_vars(css)
    for name in list(found):
        found |= set(re.findall(r"var\(--([\w-]+)\)", variables.get(name, "")))
    return found


def lua_palette(lua: str) -> dict[str, str]:
    """The palette tikz.lua's preamble defines: {name: "#rrggbb"}."""
    return {
        name: "#" + hexv.lower()
        for name, hexv in re.findall(
            r"\\definecolor\{(\w+)\}\{HTML\}\{([0-9A-Fa-f]{6})\}", lua
        )
    }


def as_hex(rgb: RGB) -> str:
    return "#%02x%02x%02x" % tuple(round(c) for c in rgb)


# --- the checks: each takes the four Texts and returns problems -----------------


def check_contrast(css: str, lua: str, discs: str, form: str) -> list[str]:
    v = css_vars(css)
    problems = []
    for fg, bg, minimum, what in CONTRAST:
        for mode in ("light", "dark"):
            try:
                ratio = contrast(resolve(fg, mode, v), resolve(bg, mode, v))
            except (KeyError, ValueError) as e:
                problems.append(f"{what}: --{fg} on --{bg}: {e}")
                break
            if ratio < minimum - 1e-9:
                problems.append(
                    f"{what}: --{fg} on --{bg} is {ratio:.2f}:1 in {mode} mode; at "
                    f"least {minimum}:1 needed. Make one of them darker or lighter "
                    "in style.css"
                )
    return problems


def check_every_color(css: str, lua: str, discs: str, form: str) -> list[str]:
    listed = {n for fg, bg, _, _ in CONTRAST for n in (fg, bg)} | set(NOT_CHECKED)
    missing = sorted(used_vars(css) - listed - {"sans", "math"})
    return [
        f"--{n} is used as a color but is in neither CONTRAST nor NOT_CHECKED: add "
        "it to one of them in site/tests/test_colors.py"
        for n in missing
    ]


def check_palette(css: str, lua: str, discs: str, form: str) -> list[str]:
    v = css_vars(css)
    problems = []
    tex = lua_palette(lua)
    if sorted(tex) != sorted(PALETTE):
        problems.append(
            f"filters/tikz.lua's preamble defines {sorted(tex)}, not {sorted(PALETTE)}"
        )
    colors: dict[str, RGB] = {}
    for name in PALETTE:
        if name not in v:
            problems.append(f"--{name} is missing from style.css")
            continue
        light, dark = resolve(name, "light", v), resolve(name, "dark", v)
        colors[name] = light
        if name in tex and hex_rgb(tex[name]) != light:
            problems.append(
                f"--{name} is {as_hex(light)} in style.css but {tex[name]} in "
                "filters/tikz.lua: write the same color in both"
            )
        want = dark_filter(light)
        if any(abs(a - b) > 1 for a, b in zip(dark, want)):
            problems.append(
                f"--{name}'s dark value should be {as_hex(want)}, what the diagrams' "
                "dark-mode filter makes of its light value: write it in style.css"
            )
        for mode, c in (("light", light), ("dark", dark)):
            r = contrast(c, resolve("bg", mode, v))
            if r < MIN_PALETTE_CONTRAST:
                problems.append(
                    f"--{name} is {r:.2f}:1 against the page in {mode} mode; at least "
                    f"{MIN_PALETTE_CONTRAST}:1 needed: choose a darker light value"
                )
    colors["black"] = (0, 0, 0)
    for (na, a), (nb, b) in itertools.combinations(colors.items(), 2):
        for vision, m in VISION.items():
            d = delta_e(a, b, m)
            if d < MIN_DELTA_E:
                problems.append(
                    f"{na} and {nb} look too alike with {vision}: ΔE {d:.0f}, at least "
                    f"{MIN_DELTA_E} needed. Choose a color further from the other"
                )
    return problems


def check_dark_filter(css: str, lua: str, discs: str, form: str) -> list[str]:
    found = re.findall(r"\.tikz-diagram svg\s*\{\s*filter:\s*([^;]+);", css)
    if len(found) != 2 or any(f.strip() != DARK_FILTER for f in found):
        return [
            f"the diagrams' dark-mode filter is not {DARK_FILTER} (found {found}): the "
            "palette's dark values and this test assume it"
        ]
    return []


def form_techniques(form: str) -> list[str]:
    """The options of the Propose a scheme form's techniques checkboxes."""
    m = re.search(r"id: techniques\n(.*?)(?=\n  - type:|\Z)", form, re.S)
    return re.findall(r"- label: (.+)", m.group(1)) if m else []


def check_disc_techniques(css: str, lua: str, discs: str, form: str) -> list[str]:
    problems = []
    rows: list[tuple[str, str, str, str]] = re.findall(
        r'\{\s*key\s*=\s*"([a-z-]+)",\s*label\s*=\s*"([^"]*)",'
        r'\s*class\s*=\s*"([\w-]+)",'
        r'\s*pattern\s*=\s*(nil|"[\w-]+")\s*\}',
        discs,
    )
    if not rows:
        return ["no techniques found in filters/discs.lua"]
    solid = [k for k, _, _, p in rows if p == "nil"]
    if len(solid) > 1:
        problems.append(
            f"more than one technique is solid ({', '.join(solid)}): each needs its "
            "own pattern"
        )
    patterns = [p for *_, p in rows if p != "nil"]
    if len(set(patterns)) != len(patterns):
        problems.append("two techniques share a pattern")
    for key, label, cls, pattern in rows:
        if not label.strip():
            problems.append(f"technique {key} has no label")
        m = re.search(rf"\.{re.escape(cls)}\s*\{{\s*fill:\s*var\(--([\w-]+)\)", css)
        if not m:
            problems.append(
                f"technique {key}: no CSS rule .{cls} {{ fill: var(--...) }}"
            )
        elif m.group(1) not in PALETTE:
            problems.append(
                f"technique {key}: .{cls} uses --{m.group(1)}, not a palette color"
            )
        if pattern != "nil" and f'["{pattern[1:-1]}"]' not in discs:
            problems.append(
                f"technique {key}: its pattern {pattern} is not defined in PATTERNS"
            )
    wanted = [label[:1].upper() + label[1:] for _, label, _, _ in rows]
    offered = form_techniques(form)
    if offered != wanted:
        problems.append(
            f"the Propose a scheme form offers the techniques {offered}, not those of "
            f"discs.lua, {wanted}: edit its techniques checkboxes"
        )
    return problems


CHECKS: list[tuple[str, Check]] = [
    ("contrast", check_contrast),
    ("every color", check_every_color),
    ("palette", check_palette),
    ("dark filter", check_dark_filter),
    ("disc techniques", check_disc_techniques),
]

# --- broken copies ---------------------------------------------------------------


Change = Callable[[str, str, str, str], Texts]


def broken_cases() -> list[tuple[str, str, Change, str]]:
    """(check, label, change, part of the expected message): each change breaks
    one file's text."""

    def css_sub(old: str, new: str) -> Change:
        return lambda css, lua, discs, form: (sub(css, old, new), lua, discs, form)

    def lua_sub(old: str, new: str) -> Change:
        return lambda css, lua, discs, form: (css, sub(lua, old, new), discs, form)

    def both(old_css: str, new_css: str, old_lua: str, new_lua: str) -> Change:
        return lambda css, lua, discs, form: (
            sub(css, old_css, new_css),
            sub(lua, old_lua, new_lua),
            discs,
            form,
        )

    def discs_sub(old: str, new: str) -> Change:
        return lambda css, lua, discs, form: (css, lua, sub(discs, old, new), form)

    def form_sub(old: str, new: str) -> Change:
        return lambda css, lua, discs, form: (css, lua, discs, sub(form, old, new))

    return [
        (
            "contrast",
            "pale muted text",
            css_sub("--muted: light-dark(#5b6770,", "--muted: light-dark(#a0a8b0,"),
            "is ",
        ),
        (
            "contrast",
            "pale search border",
            css_sub(
                "--muted: light-dark(#5b6770, #9aa5ad)",
                "--muted: light-dark(#5b6770, #3a434a)",
            ),
            "dark mode",
        ),
        (
            "every color",
            "new color",
            css_sub("button:hover {", ".x { color: var(--new); }\nbutton:hover {"),
            "--new is used as a color",
        ),
        (
            "palette",
            "tikz differs",
            lua_sub(
                r"\definecolor{teal}{HTML}{007E5E}", r"\definecolor{teal}{HTML}{008080}"
            ),
            "in filters/tikz.lua",
        ),
        (
            "palette",
            "wrong dark value",
            css_sub(
                "--teal: light-dark(#007e5e, #4baf96)",
                "--teal: light-dark(#007e5e, #56d364)",
            ),
            "dark value should be",
        ),
        (
            "palette",
            "low contrast",
            both(
                "--teal: light-dark(#007e5e, #4baf96)",
                "--teal: light-dark(#40b090, #4baf96)",
                r"\definecolor{teal}{HTML}{007E5E}",
                r"\definecolor{teal}{HTML}{40B090}",
            ),
            "against the page",
        ),
        (
            "palette",
            "color-blind clash",
            both(
                "--purple: light-dark(#584072, #b8a4cc)",
                "--purple: light-dark(#1010f0, #cbcbfe)",
                r"\definecolor{purple}{HTML}{584072}",
                r"\definecolor{purple}{HTML}{1010F0}",
            ),
            "ΔE",
        ),
        (
            "dark filter",
            "filter changed",
            css_sub("invert(0.9) hue-rotate(180deg)", "invert(1)"),
            "dark-mode filter",
        ),
        (
            "disc techniques",
            "no CSS rule",
            css_sub(".disc-group-action {\n  fill: var(--teal);\n}", ""),
            "no CSS rule .disc-group-action",
        ),
        (
            "disc techniques",
            "two solid",
            discs_sub('pattern = "disc-dots" }', "pattern = nil }"),
            "more than one technique is solid",
        ),
        (
            "disc techniques",
            "not palette",
            css_sub(
                ".disc-group-action {\n  fill: var(--teal);\n}",
                ".disc-group-action {\n  fill: var(--line);\n}",
            ),
            "not a palette color",
        ),
        (
            "disc techniques",
            "form lacks one",
            form_sub("        - label: Group action\n", ""),
            "the Propose a scheme form offers",
        ),
        (
            "disc techniques",
            "new technique",
            discs_sub(
                '  { key = "group-action",',
                '  { key = "isogeny", label = "isogeny", '
                'class = "disc-group-action", pattern = "disc-dots" },\n'
                '  { key = "group-action",',
            ),
            "the Propose a scheme form offers",
        ),
    ]


def sub(text: str, old: str, new: str) -> str:
    assert (
        old in text
    ), f"test_colors: the broken case no longer applies, update it: {old!r}"
    return text.replace(old, new, 1)


def main() -> None:
    css, lua, discs, form = (
        f.read_text(encoding="utf-8") for f in (CSS, TIKZ, DISCS, FORM)
    )
    failures = 0

    def report(ok: bool, label: str, details: Iterable[str] = ()) -> None:
        nonlocal failures
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for d in list(details)[:15]:
            print(f"        {d}")

    for label, check in CHECKS:
        problems = check(css, lua, discs, form)
        report(not problems, f"{label}: the site's colors pass", problems)
    checks = dict(CHECKS)
    for key, label, change, expected in broken_cases():
        found = checks[key](*change(css, lua, discs, form))
        hit = any(expected in p for p in found)
        report(
            hit,
            f"broken: {key}, {label}",
            [] if hit else [f"expected {expected!r}; found:"] + found[:5],
        )

    if failures:
        sys.exit(f"{failures} color test(s) failed.")
    print("all color tests passed")


if __name__ == "__main__":
    main()
