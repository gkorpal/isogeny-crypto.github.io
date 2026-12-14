# site/fonts/

Fonts shipped with the site, so every reader sees the same maths. Each font
comes with its licence and a note of where it was taken from. Versions are
pinned in the Makefile. The build copies this folder to the site, except this
README.

## Latin Modern Math

The maths font (`@font-face` in `css/style.css`). Browsers download it only
on pages that contain maths.

- `latinmodern-math.otf`: Latin Modern Math 1.959 (5 September 2014), by
  Bogusław Jackowski, Piotr Strzelczyk and Piotr Pianowski, for the TeX users
  groups. Unchanged copy of Debian 13's file
  `/usr/share/texmf/fonts/opentype/public/lm-math/latinmodern-math.otf`, from
  the package `fonts-lmodern` 2.005-1. SHA-256:
  `6075562b771f8b82f0c179e363389684f2dd09de30038269e2628e504bd7be0f`.
  Upstream: https://www.gust.org.pl/projects/e-foundry/lm-math
- `GUST-FONT-LICENSE.txt`: its licence, the GUST Font License, from the same
  package (`/usr/share/texmf/doc/fonts/lm-math/GUST-FONT-LICENSE.txt`).

To update it in the yearly upgrade window: copy both files again from
Debian's `fonts-lmodern`, update the version, package and SHA-256 here and
`LATINMODERN_MATH_VERSION` in the Makefile, then compare the maths pages.
