# site/

The machinery that turns the wiki's pages into a website. Pandoc does the
work; everything here is our own thin layer around it. The commands are in
the Makefile at the repository root (`make build`, `make preview`, ...).

| Path | What it is |
|---|---|
| `build.py` | The build: checks the tools, renders each page with Pandoc, writes `search.json`, copies the assets |
| `template.html` | Pandoc's HTML template for every page |
| `css/`, `js/` | The stylesheet, and the script for the menu and search; copied to the site as they are |
| `filters/` | Pandoc Lua filters: scheme lists and broken banners (`schemes.lua`), diagrams (`tikz.lua`), discs, links, references |
| `fonts/` | Fonts shipped with the site, each with its licence and source |
| `alpha.csl` | Citation style: labels like [Cas18] |
| `templates/` | Starting points for new scheme pages, one per list (`make new-page`) |
| `tools/` | Python scripts (standard library only): lint, link check, bibliography helpers |

The output goes to `docs/` (not committed). Diagrams are cached by hash in
`.tikz-cache/` at the repository root.
