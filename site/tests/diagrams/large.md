Diagrams whose SVG is crafted to be large, or to make a careless check slow.
Run by `site/tests/test_diagrams.py` (`make test-diagrams`). Each must be
rejected with the message in `error`, within the time in `limit` (seconds).

The SVG check's patterns take time growing with the square of the length only
on malformed XML: a `<` never closed, an attribute value never closed. dvisvgm
3.4.4 (Debian 13) parses raw SVG as XML and refuses the first, and writes the
second as well-formed XML, so neither reaches the check: the first three
tests show it, and would catch a dvisvgm that let them through. An SVG over
1 MB is refused before it is checked.

Each builds a long text in TeX by doubling (`\x` ten times longer at each
step) and writes it into the SVG with `\special{dvisvgm:raw ...}`.

```{.tikz fig-alt="Test: 100,000 tag openings, never closed." expect="reject" error="dvisvgm could not convert the diagram" limit="10"}
\def\x{<<<<<<<<<<}\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <g/>\x}
```

```{.tikz fig-alt="Test: 20,000 attribute values, never closed." expect="reject" error="it has a a attribute on <g>" limit="10"}
\def\x{ a=' a=' a=' a=' a='}\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <g\x></g>}
```

```{.tikz fig-alt="Test: a transform of 100,000 letters." expect="reject" error="dvisvgm could not convert the diagram" limit="10"}
\def\x{aaaaaaaaaa}\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <g transform='\x'></g>}
```

```{.tikz fig-alt="Test: an SVG over 1 MB." expect="reject" error="larger than 1 MB" limit="20"}
\def\x{<path d='M0 0L9 9'/>}\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\edef\x{\x\x\x\x\x\x\x\x\x\x}\edef\x{\x\x\x\x\x\x\x\x\x\x}
\edef\x{\x\x\x\x\x\x\x\x\x\x}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw \x}
```
