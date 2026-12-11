# Isogeny-based Cryptography Wiki

[![Build and deploy](https://github.com/isogeny-crypto/isogeny-crypto.github.io/actions/workflows/deploy.yml/badge.svg)](https://github.com/isogeny-crypto/isogeny-crypto.github.io/actions/workflows/deploy.yml)

Source for **[isogeny-crypto.github.io](https://isogeny-crypto.github.io)**. It is a [Quarto](https://quarto.org) website with MathJax for maths and TikZ diagrams rendered to SVG at build time.

**Adding content:** [CONTRIBUTING.md](CONTRIBUTING.md). **Maintaining:** [MAINTAINING.md](MAINTAINING.md). This file covers the build.

## Quick start

```bash
git clone https://github.com/isogeny-crypto/isogeny-crypto.github.io.git
cd isogeny-crypto.github.io
npm ci && npm run preview
```

## Prerequisites

| Tool | Version | For |
|---|---|---|
| [Quarto](https://quarto.org/docs/get-started/) | 1.9.38 (pinned in CI) | rendering |
| [Node.js](https://nodejs.org) | 20+ | TikZ → SVG (`node-tikzjax`) |
| Python | 3.10+, stdlib only (CI uses 3.10) | lint, link check, contributor fetch, bib check |
| Git | any | page modification dates |

Windows: use WSL (`scripts/tikz.lua` calls `mkdir -p`).

## Commands

| Command | Does |
|---|---|
| `npm ci` | Install Node dependencies from the lockfile |
| `npm test` | Everything CI checks, in the same order: lint, the changed `references.bib` entries against Crossref, full build, link check. Run it before pushing. |
| `npm run preview` | Live preview, including draft pages. The first run in a fresh clone does a full render first. |
| `npm run lint` | Check sources against the CONTRIBUTING.md rules. No build needed. |
| `npm run format` | Rewrite `references.bib` in the canonical layout (titles wrapped in braces so they render as published) |
| `npm run build` | Clean full render to `docs/`, as in CI. Leaves out drafts. |
| `npm run check` | Check internal links and anchors in `docs/` (run after `build`) |
| `npm run add-scheme -- PAPER NAME --list LIST --disc DISC` | Add a scheme: its `references.bib` entry (from Crossref or the ePrint) and `schemes.yml` line. `--help` for details. |
| `npm run new-page -- NAME` | Create a scheme's page from its template, as a draft |
| `npm run reading-list` | Write `papers/reading-list.tex` (gitignored): every scheme paper, as on the home page, with ePrint and DOI links. Compiles the PDF too if `latexmk` and `biber` are installed. |
| `npm run verify-bib` | Compare `references.bib` with Crossref; `-- --fix` applies the safe fixes. Needs network; answers are cached for a week in `.cache/`. CI runs it, as advice, on entries a PR changes. |

## Layout

```
index.qmd                 home page: intro, legend, placeholders for the scheme lists
schemes.yml               every listed scheme: name, bib key, disc, broken year
schemes/<section>/*.qmd   one page per scheme (key-establishment, digital-signature)
references.bib            papers introducing the schemes in schemes.yml (by year)
templates/                page templates (not rendered); tikzjax-header.html (diagram CSS)
assets/                   fonts for TikZ SVGs; disc colours (scheme-list.css)
scripts/
  lint.py                 source checks (CI, before render)
  wiki.py                 shared helpers: names, schemes.yml, Crossref/ePrint access
  format_bib.py           canonical references.bib layout
  add_scheme.py           npm run add-scheme: bib entry + schemes.yml line
  new_page.py             npm run new-page: page from its template
  fetch_contributors.py   pre-render: contributor snippets, mtime sync
  tikz.lua, tikz2svg.mjs  {.tikz} blocks → cached SVG
  contributors.lua        appends References + contributors to each page
  schemes.lua             schemes.yml → home-page scheme lists, broken banners
  discs.lua               []{r=50 b=50} → coloured disc
  check_links.py          post-build link and anchor check
  verify_bib.py           npm run verify-bib: references.bib vs Crossref
  reading_list.py         npm run reading-list: LaTeX reading list in papers/
.github/                  CI workflow, issue forms, PR template
```

Only `index.qmd` and `schemes/**/*.qmd` are published (`project.render` in `_quarto.yml`). Pages with `draft: true` are left out of the build: they're dropped from the sidebar and search, and links to them become plain text. They do appear in preview.

Generated (gitignored): `docs/`, `.contributors/`, `.tikz-cache/`, `.quarto/`, `.cache/` (Crossref answers).

## Build pipeline

```
quarto render
├─ pre-render  fetch_contributors.py   (full renders only)
│    ├─ mtime of each page := its last commit            → "Modified" date
│    └─ CI only: GitHub API → .contributors/<page path>.md → contributor list
├─ filters     tikz.lua → contributors.lua → schemes.lua → discs.lua
└─ output      docs/
```

### TikZ

````markdown
```{.tikz fig-alt="CSIDH: E_0 maps to E_A and E_B, which both map to E_AB."}
\usetikzlibrary{arrows.meta}
\begin{tikzpicture}
  \node (E0) at (3,4) {$E_0$};  \node (EA) at (0,2) {$E_A$};
  \node (EB) at (6,2) {$E_B$};  \node (EAB) at (3,0) {$E_{AB}$};
  \draw[-{Stealth}] (E0) -- node[left] {$[\mathrm{a}]$} (EA);
  \draw[-{Stealth}] (E0) -- node[right] {$[\mathrm{b}]$} (EB);
  \draw[-{Stealth}] (EA) -- node[right] {$[\mathrm{b}]$} (EAB);
  \draw[-{Stealth}] (EB) -- node[left] {$[\mathrm{a}]$} (EAB);
\end{tikzpicture}
```
````

- `fig-alt` becomes the diagram's accessible name (`role="img"`, `aria-label`).
- Only the **first** `\usetikzlibrary{…}` line is used, so list every library in it. `\mathfrak` is unreliable; use `\mathrm`.
- To resize, change coordinates or use `[scale=…]`. Diagrams are centred and inverted in dark mode.
- SVGs are cached in `.tikz-cache/` by a hash of the source. CI keeps the cache between runs.

### Citations

- Style: `alpha.csl` (labels like [Cas18]). A missing key is only a Pandoc warning; `npm run lint` is what catches it.
- Cross-page links use paths (`/schemes/…/x.qmd#anchor`), not `@sec-` references.
- To refresh the style: `curl -L -o alpha.csl https://raw.githubusercontent.com/citation-style-language/styles/master/din-1505-2-alphanumeric.csl`

### Scheme lists

The home-page lists come from `schemes.yml` (rules in [CONTRIBUTING.md §6.7](CONTRIBUTING.md#67-home-page-lists)). `scripts/schemes.lua` replaces each `::: {.scheme-list list="<list>"}` placeholder in `index.qmd` with that list, sorted by year (taken from `references.bib`) and linked to existing pages. Links to draft pages become plain text in the build. The same filter adds *Broken in YEAR: see Progress.* above the Overview of each page whose scheme has `broken: YEAR`. `schemes.yml` is a strict subset of YAML so that `lint.py` can read it with the standard library.

### Discs

`[]{r=50 b=50}` becomes a conic-gradient disc, filled clockwise from 12 o'clock in r, b, g order. The colours are defined in `assets/scheme-list.css`, and their meaning is in [CONTRIBUTING.md §6.7](CONTRIBUTING.md#67-home-page-lists).

### Contributors

Each page ends with the GitHub handles of everyone who committed to it. Local git only knows names and emails, so the handles come from the GitHub API, and **only CI calls it**: GitHub Actions supplies a token automatically, so there's nothing to set up.

- Local builds (`npm run build`, `npm test`) make no API calls. Pages show *Contributors: listed on the published site.*, or a list fetched earlier.
- Snippets are matched to pages by **file path** (`.contributors/<page path>.md`), and the build deletes snippets of pages that no longer exist. If a CI fetch fails, the page keeps its previous snippet or shows *Pending GitHub sync…*.
- To test the fetch locally: `FETCH_CONTRIBUTORS=1 npm run build`. Without a token GitHub allows 60 requests an hour, about one full build.

## CI and deployment

`.github/workflows/deploy.yml` runs on every PR, on pushes to `main`, and on manual dispatch:

1. Lint (fails fast)
2. PRs only: check the changed `references.bib` entries against Crossref (advisory, never fails)
3. Restore the TikZ cache
4. `quarto render`
5. Link check
6. **PR:** upload `docs/` as the `site-preview` artifact. **`main`:** publish `docs/` to `gh-pages` as a single orphan commit.

GitHub settings: [MAINTAINING.md](MAINTAINING.md#repository-settings).

**Upgrades:**
- **Quarto:** bump `version:` in `deploy.yml` and the Prerequisites table together.
- **Python:** bump `python-version:` in `deploy.yml` and the Prerequisites table together.
- **node-tikzjax:** `npm update node-tikzjax`, then `rm -rf .tikz-cache` and rebuild.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `HTTP Error 403` with `FETCH_CONTRIBUTORS=1` | GitHub's limit of 60 requests an hour without a token. Wait for it to reset, or build without `FETCH_CONTRIBUTORS`; the build succeeds either way. |
| Lint error | The message names the file, line and rule. `references.bib` layout errors: `npm run format`. |
| Link check fails | The log names the page and `href`. Usually a heading was renamed. |
| Page missing from the build | It has `draft: true`. |
| Diagram fails to render | Check for unsupported fonts/packages or several `\usetikzlibrary` lines. Test with `echo '<tikz>' \| node scripts/tikz2svg.mjs` |
| `npm ci` lockfile mismatch | `npm install`, then commit `package-lock.json` |

## License and citation

Everything here is licensed under **[CC BY 4.0](LICENSE)**. You may reuse or fork it with credit, for example:

> Based on the [Isogeny-based Cryptography Wiki](https://isogeny-crypto.github.io), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes were made.

To cite it, use [CITATION.cff](CITATION.cff) (GitHub's *Cite this repository* button).
