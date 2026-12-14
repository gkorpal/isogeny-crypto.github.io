#!/usr/bin/env python3
"""Build the wiki with Pandoc alone (prototype).

  python3 site/build.py SOURCE_DIR OUTPUT_DIR

Renders index and every published scheme page with site/template.html and the
Lua filters in site/filters/, then writes search.json and copies the CSS/JS.
Maths is MathML (no JavaScript); MATH=mathjax switches to MathJax for comparison.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SITE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
SITE_TITLE = "Isogeny-based Cryptography Wiki"
REPO = "https://github.com/isogeny-crypto/isogeny-crypto.github.io"
SECTIONS = [("key-establishment", "Key Establishment"), ("digital-signature", "Digital Signature")]


def frontmatter(path):
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    meta = dict(re.findall(r"^(\w[\w-]*):\s*(.*?)\s*$", m.group(1), re.M)) if m else {}
    return {k: v.strip("\"'") for k, v in meta.items()}


def git(*args):
    return subprocess.run(["git", "-C", str(SRC), *args], capture_output=True, text=True).stdout.strip()


def pages():
    found = [SRC / "index.qmd"]
    for section, _ in SECTIONS:
        found += sorted((SRC / "schemes" / section).glob("*.qmd"))
    return [p for p in found if frontmatter(p).get("draft") != "true"]


def out_path(page):
    return page.relative_to(SRC).with_suffix(".html")


def sidebar(all_pages, current, root):
    def item(page, text):
        here = ' aria-current="page"' if page == current else ""
        return f'<li><a href="{root}{out_path(page).as_posix()}"{here}>{html.escape(text)}</a></li>'

    parts = ["<ul>", item(SRC / "index.qmd", "Home"), "</ul>"]
    for section, label in SECTIONS:
        entries = [p for p in all_pages if p.parent.name == section]
        entries.sort(key=lambda p: frontmatter(p).get("title", p.stem).lower())
        parts += [f"<h2>{label}</h2>", "<ul>"]
        parts += [item(p, frontmatter(p).get("title", p.stem).replace("$", "")) for p in entries]
        parts.append("</ul>")
    return "\n".join(parts)


def build_page(page, all_pages, env):
    rel = out_path(page)
    root = "../" * (len(rel.parts) - 1)
    source = page.relative_to(SRC).as_posix()
    authors = sorted(set(git("log", "--format=%an", "--", source).splitlines()))
    args = [
        "pandoc", str(page), "--from", "markdown", "--to", "html5", "--standalone",
        "--template", str(SITE / "template.html"),
        "--toc", "--toc-depth=3",
        "--bibliography", str(SRC / "references.bib"), "--csl", str(SRC / "alpha.csl"),
        *[a for f in ["schemes", "tikz", "discs", "links", "refs"]
          for a in ("--lua-filter", str(SITE / "filters" / f"{f}.lua"))],
        "--citeproc",
        "--mathjax" if os.environ.get("MATH") == "mathjax" else "--mathml",
        "-V", f"root={root}", "-V", f"site-title={SITE_TITLE}", "-V", f"repo={REPO}",
        "-V", f"source={source}", "-V", f"sidebar={sidebar(all_pages, page, root)}",
        "-o", str(OUT / rel),
    ]
    if page.name == "index.qmd":
        args += ["-V", "is-home=true", "-M", "toc=false"]
    else:
        args += ["-V", f"modified={git('log', '-1', '--format=%cs', '--', source)}"]
        if authors:
            args += ["-V", "contributors=" + ", ".join(html.escape(a) for a in authors)]
    (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(args, cwd=page.parent, env={**env, "PAGE_ROOT": root},
                            capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"{source}: pandoc failed\n{result.stderr}")
    return [line for line in result.stderr.splitlines() if line.strip()]


def search_entry(page):
    text = subprocess.run(["pandoc", str(page), "--from", "markdown", "--to", "plain", "--wrap=none"],
                          capture_output=True, text=True).stdout
    meta = frontmatter(page)
    return {"title": meta.get("title", "").replace("$", ""), "subtitle": meta.get("subtitle", ""),
            "url": out_path(page).as_posix(), "text": " ".join(text.lower().split())}


def main():
    start = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():  # empty it in place: OUT may be a mount point
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    env = {**os.environ, "WIKI_ROOT": str(SRC), "TIKZ_CACHE": str(SRC / ".tikz-cache"),
           "openin_any": "p", "openout_any": "p"}
    all_pages = pages()
    warnings = {}
    for page in all_pages:
        w = build_page(page, all_pages, env)
        if w:
            warnings[page.relative_to(SRC).as_posix()] = w
    (OUT / "search.json").write_text(json.dumps([search_entry(p) for p in all_pages]), encoding="utf-8")
    for f in ["style.css", "site.js"]:
        shutil.copy(SITE / f, OUT / f)
    print(f"built {len(all_pages)} pages in {time.time() - start:.1f}s")
    for page, lines in warnings.items():
        print(f"  {page}:")
        for line in lines:
            print(f"    {line}")


if __name__ == "__main__":
    main()
