# site/fonts/

Fonts shipped with the site, so every reader sees the same maths. Each font
comes with its licence and a note of where it was taken from. Versions are
pinned in the Makefile. The build copies this folder to the site, except this
README.

## TeX Gyre Pagella Math

The maths font (`@font-face` in `css/style.css`), Palatino-like. Browsers
download it only on pages that contain maths. Chosen in step 4 of the launch
plan over Latin Modern Math (too thin on screen) and TeX Gyre Termes Math.

- `texgyrepagella-math.otf`: TeX Gyre Pagella Math 1.632 (5 September 2014),
  by Bogusław Jackowski, Piotr Strzelczyk and Piotr Pianowski, for the TeX
  users groups. Unchanged copy of Debian 13's file
  `/usr/share/texmf/fonts/opentype/public/tex-gyre-math/texgyrepagella-math.otf`,
  from the package `fonts-texgyre-math` 20180621-6. SHA-256:
  `1f9e010f60e947d0e925910009b2ea85ad54edc7cefb106f8cdefb9ffd1d5f2f`.
  Upstream: https://www.gust.org.pl/projects/e-foundry/tex-gyre
- `GUST-FONT-LICENSE.txt`: its licence, the GUST Font License, from the same
  package (`/usr/share/texmf/doc/fonts/tex-gyre-math/GUST-FONT-LICENSE.txt`).

To update it in the yearly upgrade window: copy both files again from
Debian's `fonts-texgyre-math`, update the version, package and SHA-256 here and
`PAGELLA_MATH_VERSION` in the Makefile, then compare the maths pages.
