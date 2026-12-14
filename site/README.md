# Pandoc build prototype

A prototype of the site built with Pandoc alone, without Quarto: our own HTML
template, stylesheet, search script and build script, plus the existing Lua
filters adapted to plain Pandoc. Diagrams are drawn by LaTeX and dvisvgm, maths
is MathML. Every tool is a Debian 13 package (see `Dockerfile`).

It is the starting point of the launch plan in MAINTAINING.md, not yet wired
into CI. To try it (output goes outside the repository):

```bash
docker build -t wiki-proto site
mkdir -p /tmp/wiki-out
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/w -v /tmp/wiki-out:/out -w /w \
  wiki-proto python3 site/build.py . /out
```

Or, on a Debian 13 system with the Dockerfile's packages installed:
`python3 site/build.py . /tmp/wiki-out`. Either way, open `/tmp/wiki-out/index.html`.
