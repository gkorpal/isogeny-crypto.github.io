# site/

The machinery that turns the wiki's pages into a website. Pandoc does the
work; everything here is our own thin layer around it. The commands are in
the Makefile at the repository root (`make build`, `make preview`, ...).

| Path | What it is |
|---|---|
| `build.py` | The build: checks the tools, renders each page with Pandoc, writes `search.json` (one entry per section), `sitemap.xml` and `robots.txt`, copies the assets |
| `template.html` | Pandoc's HTML template for every page |
| `404.md` | The page GitHub Pages serves at any missing address; its links start from the site root, `/` |
| `external-links.txt` | Where pages may link outside the wiki: the allowed sites, and each exception with its reason |
| `css/`, `js/` | The stylesheet, and the script for the theme switch, the menu and search; copied to the site as they are |
| `filters/` | Pandoc Lua filters: brackets in maths (`maths.lua`), scheme lists and broken banners (`schemes.lua`), diagrams (`tikz.lua`), discs, links, references, and `layout.lua` (numbered headings on scheme pages, scroll boxes for wide maths and tables); `biblinks.lua` runs after citeproc and links each reference's title to its `url` |
| `fonts/` | Fonts shipped with the site, each with its license and source: TeX Gyre Pagella Math for the maths |
| `alpha.csl` | Citation style: labels like [Cas18]. Not ours: the Zotero Style Repository's DIN 1505-2 alphanumeric style, under CC BY-SA 3.0; its authors and license are in the file |
| `templates/` | Starting points for new scheme pages, one per list (`make new-page`): each section starts as a TODO line saying what to write |
| `tools/` | Python scripts (standard library only): lint, the check for hidden characters and code layout (`check_text.py`, `make lint`, `make lint-code`), the pages' spelling advice (`spell_pages.py`, `make lint-code`), the internal link check (`check_links.py`, `make check`), the external link check (`check_external.py`, `make check-external`) and the issue it opens (`github_issue.py`, CI only), the authorship check (`check_authorship.py`, `make check-authorship`) and its GitHub layer (`github_authorship.py`, CI only), the run's Summary page and annotations (`github_summary.py`, CI only), bibliography helpers, and `github_profiles.py` (`make profiles`, run in CI: GitHub usernames for the page credits) |
| `tests/` | Tests of the lint rules (`test_lint.py`, `make test-lint`); of the hidden-character check (`test_text.py`, `make test-text`); tests of the diagram filter: test diagrams (`diagrams/*.md`) and their runner (`test_diagrams.py`, `make test-diagrams`); tests of the maths (`test_maths.py`, `make test-maths`); the colors: contrast, the palette and the discs (`test_colors.py`, `make test-colors`); checks of the built site: layout (`test_layout.py`), links (`test_links.py`), HTML (`test_html.py`) and accessibility (`test_accessibility.py`), each with `make test-…`; tests of the authorship check (`test_authorship.py`) and of the external link check, on a local server (`test_external.py`); and a check that the CI workflows in `.github/workflows/` install what the Makefile's pins say (`test_workflows.py`, `make test-workflows`) |

The output goes to `docs/` (not committed). Diagrams are cached by hash in
`.tikz-cache/` at the repository root.

Diagrams are code written by contributors, so `filters/tikz.lua` compiles them
with safety settings and checks the SVG before it goes into a page; its
header says what is allowed. The build needs TeX Live: MiKTeX is not supported.

Colors come from one palette of five, `blue`, `teal`, `brown`, `purple` and
`magenta`, chosen so that every pair is told apart with any color vision and
each is at least 5:1 against the page. The stylesheet defines them (`--blue`
and so on, light and dark); `filters/tikz.lua` defines the same names for
diagrams and rejects any other color; `tests/test_colors.py` checks
that the two agree. Pages are built without raw HTML: HTML written in a page
shows as text.

Pandoc reads no YAML from pages: `build.py` reads each page's frontmatter
(title, subtitle, date), passes the fields in a metadata file and the body on
standard input, and tells the filters the page's path in `PAGE_SOURCE`. The
filters also read `WIKI_ROOT`, `TIKZ_CACHE` and `PAGE_ROOT` from `build.py`.
Each Pandoc run is stopped after `PAGE_TIME_LIMIT` seconds (Makefile). Lint's
size limits are in `tools/wiki.py`, a diagram's in `filters/tikz.lua`. Pages
load only the site's own files (a Content-Security-Policy in the template).

Maths is MathML, which browsers and screen readers read natively, so readers
load no JavaScript. `filters/maths.lua` rewrites each formula's TeX before
Pandoc converts it, where Pandoc's MathML differs from LaTeX: only brackets
after `\left`, `\right` and `\middle` stretch, `*` is the centered asterisk,
`\tilde` is centered and `\setminus` is the set-minus sign. `build.py` undoes
the rewrites in the TeX kept in each formula. Any warning from Pandoc stops the build.

Each scheme page credits its authors from git history, following renames. If
`.github-profiles.json` exists (written by `make profiles`, which CI runs), each
author is shown as their GitHub username, linked to their profile; otherwise,
as their git name. Every page is published: a section not yet written reads TODO.

The pages work without JavaScript: the theme then follows the system setting.
`site.js` adds the light/dark switch (a choice that differs from the system's
is remembered in the browser), the menu on small screens, and search. The site
is written for current browsers, with no fallbacks for older ones.
