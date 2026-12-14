# site/

The machinery that turns the wiki's pages into a website. Pandoc does the
work; everything here is our own thin layer around it. The commands are in
the Makefile at the repository root (`make build`, `make preview`, ...).

| Path | What it is |
|---|---|
| `build.py` | The build: checks the tools, renders each page with Pandoc, writes `search.json`, copies the assets |
| `template.html` | Pandoc's HTML template for every page |
| `css/`, `js/` | The stylesheet, and the script for the menu and search; copied to the site as they are |
| `filters/` | Pandoc Lua filters: brackets in maths (`maths.lua`), scheme lists and broken banners (`schemes.lua`), diagrams (`tikz.lua`), discs, links, references; `biblinks.lua` runs after citeproc and links each reference's title to its `url` |
| `fonts/` | Fonts shipped with the site, each with its licence and source: Latin Modern Math for the maths |
| `alpha.csl` | Citation style: labels like [Cas18] |
| `templates/` | Starting points for new scheme pages, one per list (`make new-page`) |
| `tools/` | Python scripts (standard library only): lint, link check, bibliography helpers |
| `tests/` | Tests of the diagram filter: test diagrams (`*.md`) and their runner (`make test-diagrams`); tests of the maths (`test_maths.py`, `make test-maths`) |

The output goes to `docs/` (not committed). Diagrams are cached by hash in
`.tikz-cache/` at the repository root.

Diagrams are code written by contributors, so `filters/tikz.lua` compiles them
with safety settings and checks the SVG before it goes into a page; its
header says what is allowed. The build needs TeX Live: MiKTeX is not supported.

Maths is MathML, which browsers and screen readers read natively, so readers
load no JavaScript. Pandoc makes every bracket stretch, so `filters/maths.lua`
braces the plain ones first: only brackets after `\left`, `\right` and
`\middle` stretch, as in LaTeX. Any warning from Pandoc stops the build.
