# Isogeny-based Cryptography Wiki: build and check commands.
#
#   make build     build the site into docs/
#   make preview   build, then serve it at http://localhost:8000 (Ctrl+C stops)
#   make lint      check the sources: pages, schemes.yml, references.bib, and
#                  every file for hidden characters
#   make check     check the links inside the built site
#   make test      everything CI checks: lint and its tests, changed bib entries (warnings only),
#                  authorship, workflows, diagram, maths and color tests, build, links, layout,
#                  HTML, accessibility
#   make test-lint      test the lint rules for pages and references.bib
#   make test-text      test the check for hidden characters and code layout
#   make test-diagrams  test the diagram filter's safety settings, SVG check and colors
#   make test-maths     test the maths filter's brackets and the build's maths warnings
#   make test-layout    check the built site's layout: sidebar, numbering, search index, sitemap, 404 page
#   make test-links     test the internal link check on broken copies of the built site
#   make test-html      check the built pages' HTML: nesting, elements, scripts, links
#   make test-colors   check the colors: contrast, the palette, the discs (no build needed)
#   make test-accessibility  check the built pages against WCAG 2.2 AA
#   make check-authorship    check that the commits on origin/main..HEAD have one human author
#   make test-authorship     test the authorship check
#   make test-external  test the external link checker on a local server (no internet)
#   make check-external check the links that leave the wiki (needs the internet; not in make test)
#   make test-workflows check that the CI workflows install what the pins below say
#   make clean     delete docs/ and the diagram cache
#
# For maintainers and CI (not part of make test; the tools are DEBIAN_PACKAGES_CODE):
#   make lint-code     check the code: layout, errors, types, security, Lua, YAML, spelling
#   make format-code   rewrite the Python in its standard layout (black)
#   make lint-extra    check site.js, style.css and the workflows with tools Debian doesn't
#                      package (see LINT_EXTRA below; not run by CI)
#
# Helpers, with their arguments in ARGS (details at the top of each file in site/tools/):
#   make add-scheme ARGS='2026/1014 "Updatable FESTA" --list key-establishment --disc torsion=100'
#   make new-page ARGS='"Updatable FESTA"'
#   make format                    rewrite references.bib in its canonical layout
#   make verify-bib ARGS='--fix'   check references.bib against Crossref
#   make profiles                  GitHub usernames for the page credits (run in CI; optional elsewhere)
#
# Every tool path and setting below can be overridden on the command line,
# e.g. `make PYTHON=py lint` or `make PORT=8080 preview`.

# --- Tools -------------------------------------------------------------------

PYTHON  = python3
PANDOC  = pandoc
LATEX   = latex
DVISVGM = dvisvgm
GIT     = git

# Code checks (make lint-code, make lint-extra)
BLACK      = black
FLAKE8     = flake8
MYPY       = mypy
BANDIT     = bandit
LUACHECK   = luacheck
YAMLLINT   = yamllint
CODESPELL  = codespell
BIOME      = biome
ACTIONLINT = actionlint
ZIZMOR     = zizmor
SHELLCHECK = shellcheck

# --- Pins --------------------------------------------------------------------

# Minimum versions; site/build.py checks them before building.
MIN_PANDOC  = 3.1.11
MIN_PYTHON  = 3.12
MIN_TEXLIVE = 2022

# CI's reference platform: Debian 13, pinned by digest (read from Docker Hub
# on 2026-12-14), and the Debian packages that make up the toolchain. Changed
# only in the yearly upgrade window. The workflows in .github/workflows/ hold
# copies of both, since a workflow can't read this file; make test-workflows
# checks that they match.
DEBIAN_IMAGE = debian:13@sha256:3cda3ca472ce45507a5109c6a3907093e24d9ae67d55954c9a07a45665dafba2
DEBIAN_PACKAGES = git make pandoc python3 texlive-latex-base texlive-latex-recommended \
                  texlive-pictures texlive-fonts-recommended dvisvgm
# Code checks, for maintainers and CI only (make lint-code); contributors don't
# need them. shellcheck, for make lint-extra, is a Debian package too.
DEBIAN_PACKAGES_CODE = black flake8 mypy bandit lua-check yamllint codespell
# The GitHub layer's other dependencies are its three actions (checkout,
# upload-pages-artifact, deploy-pages), pinned to commit SHAs in the workflows,
# where Dependabot updates them.

# Shipped with the site: TeX Gyre Pagella Math (Debian 13's fonts-texgyre-math
# 20180621-6 has font version 1.632).
PAGELLA_MATH_VERSION = 1.632

# LINT_EXTRA: the tools make lint-extra runs, which Debian doesn't package.
# Not run by CI, which would have to download them on every run. Run by a
# maintainer in each yearly window and whenever site/js/site.js,
# site/css/style.css or a workflow changes. Each is one program from its GitHub
# release (Linux x86-64 shown); check its SHA-256 before running it:
#   Biome      https://github.com/biomejs/biome/releases          biome-linux-x64
#   actionlint https://github.com/rhysd/actionlint/releases       actionlint_VERSION_linux_amd64.tar.gz
#   zizmor     https://github.com/zizmorcore/zizmor/releases      zizmor-x86_64-unknown-linux-gnu.tar.gz
# Checked 2026-12-16; each hash matches the digest GitHub publishes for the asset.
BIOME_VERSION       = 2.6.11
BIOME_SHA256        = c94c3ec02725db5bbeef2904990238f0321e8ba7c6a9f98b94f294719b0d3173
ACTIONLINT_VERSION  = 1.7.12
ACTIONLINT_SHA256   = 8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
ZIZMOR_VERSION      = 1.33.1
ZIZMOR_SHA256       = 3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43

# --- Settings ----------------------------------------------------------------

OUT  = docs
PORT = 8000
ARGS =

# Seconds one page's build may take (the largest took 4 s on 2026-12-16).
PAGE_TIME_LIMIT = 60

# The code checks' settings. Lines are at most 88 characters, black's default,
# in every language. Files are named here, not found, so the checks see exactly
# what the repository holds.
PY_FILES   = site/build.py site/tools/*.py site/tests/*.py
LUA_FILES  = site/filters/*.lua
YAML_FILES = .github schemes.yml CITATION.cff
# Functions stay under a complexity of 15 in every language (flake8, luacheck,
# Biome). E203 and E701/E704: black's layout, which pycodestyle would flag.
FLAKE8_FLAGS = --max-line-length 88 --max-complexity 15 --extend-ignore E203,E701,E704
MYPY_FLAGS   = --strict --python-version 3.12 --warn-unreachable \
               --enable-error-code redundant-expr --enable-error-code truthy-bool \
               --enable-error-code possibly-undefined --enable-error-code ignore-without-code
# B404, B603: every program is run with a list of arguments and no shell, so
# nothing a contributor writes can become a shell command. B314, B405: the XML
# read (IACR ePrint's metadata) is parsed by Python's expat, which refuses the
# known XML attacks since expat 2.4.1. B101: assert is how the tests check.
BANDIT_FLAGS = --quiet --recursive --skip B101,B314,B404,B405,B603
# Pandoc's filter API is global, and each filter defines its handlers (Para,
# CodeBlock, ...) at the top, for Pandoc to call: so W131, "unused global", is
# ignored.
LUACHECK_FLAGS = --no-color --std lua54 --max-line-length 88 --max-cyclomatic-complexity 15 \
                 --allow-defined-top --ignore 131 \
                 --read-globals pandoc PANDOC_VERSION PANDOC_STATE FORMAT
# GitHub's workflows start without "---" and use the key `on:`.
YAMLLINT_FLAGS = --strict -d "{extends: default, rules: {document-start: disable, \
                 truthy: {check-keys: false}, \
                 line-length: {max: 88, allow-non-breakable-inline-mappings: true}}}"
# American spelling; the listed words are right as they are (UE, FO: scheme
# terms; theses; openin: TeX's \openin; Shiping: an author's name; analogue:
# usual in mathematics).
# alpha.csl is not ours: its authors' comments are in German.
CODESPELL_FLAGS = --builtin clear,rare,en-GB_to_en-US --skip site/alpha.csl \
                  --ignore-words-list ue,fo,theses,openin,shiping,analogue
CODESPELL_FILES = README.md CONTRIBUTING.md MAINTAINING.md SECURITY.md CODE_OF_CONDUCT.md \
                  Makefile site .github
CODESPELL_PAGES = index.md schemes
# noDescendingSpecificity is skipped: style.css orders its rules by what they
# style, and specificity, not order, decides which applies; reordering for the
# rule would risk visual changes no check sees.
BIOME_FLAGS = --line-width=88 --indent-style=space --skip=style/noDescendingSpecificity

# site/build.py and the diagram filter read these from the environment.
export PANDOC LATEX DVISVGM GIT MIN_PANDOC MIN_PYTHON MIN_TEXLIVE PAGE_TIME_LIMIT

# --- Targets -----------------------------------------------------------------

.PHONY: build preview lint check test test-lint test-diagrams test-maths test-colors test-layout test-links test-html \
        test-accessibility check-authorship test-authorship test-external check-external test-workflows \
        verify-changed clean add-scheme new-page format verify-bib profiles test-text \
        lint-code format-code lint-extra
# Run prerequisites one after another, in the order written (make test).
.NOTPARALLEL:

build:
	$(PYTHON) site/build.py $(OUT)

preview: build
	$(PYTHON) -m http.server $(PORT) --bind 127.0.0.1 --directory $(OUT)

lint:
	$(PYTHON) site/tools/lint.py
	$(PYTHON) site/tools/check_text.py

check:
	$(PYTHON) site/tools/check_links.py $(OUT)

# Our Python must say how it reads text (PEP 597): a missing encoding fails.
test: export PYTHONWARNDEFAULTENCODING = 1
test: export PYTHONWARNINGS = error::EncodingWarning
test: lint test-lint test-text verify-changed check-authorship test-authorship test-workflows test-diagrams \
      test-maths test-colors test-external build check test-links test-layout test-html test-accessibility
	$(info make test passed. make lint-code checks the code too: maintainers and CI run it.)

test-text:
	$(PYTHON) site/tests/test_text.py

test-lint:
	$(PYTHON) site/tests/test_lint.py

test-diagrams:
	$(PYTHON) site/tests/test_diagrams.py

test-maths:
	$(PYTHON) site/tests/test_maths.py

test-colors:
	$(PYTHON) site/tests/test_colors.py

# These check the site in $(OUT): run make build first (make test does).
test-layout:
	$(PYTHON) site/tests/test_layout.py $(OUT)

test-links:
	$(PYTHON) site/tests/test_links.py $(OUT)

test-html:
	$(PYTHON) site/tests/test_html.py $(OUT)

test-accessibility:
	$(PYTHON) site/tests/test_accessibility.py $(OUT)

check-external:
	$(PYTHON) site/tools/check_external.py $(OUT) $(ARGS)

# The commits on origin/main..HEAD, or the range in ARGS.
check-authorship:
	$(PYTHON) site/tools/check_authorship.py $(ARGS)

test-authorship:
	$(PYTHON) site/tests/test_authorship.py

test-external:
	$(PYTHON) site/tests/test_external.py

test-workflows:
	$(PYTHON) site/tests/test_workflows.py

clean:
	$(PYTHON) site/build.py --clean $(OUT)

# The bibliography entries added or changed since origin/main, checked against Crossref.
# A difference is a warning, never a failure: the reviewer decides.
verify-changed:
	$(PYTHON) site/tools/verify_bib.py --changed

add-scheme:
	$(PYTHON) site/tools/add_scheme.py $(ARGS)

new-page:
	$(PYTHON) site/tools/new_page.py $(ARGS)

format:
	$(PYTHON) site/tools/format_bib.py $(ARGS)

verify-bib:
	$(PYTHON) site/tools/verify_bib.py $(ARGS)

profiles:
	$(PYTHON) site/tools/github_profiles.py

# Maintainers and CI. Possible misspellings in the pages are advice for the
# reviewer: spell_pages.py prints them as warnings and never fails on them.
lint-code:
	$(BLACK) --check --quiet $(PY_FILES)
	$(FLAKE8) $(FLAKE8_FLAGS) $(PY_FILES)
	$(MYPY) $(MYPY_FLAGS) $(PY_FILES)
	$(BANDIT) $(BANDIT_FLAGS) site
	$(LUACHECK) $(LUACHECK_FLAGS) -- $(LUA_FILES)
	$(YAMLLINT) $(YAMLLINT_FLAGS) $(YAML_FILES)
	$(PYTHON) site/tools/check_text.py --code
	$(CODESPELL) $(CODESPELL_FLAGS) $(CODESPELL_FILES)
	$(PYTHON) site/tools/spell_pages.py $(CODESPELL) $(CODESPELL_FLAGS) $(CODESPELL_PAGES)

format-code:
	$(BLACK) --quiet $(PY_FILES)

# Biome reports its complexity rule only as advice from the command line, so the
# second line fails on any report.
lint-extra:
	$(BIOME) check $(BIOME_FLAGS) site/js site/css
	$(BIOME) lint --only=complexity/noExcessiveCognitiveComplexity site/js 2>&1 \
	  | { ! grep -A12 noExcessiveCognitiveComplexity; }
	$(ACTIONLINT) -shellcheck=$(SHELLCHECK)
	$(ZIZMOR) --offline --no-progress --persona=auditor .github/workflows
