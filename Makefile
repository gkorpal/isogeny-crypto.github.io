# Isogeny-based Cryptography Wiki: build and check commands.
#
#   make build     build the site into docs/
#   make preview   build, then serve it at http://localhost:8000 (Ctrl+C stops)
#   make lint      check the sources: pages, schemes.yml, references.bib
#   make check     check the links inside the built site
#   make test      everything CI checks: lint and its tests, changed bib entries (warnings only),
#                  authorship, workflows, diagram, maths and color tests, build, links, layout,
#                  HTML, accessibility
#   make test-lint      test the lint rules for pages and references.bib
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
# The GitHub layer only: the monthly link job opens its issue with gh.
DEBIAN_PACKAGES_GITHUB = gh
# The GitHub layer's other dependencies are its three actions (checkout,
# upload-pages-artifact, deploy-pages), pinned to commit SHAs in the workflows,
# where Dependabot updates them.

# Shipped with the site: TeX Gyre Pagella Math (Debian 13's fonts-texgyre-math
# 20180621-6 has font version 1.632).
PAGELLA_MATH_VERSION = 1.632

# --- Settings ----------------------------------------------------------------

OUT  = docs
PORT = 8000
ARGS =

# site/build.py and the diagram filter read these from the environment.
export PANDOC LATEX DVISVGM GIT MIN_PANDOC MIN_PYTHON MIN_TEXLIVE

# --- Targets -----------------------------------------------------------------

.PHONY: build preview lint check test test-lint test-diagrams test-maths test-colors test-layout test-links test-html \
        test-accessibility check-authorship test-authorship test-external check-external test-workflows \
        verify-changed clean add-scheme new-page format verify-bib profiles
# Run prerequisites one after another, in the order written (make test).
.NOTPARALLEL:

build:
	$(PYTHON) site/build.py $(OUT)

preview: build
	$(PYTHON) -m http.server $(PORT) --bind 127.0.0.1 --directory $(OUT)

lint:
	$(PYTHON) site/tools/lint.py

check:
	$(PYTHON) site/tools/check_links.py $(OUT)

test: lint test-lint verify-changed check-authorship test-authorship test-workflows test-diagrams test-maths \
      test-colors test-external build check test-links test-layout test-html test-accessibility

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
