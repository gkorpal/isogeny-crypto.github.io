#!/usr/bin/env python3
"""Accessibility checks of the built site (docs/, or the folder given) and of
its colours. Target: WCAG 2.2, level AA (MAINTAINING.md, step 4).

  make test-accessibility   (runs: python3 site/tests/test_accessibility.py docs, after make build)

Each page must pass:

  alt text       each diagram is role="img" with a label that is not TODO, each
                 <img> has alt, and any other <svg> is labelled or hidden (1.1.1)
  discs          each disc is labelled with its ingredients (1.1.1, 1.4.1)
  headings       one <h1>, first; no level skipped going down; none empty (1.3.1)
  landmarks      the page has a language and a title unique on the site; one
                 <main>, which the skip link targets; each <nav> and <aside>
                 has its own label (1.3.1, 2.4.1, 2.4.2, 3.1.1)
  names          every link, button and input has a name (2.4.4, 4.1.2)
  link text      no link says only "here", "click here", "link", "more" (2.4.4)
  tables         each table has header cells (1.3.1)
  search status  the search box's result count is in a role="status" element (4.1.3)

And the colours in site/css/style.css:

  contrast       each pair in CONTRAST, in light and dark mode: 4.5:1 for text,
                 3:1 for what identifies a control or a graphic (1.4.3, 1.4.11)
  every colour   each colour variable the CSS uses is in CONTRAST or NOT_CHECKED,
                 so a new colour cannot skip the check
  palette        the five palette colours are those of filters/tikz.lua; each
                 dark value is what the diagrams' dark-mode filter makes of the
                 light one; each is at least 5:1 against the page in both modes;
                 every pair, black included, is at least MIN_DELTA_E apart with
                 normal vision and with simulated protanopia, deuteranopia and
                 tritanopia (1.4.1, and the maintainers' colour-blind target)
  dark filter    the CSS still darkens diagrams with the filter assumed here
  diagram colours each colour in a built diagram is black, white, a palette
                 colour or a light tint of one
  disc ingredients each ingredient in filters/discs.lua has a label, a pattern
                 or solid fill (at most one solid), and a CSS rule giving it a
                 palette colour

Then each check runs on a copy broken on purpose and must fail, which shows it
can catch the problem. What only a person can check (keyboard use, screen
readers, zoom, target sizes) is in MAINTAINING.md's manual checklist.

Colour science: WCAG 2 relative luminance and contrast; CIE 1976 L*a*b* (D65)
and its ΔE; colour-blindness simulation by the matrices of Machado, Oliveira
and Fernandes (2009) at full severity, applied in linear RGB. The dark-mode
filter is computed as the Filter Effects specification defines invert() and
hue-rotate(), in sRGB as browsers apply filter functions.

Python standard library only. Written from scratch for the wiki.
"""
import copy
import itertools
import math
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SITE = TESTS.parent
sys.path.insert(0, str(SITE))
from build import ROOT  # noqa: E402

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs"
CSS = SITE / "css" / "style.css"
TIKZ = SITE / "filters" / "tikz.lua"
DISCS = SITE / "filters" / "discs.lua"

PALETTE = ["blue", "teal", "brown", "purple", "magenta"]
MIN_PALETTE_CONTRAST = 5.0
MIN_DELTA_E = 30
DARK_FILTER = "invert(0.9) hue-rotate(180deg)"

# (foreground, background, minimum, where it is used). Checked in light and dark mode.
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
    ("fg", "mark", 4.5, "search highlights (in the text colour, also in muted snippets)"),
    ("accent", "bg", 3.0, "the keyboard focus outline"),
    ("accent", "panel", 3.0, "the focus outline on the search box"),
    ("muted", "panel", 3.0, "the search box's border"),
    ("fg", "bg", 3.0, "the ring around each disc"),
    ("magenta", "bg", 3.0, "discs: torsion points"),
    ("blue", "bg", 3.0, "discs: quaternion algebra"),
    ("teal", "bg", 3.0, "discs: group action"),
]
# Colour variables used without a contrast requirement, and why.
NOT_CHECKED = {
    "line": "rules between sections and around results; they identify nothing (1.4.11 does not apply)",
    "bg": "the page itself: checked as the background of every pair",
    "panel": "a background: checked under every pair on it",
    "mark": "a background: checked under the text on it",
    "brown": "a palette colour: checked by the palette check; used in diagrams",
    "purple": "a palette colour: checked by the palette check; used in diagrams",
}
GENERIC_LINK_TEXT = {"here", "click here", "link", "this link", "more", "read more", "this"}

# --- colour science ------------------------------------------------------------


def hex_rgb(h):
    h = h.lstrip("#").lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def to_linear(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def from_linear(v):
    v = min(max(v, 0.0), 1.0)
    return 255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def luminance(rgb):
    r, g, b = (to_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def dark_filter(rgb):
    """CSS invert(0.9) then hue-rotate(180deg), as the Filter Effects spec defines them, in sRGB."""
    c = [0.9 - 0.8 * x / 255 for x in rgb]
    a = math.radians(180)
    co, si = math.cos(a), math.sin(a)
    m = [[0.213 + co * 0.787 - si * 0.213, 0.715 - co * 0.715 - si * 0.715, 0.072 - co * 0.072 + si * 0.928],
         [0.213 - co * 0.213 + si * 0.143, 0.715 + co * 0.285 + si * 0.140, 0.072 - co * 0.072 - si * 0.283],
         [0.213 - co * 0.213 - si * 0.787, 0.715 - co * 0.715 + si * 0.715, 0.072 + co * 0.928 + si * 0.072]]
    return tuple(round(min(max(sum(m[i][j] * c[j] for j in range(3)), 0), 1) * 255) for i in range(3))


# Machado, Oliveira and Fernandes (2009), severity 1.0, on linear RGB.
VISION = {
    "normal vision": None,
    "protanopia": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216],
                   [-0.003882, -0.048116, 1.051998]],
    "deuteranopia": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413],
                     [-0.011820, 0.042940, 0.968881]],
    "tritanopia": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602],
                   [0.004733, 0.691367, 0.303900]],
}


def simulate(rgb, m):
    if m is None:
        return rgb
    lin = [to_linear(c) for c in rgb]
    return tuple(from_linear(sum(m[i][j] * lin[j] for j in range(3))) for i in range(3))


def lab(rgb):
    r, g, b = (to_linear(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116  # noqa: E731
    return (116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z)))


def delta_e(a, b, m):
    return math.dist(lab(simulate(a, m)), lab(simulate(b, m)))


# --- the CSS colours -----------------------------------------------------------


def css_vars(css):
    """{name: value} from the :root block."""
    root = re.search(r":root\s*\{(.*?)\n\}", css, re.S).group(1)
    root = re.sub(r"/\*.*?\*/", "", root, flags=re.S)
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"--([\w-]+)\s*:\s*([^;]+);", root)}


def resolve(name, mode, variables, seen=()):
    """The colour of --name in mode ("light" or "dark"), as (r, g, b)."""
    if name in seen:
        raise ValueError(f"--{name} refers to itself")
    value = variables[name]
    return colour(value, mode, variables, seen + (name,))


def colour(value, mode, variables, seen=()):
    value = value.strip()
    m = re.fullmatch(r"light-dark\((.*),(.*)\)", value)
    if m:
        return colour(m.group(1 if mode == "light" else 2), mode, variables, seen)
    m = re.fullmatch(r"var\(--([\w-]+)\)", value)
    if m:
        return resolve(m.group(1), mode, variables, seen)
    m = re.fullmatch(r"color-mix\(in srgb,\s*(.+?)\s+([\d.]+)%,\s*(.+)\)", value)
    if m:
        a, b = colour(m.group(1), mode, variables, seen), colour(m.group(3), mode, variables, seen)
        p = float(m.group(2)) / 100
        return tuple(round(p * x + (1 - p) * y) for x, y in zip(a, b))
    if re.fullmatch(r"#[0-9a-fA-F]{3,6}", value):
        return hex_rgb(value)
    raise ValueError(f"cannot read the colour {value!r}")


def used_vars(css):
    """Variables used in colour declarations outside :root."""
    rest = re.sub(r":root\s*\{.*?\n\}", "", css, count=1, flags=re.S)
    rest = re.sub(r"/\*.*?\*/", "", rest, flags=re.S)
    found = set()
    for prop, value in re.findall(r"([\w-]+)\s*:\s*([^;{}]+)", rest):
        if any(k in prop for k in ("color", "background", "border", "outline", "fill", "stroke", "shadow")):
            found |= set(re.findall(r"var\(--([\w-]+)\)", value))
    variables = css_vars(css)
    for name in list(found):   # and what those refer to
        found |= set(re.findall(r"var\(--([\w-]+)\)", variables.get(name, "")))
    return found


def lua_palette(lua):
    return {name: "#" + hexv for name, hexv in re.findall(r'\{\s*"(\w+)",\s*"([0-9a-f]{6})"\s*\}', lua)}


# --- the colour checks: each takes (css, tikz.lua, discs.lua) and returns problems


def check_contrast(css, lua, discs):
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
                problems.append(f"{what}: --{fg} on --{bg} is {ratio:.2f}:1 in {mode} mode; at least {minimum}:1 needed")
    return problems


def check_every_colour(css, lua, discs):
    listed = {n for fg, bg, _, _ in CONTRAST for n in (fg, bg)} | set(NOT_CHECKED)
    missing = sorted(used_vars(css) - listed - {"sans", "math"})
    return [f"--{n} is used as a colour but is in neither CONTRAST nor NOT_CHECKED" for n in missing]


def check_palette(css, lua, discs):
    v = css_vars(css)
    problems = []
    tex = lua_palette(lua)
    if sorted(tex) != sorted(PALETTE):
        problems.append(f"filters/tikz.lua's PALETTE has {sorted(tex)}, not {sorted(PALETTE)}")
    colours = {}
    for name in PALETTE:
        if name not in v:
            problems.append(f"--{name} is missing from style.css")
            continue
        light, dark = resolve(name, "light", v), resolve(name, "dark", v)
        colours[name] = light
        if name in tex and hex_rgb(tex[name]) != light:
            problems.append(f"--{name} is {light} in style.css but {tex[name]} in filters/tikz.lua")
        want = dark_filter(light)
        if any(abs(a - b) > 1 for a, b in zip(dark, want)):
            problems.append(f"--{name}'s dark value should be #{'%02x%02x%02x' % want}, what the diagrams' "
                            f"dark-mode filter makes of its light value")
        for mode, c in (("light", light), ("dark", dark)):
            r = contrast(c, resolve("bg", mode, v))
            if r < MIN_PALETTE_CONTRAST:
                problems.append(f"--{name} is {r:.2f}:1 against the page in {mode} mode; "
                                f"at least {MIN_PALETTE_CONTRAST}:1 needed")
    colours["black"] = (0, 0, 0)
    for (na, a), (nb, b) in itertools.combinations(colours.items(), 2):
        for vision, m in VISION.items():
            d = delta_e(a, b, m)
            if d < MIN_DELTA_E:
                problems.append(f"{na} and {nb} are only ΔE {d:.0f} apart with {vision}; "
                                f"at least {MIN_DELTA_E} needed")
    return problems


def check_dark_filter(css, lua, discs):
    found = re.findall(r"\.tikz-diagram svg\s*\{\s*filter:\s*([^;]+);", css)
    if len(found) != 2 or any(f.strip() != DARK_FILTER for f in found):
        return [f"the diagrams' dark-mode filter is not {DARK_FILTER} (found {found}): the palette's dark "
                f"values and this test assume it"]
    return []


def check_disc_ingredients(css, lua, discs):
    problems = []
    rows = re.findall(r'\{\s*key\s*=\s*"(\w)",\s*label\s*=\s*"([^"]*)",\s*class\s*=\s*"([\w-]+)",'
                      r'\s*pattern\s*=\s*(nil|"[\w-]+")\s*\}', discs)
    if not rows:
        return ["no ingredients found in filters/discs.lua"]
    solid = [k for k, _, _, p in rows if p == "nil"]
    if len(solid) > 1:
        problems.append(f"more than one ingredient is solid ({', '.join(solid)}): each needs its own pattern")
    patterns = [p for *_, p in rows if p != "nil"]
    if len(set(patterns)) != len(patterns):
        problems.append("two ingredients share a pattern")
    for key, label, cls, pattern in rows:
        if not label.strip():
            problems.append(f"ingredient {key} has no label")
        m = re.search(rf"\.{re.escape(cls)}\s*\{{\s*fill:\s*var\(--([\w-]+)\)", css)
        if not m:
            problems.append(f"ingredient {key}: no CSS rule .{cls} {{ fill: var(--...) }}")
        elif m.group(1) not in PALETTE:
            problems.append(f"ingredient {key}: .{cls} uses --{m.group(1)}, not a palette colour")
        if pattern != "nil" and f'["{pattern[1:-1]}"]' not in discs:
            problems.append(f"ingredient {key}: its pattern {pattern} is not defined in PATTERNS")
    return problems


COLOUR_CHECKS = [("contrast", check_contrast), ("every colour", check_every_colour),
                 ("palette", check_palette), ("dark filter", check_dark_filter),
                 ("disc ingredients", check_disc_ingredients)]

# --- the page checks -----------------------------------------------------------


class Page(HTMLParser):
    """What the checks need from one page."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self.headings = []        # (level, text)
        self.mains = []           # ids
        self.landmarks = []       # (tag, aria-label)
        self.skip = None
        self.links = []           # (href, name)
        self.buttons = []         # names
        self.inputs = []          # labels
        self.svgs = []            # problems found while reading svgs
        self.discs = []           # aria-labels
        self.figures = []         # (role, aria-label)
        self.imgs = []            # alt
        self.tables = []          # number of th
        self.status = False
        self.stack = []           # (tag, attrs)
        self.open = []            # [kind, text] collecting a name
        self.in_title = False
        self.feed(text)

    def inside(self, test):
        return any(test(t, a) for t, a in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "title":
            self.in_title = True
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.open.append([tag, ""])
        if tag == "main":
            self.mains.append(a.get("id"))
        if tag in ("nav", "aside"):
            self.landmarks.append((tag, a.get("aria-label")))
        if tag == "a":
            if "skip" in (a.get("class") or "").split() and self.skip is None:
                self.skip = a.get("href")
            self.open.append(["a", a.get("aria-label") or "", a.get("href")])
        if tag == "button":
            self.open.append(["button", a.get("aria-label") or ""])
        if tag == "input":
            self.inputs.append(a.get("aria-label") or a.get("title"))
        if tag == "img":
            self.imgs.append(a.get("alt"))
            for item in self.open:
                item[1] += a.get("alt") or ""
        if tag == "figure" and "tikz-diagram" in (a.get("class") or ""):
            self.figures.append((a.get("role"), a.get("aria-label")))
        if tag == "svg":
            classes = (a.get("class") or "").split()
            if "scheme-disc" in classes:
                self.discs.append(a.get("aria-label"))
            hidden = a.get("aria-hidden") == "true"
            labelled = a.get("role") == "img" and (a.get("aria-label") or "").strip()
            in_img = self.inside(lambda t, x: x.get("role") == "img")
            if not (hidden or labelled or in_img):
                self.svgs.append(f"an <svg> (line {self.getpos()[0]}) is neither labelled nor hidden")
            if labelled:
                for item in self.open:
                    item[1] += a.get("aria-label")
        if tag == "table":
            self.tables.append(0)
        if tag == "th" and self.tables:
            self.tables[-1] += 1
        if a.get("role") == "status" and a.get("id") == "search-status":
            self.status = True
        if tag not in ("meta", "link", "input", "img", "br", "hr", "col", "path", "circle", "rect", "use"):
            self.stack.append((tag, a))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.open and self.open[-1][0] == tag:
            item = self.open.pop()
            name = " ".join(item[1].split())
            if tag == "a":
                self.links.append((item[2], name))
            elif tag == "button":
                self.buttons.append(name)
            else:
                self.headings.append((int(tag[1]), name))
            for outer in self.open:
                outer[1] += " " + name
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        hidden = self.inside(lambda t, a: a.get("aria-hidden") == "true" or t == "annotation")
        if not hidden:
            for item in self.open:
                item[1] += data


def check_alt(page):
    problems = list(page.svgs)
    for i, (role, label) in enumerate(page.figures, 1):
        if role != "img" or not (label or "").strip():
            problems.append(f"diagram {i} has no text alternative (role=\"img\" and an aria-label)")
        elif re.match(r"\s*TODO\b", label):
            problems.append(f"diagram {i}'s text alternative is still TODO")
    problems += [f"an <img> has no alt" for alt in page.imgs if alt is None]
    return problems


def check_discs(page, labels):
    problems = []
    for i, label in enumerate(page.discs, 1):
        parts = [p.strip() for p in (label or "").split(",") if p.strip()]
        names = [re.sub(r"\s+[\d.]+%$", "", p) for p in parts]
        if not parts or any(n not in labels for n in names):
            problems.append(f"disc {i} is not labelled with its ingredients ({label!r})")
    return problems


def check_headings(page):
    h = page.headings
    if not h:
        return ["the page has no headings"]
    problems = []
    if h[0][0] != 1:
        problems.append(f"the first heading is <h{h[0][0]}>, not <h1>")
    if sum(1 for level, _ in h if level == 1) != 1:
        problems.append("the page does not have exactly one <h1>")
    for (a, ta), (b, tb) in zip(h, h[1:]):
        if b > a + 1:
            problems.append(f"<h{b}> {tb!r} follows <h{a}> {ta!r}: a level is skipped")
    problems += [f"an empty <h{level}>" for level, text in h if not text]
    return problems


def check_landmarks(page, titles):
    problems = []
    if not (page.lang or "").strip():
        problems.append("<html> has no lang")
    title = " ".join(page.title.split())
    if not title:
        problems.append("the page has no <title>")
    elif titles.count(title) > 1:
        problems.append(f"the title {title!r} is used by another page too")
    if len(page.mains) != 1 or not page.mains[0]:
        problems.append("the page does not have exactly one <main> with an id")
    elif page.skip != f"#{page.mains[0]}":
        problems.append(f"the skip link points at {page.skip!r}, not #{page.mains[0]}")
    labels = [label for _, label in page.landmarks]
    for tag, label in page.landmarks:
        if not (label or "").strip():
            problems.append(f"a <{tag}> has no aria-label")
    dup = sorted({l for l in labels if l and labels.count(l) > 1})
    if dup:
        problems.append(f"landmarks share a label: {dup}")
    return problems


def check_names(page):
    problems = [f"a link to {href} has no name" for href, name in page.links if not name]
    problems += ["a button has no name" for name in page.buttons if not name]
    problems += ["an input has no label" for label in page.inputs if not (label or "").strip()]
    return problems


def check_link_text(page):
    return [f"a link to {href} says only {name!r}" for href, name in page.links
            if name.lower().strip(" .") in GENERIC_LINK_TEXT]


def check_tables(page):
    return [f"table {i} has no header cells" for i, n in enumerate(page.tables, 1) if n == 0]


def check_status(page):
    return [] if page.status else ['the search status (id="search-status", role="status") is missing']


def disc_labels(discs):
    return {label for label in re.findall(r'label\s*=\s*"([^"]*)"', discs)}


def check_diagram_colours(pages, lua):
    allowed = {hex_rgb(h) for h in lua_palette(lua).values()} | {(0, 0, 0), (255, 255, 255)}
    def ok(c):
        if c in allowed:
            return True
        return any(all(abs(c[i] - (255 - (255 - base[i]) * p / 100)) <= 1.01 for i in range(3))
                   for base in allowed for p in range(0, 21))
    problems = []
    for name, text in sorted(pages.items()):
        for fig in re.findall(r'<figure class="tikz-diagram".*?</figure>', text, re.S):
            for h in sorted(set(re.findall(r"(?:fill|stroke)=['\"](#[0-9a-fA-F]{3,6})['\"]", fig))):
                if not ok(hex_rgb(h)):
                    problems.append(f"{name}: a diagram uses {h}, not a palette colour or a light tint of one")
    return problems


def check_pages(pages, discs, lua):
    parsed = {name: Page(text) for name, text in pages.items()}
    titles = [" ".join(p.title.split()) for p in parsed.values()]
    labels = disc_labels(discs)
    results = {k: [] for k in ("alt text", "discs", "headings", "landmarks", "names", "link text",
                               "tables", "search status", "diagram colours")}
    for name, page in sorted(parsed.items()):
        for key, problems in (("alt text", check_alt(page)), ("discs", check_discs(page, labels)),
                              ("headings", check_headings(page)), ("landmarks", check_landmarks(page, titles)),
                              ("names", check_names(page)), ("link text", check_link_text(page)),
                              ("tables", check_tables(page)), ("search status", check_status(page))):
            results[key] += [f"{name}: {p}" for p in problems]
    results["diagram colours"] = check_diagram_colours(pages, lua)
    return results


# --- broken copies -------------------------------------------------------------


def edit(pages, name, old, new):
    assert old in pages[name], f"{old!r} not in {name}"
    return {**pages, name: pages[name].replace(old, new, 1)}


def first_with(pages, needle):
    return next(n for n, t in sorted(pages.items()) if needle in t)


def in_main(pages, snippet, name="index.html"):
    return edit(pages, name, "</main>", snippet + "</main>")


def page_breaks(pages):
    diagram = first_with(pages, 'class="tikz-diagram"')
    scheme = first_with(pages, "<h2 data-number=")
    other = next(n for n in sorted(pages) if n not in ("index.html", scheme))
    title = re.search(r"<title>(.*?)</title>", pages["index.html"]).group(1)
    return [
        ("alt text", "diagram", lambda p: edit(p, diagram, 'role="img" aria-label="', 'data-x="'),
         "has no text alternative"),
        ("alt text", "diagram TODO", lambda p: edit(p, diagram, 'class="tikz-diagram" role="img" aria-label="',
                                                    'class="tikz-diagram" role="img" aria-label="TODO '),
         "still TODO"),
        ("alt text", "unlabelled svg", lambda p: in_main(p, "<svg><path d='M0 0'/></svg>"),
         "neither labelled nor hidden"),
        ("alt text", "img", lambda p: in_main(p, '<img src="x.png">'), "has no alt"),
        ("discs", "disc", lambda p: edit(p, "index.html", 'class="scheme-disc" viewBox="0 0 20 20" role="img" '
                                         'aria-label="', 'class="scheme-disc" viewBox="0 0 20 20" role="img" '
                                         'aria-label="nonsense '), "not labelled with its ingredients"),
        ("headings", "skipped level", lambda p: edit(p, scheme, "</h2>", "</h2><h4>Deep</h4>"),
         "a level is skipped"),
        ("headings", "two h1", lambda p: in_main(p, "<h1>Again</h1>"), "exactly one <h1>"),
        ("headings", "empty", lambda p: edit(p, scheme, "</h2>", "</h2><h3></h3>"), "an empty <h3>"),
        ("landmarks", "lang", lambda p: edit(p, "index.html", ' lang="en"', ""), "no lang"),
        ("landmarks", "title", lambda p: edit(p, other, re.search(r"<title>.*?</title>", p[other]).group(0),
                                              f"<title>{title}</title>"), "used by another page"),
        ("landmarks", "skip link", lambda p: edit(p, "index.html", 'class="skip" href="#content"',
                                                  'class="skip" href="#nothere"'), "the skip link points at"),
        ("landmarks", "nav label", lambda p: edit(p, "index.html", 'aria-label="Site"', ""), "has no aria-label"),
        ("landmarks", "shared label", lambda p: in_main(p, '<nav aria-label="Site"></nav>'), "share a label"),
        ("names", "empty link", lambda p: in_main(p, '<a href="#content"></a>'), "has no name"),
        ("names", "button", lambda p: in_main(p, "<button></button>"), "a button has no name"),
        ("names", "input", lambda p: edit(p, "index.html", 'aria-label="Search the wiki"', ""), "no label"),
        ("link text", "here", lambda p: in_main(p, '<a href="#content">here</a>'), "says only 'here'"),
        ("tables", "no th", lambda p: in_main(p, "<table><tr><td>x</td></tr></table>"), "no header cells"),
        ("search status", "status", lambda p: edit(p, "index.html", 'role="status"', ""),
         "search status"),
        ("diagram colours", "red", lambda p: edit(p, diagram, "fill='#000'", "fill='#f00'"),
         "#f00, not a palette colour"),
    ]


def colour_breaks():
    def css_sub(old, new):
        def change(css, lua, discs):
            assert old in css, old
            return css.replace(old, new, 1), lua, discs
        return change

    def lua_sub(old, new):
        def change(css, lua, discs):
            assert old in lua, old
            return css, lua.replace(old, new, 1), discs
        return change

    def both(old_css, new_css, old_lua, new_lua):
        def change(css, lua, discs):
            assert old_css in css and old_lua in lua
            return css.replace(old_css, new_css, 1), lua.replace(old_lua, new_lua, 1), discs
        return change

    def discs_sub(old, new):
        def change(css, lua, discs):
            assert old in discs, old
            return css, lua, discs.replace(old, new, 1)
        return change

    return [
        ("contrast", "pale muted text", css_sub("--muted: light-dark(#5b6770,", "--muted: light-dark(#a0a8b0,"),
         "is "),
        ("contrast", "pale search border", css_sub("--muted: light-dark(#5b6770, #9aa5ad)",
                                                   "--muted: light-dark(#5b6770, #3a434a)"), "dark mode"),
        ("every colour", "new colour", css_sub("button:hover {", ".x { color: var(--new); }\nbutton:hover {"),
         "--new is used as a colour"),
        ("palette", "tikz differs", lua_sub('{ "teal", "007e5e" }', '{ "teal", "008080" }'),
         "in filters/tikz.lua"),
        ("palette", "wrong dark value", css_sub("--teal: light-dark(#007e5e, #4baf96)",
                                                "--teal: light-dark(#007e5e, #56d364)"), "dark value should be"),
        ("palette", "low contrast", both("--teal: light-dark(#007e5e, #4baf96)", "--teal: light-dark(#40b090, #4baf96)",
                                         '{ "teal", "007e5e" }', '{ "teal", "40b090" }'), "against the page"),
        ("palette", "colour-blind clash", both("--purple: light-dark(#584072, #b8a4cc)",
                                               "--purple: light-dark(#1010f0, #cbcbfe)",
                                               '{ "purple", "584072" }', '{ "purple", "1010f0" }'), "ΔE"),
        ("dark filter", "filter changed", css_sub("invert(0.9) hue-rotate(180deg)", "invert(1)"), "dark-mode filter"),
        ("disc ingredients", "no CSS rule", css_sub(".disc-g { fill: var(--teal); }", ""), "no CSS rule .disc-g"),
        ("disc ingredients", "two solid", discs_sub('pattern = "disc-dots" }', "pattern = nil }"),
         "more than one ingredient is solid"),
        ("disc ingredients", "not palette", css_sub(".disc-g { fill: var(--teal); }", ".disc-g { fill: var(--line); }"),
         "not a palette colour"),
    ]


def main():
    pages = {p.relative_to(OUT).as_posix(): p.read_text(encoding="utf-8") for p in OUT.rglob("*.html")}
    if not pages:
        sys.exit(f"test_accessibility: no built site in {OUT}; run `make build` first.")
    css, lua, discs = (f.read_text(encoding="utf-8") for f in (CSS, TIKZ, DISCS))
    failures = 0

    def report(ok, label, details=()):
        nonlocal failures
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {label}")
        for d in list(details)[:15]:
            print(f"        {d}")

    results = check_pages(pages, discs, lua)
    for key, problems in results.items():
        report(not problems, f"{key}: every page passes", problems)
    for label, check in COLOUR_CHECKS:
        problems = check(css, lua, discs)
        report(not problems, f"{label}: the site's colours pass", problems)

    for key, label, change, expected in page_breaks(pages):
        found = check_pages(change(dict(pages)), discs, lua)[key]
        hit = any(expected in p for p in found)
        report(hit, f"broken: {key}, {label}", [] if hit else [f"expected {expected!r}; found:"] + found[:5])
    checks = dict(COLOUR_CHECKS)
    for key, label, change, expected in colour_breaks():
        found = checks[key](*change(css, lua, discs))
        hit = any(expected in p for p in found)
        report(hit, f"broken: {key}, {label}", [] if hit else [f"expected {expected!r}; found:"] + found[:5])

    if failures:
        sys.exit(f"{failures} accessibility test(s) failed.")
    print("all accessibility tests passed")


if __name__ == "__main__":
    main()
