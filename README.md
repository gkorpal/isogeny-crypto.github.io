# Isogeny-based Cryptography Wiki

[![Build](https://github.com/isogeny-crypto/isogeny-crypto.github.io/actions/workflows/build.yml/badge.svg)](https://github.com/isogeny-crypto/isogeny-crypto.github.io/actions/workflows/build.yml)

Source for **[isogeny-crypto.github.io](https://isogeny-crypto.github.io)**. The pages are Markdown; [Pandoc](https://pandoc.org) turns them into a static website, with maths as MathML and TikZ diagrams drawn by TeX as SVG. The rest is a thin layer of our own in [`site/`](site/README.md).

**Adding content:** [CONTRIBUTING.md](CONTRIBUTING.md). **Maintaining:** [MAINTAINING.md](MAINTAINING.md). This file covers the build.

## Requirements

| Tool | Version | For |
|---|---|---|
| [Pandoc](https://pandoc.org/installing.html) | 3.1.11 or later | the pages, citations, maths |
| [Python](https://www.python.org/downloads/) | 3.12 or later, standard library only | the build, lint and checks |
| [TeX Live](https://tug.org/texlive/) with dvisvgm | 2022 or later (not MiKTeX) | diagrams: `amsmath`, `amssymb`, `tikz`, `tikz-cd` |
| GNU make | 3.81 or later | the commands below |
| [Git](https://git-scm.com/downloads) | any | the page credits and dates come from the history |

The reference platform is Debian 13: CI builds with exactly the packages in `DEBIAN_PACKAGES` in the [Makefile](Makefile).

## Quick start

```bash
git clone https://github.com/isogeny-crypto/isogeny-crypto.github.io.git
cd isogeny-crypto.github.io
make preview
```

Then open http://localhost:8000. `make test` runs everything CI checks: run it before pushing.

## Commands

| Command | Does |
|---|---|
| `make` or `make build` | Build the site into `docs/` |
| `make preview` | Build, then serve it at http://localhost:8000 (Ctrl+C stops) |
| `make lint` | Check the sources: pages, `schemes.yml`, `references.bib`. No build needed. |
| `make test` | Everything CI checks, in the same order |
| `make clean` | Delete `docs/` and the diagram cache |
| `make add-scheme ARGS='…'` | Add a scheme: its `references.bib` entry and `schemes.yml` line |
| `make new-page ARGS='"NAME"'` | Start a scheme's page from its template |
| `make format` | Rewrite `references.bib` in its canonical layout |
| `make verify-bib` | Compare `references.bib` with Crossref (needs the internet) |

Every target, each check included, is listed at the top of the [Makefile](Makefile). The helpers explain their arguments at the top of their file in [`site/tools/`](site/tools/).

## Variables

Set any of them on the command line, for example `make PYTHON=py lint` or `make PORT=8080 preview`.

| Variable | Default | What it is |
|---|---|---|
| `PYTHON`, `PANDOC`, `LATEX`, `DVISVGM`, `GIT` | `python3`, `pandoc`, `latex`, `dvisvgm`, `git` | The tools, for one installed elsewhere or under another name |
| `OUT` | `docs` | Where the site is built |
| `PORT` | `8000` | The port of `make preview` |
| `ARGS` | (empty) | Arguments for a helper or a check |
| `MIN_PANDOC`, `MIN_PYTHON`, `MIN_TEXLIVE` | `3.1.11`, `3.12`, `2022` | The oldest versions the build accepts |
| `DEBIAN_IMAGE`, `DEBIAN_PACKAGES`, `DEBIAN_PACKAGES_GITHUB` | see the Makefile | CI's platform: the Debian 13 image, pinned by digest, and its packages; the workflows hold copies, which `make test` checks |
| `PAGELLA_MATH_VERSION` | `1.632` | The version of the maths font shipped in `site/fonts/` |

Two environment variables are read by the tools: `GITHUB_TOKEN`, for `make profiles` (set by CI), and `BIBCHECK_MAILTO`, an email address that `make verify-bib` sends to Crossref for its faster "polite" service.

## Layout

```
index.qmd                 home page: introduction, legend, the scheme lists
schemes.yml               every listed scheme: name, bib key, disc, broken year
schemes/<list>/*.qmd      one page per scheme (key-establishment, digital-signature)
references.bib            the papers that introduce the schemes in schemes.yml
site/                     the build: template, CSS, JavaScript, filters, tools, tests (site/README.md)
.github/                  CI workflows, issue forms, PR template
```

Generated, not committed: `docs/` (the site), `.tikz-cache/` (diagrams), `.cache/` (Crossref answers), `.github-profiles.json` (GitHub usernames for the credits).

## How a build works

```
make build → site/build.py
├─ check the tools and their versions
├─ each page: pandoc with site/template.html and the Lua filters in site/filters/
│    maths → schemes → tikz → discs → links → refs → layout, then citeproc and biblinks
├─ any Pandoc warning stops the build
├─ search.json (one entry per section), sitemap.xml, robots.txt
└─ copy site/css/, site/js/ and site/fonts/
```

Each page's credits and its *Modified* date come from git history. What each filter does is at the top of its file.

## CI

Three workflows in `.github/workflows/`, each running in the pinned Debian container. Each file opens by saying what it does.

- `build.yml`: on every push and pull request, `make test`, with the result on the run's Summary page; publishes `main` to the live site, and every push in a fork to that fork's Pages site, its preview.
- `authorship.yml`: every change has one human author.
- `links.yml`: once a month, opens an issue if a link that leaves the wiki is dead.

GitHub settings: [MAINTAINING.md](MAINTAINING.md#repository-settings).

## Troubleshooting

| Symptom | What to do |
|---|---|
| The build says a tool is missing or too old | The message names the tool and where to get it. If it is installed under another name or path, tell make: `make LATEX=/path/to/latex build`. |
| A lint error | The message names the file, the rule, and the section of the guide to read. For `references.bib` layout: `make format`. |
| A diagram fails | The message names the page, the diagram and the TeX error, with the line it points at. |
| The link check fails | The message names the page and the link. Usually a heading was renamed. |
| Search does nothing | Open the site through `make preview`, not from the files: browsers don't let a page opened from disk load `search.json`. |

## License and citation

Everything here is licensed under **[CC BY 4.0](LICENSE)**. You may reuse or fork it with credit, for example:

> Based on the [Isogeny-based Cryptography Wiki](https://isogeny-crypto.github.io), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes were made.

To cite it, use [CITATION.cff](CITATION.cff) (GitHub's *Cite this repository* button).
