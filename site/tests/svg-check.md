Diagrams whose SVG output must be rejected. Each one puts raw SVG into the
output through a `\special`, which TeX cannot stop because TikZ itself works
through these specials. The filter's SVG check must reject each, with the
message in `error`. dvisvgm's optimizer removes some injected markup, such as
an attribute on an otherwise empty `<g>`, so the tests put attributes on a
`<path>`, which it keeps: a test that builds has not reached the check.
TeX writes `#` in a `\special` as `##`.
Run by `site/tests/test_diagrams.py` (`make test-diagrams`).

```{.tikz fig-alt="Test: a script element." expect="reject" error="a <script> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <script>alert(1)</script>}
```

```{.tikz fig-alt="Test: a foreignObject element." expect="reject" error="a <foreignObject> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <foreignObject width='9' height='9'></foreignObject>}
```

```{.tikz fig-alt="Test: an event-handler attribute." expect="reject" error="onclick attribute on <path>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <path d='M0 0L9 9' onclick='alert(1)'/>}
```

```{.tikz fig-alt="Test: a style element in the defs." expect="reject" error="a <style> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:rawdef <style>path{fill:red}</style>}
```

```{.tikz fig-alt="Test: a style element in a diagram with text." expect="reject" error="a <style> element"}
\tikz\node {$E_0$};\special{dvisvgm:raw <style>body{display:none}</style>}
```

```{.tikz fig-alt="Test: a style attribute." expect="reject" error="style attribute on <path>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <path d='M0 0L9 9' style='fill:red'/>}
```

```{.tikz fig-alt="Test: a set animation." expect="reject" error="a <set> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <set attributeName='fill' to='red'/>}
```

```{.tikz fig-alt="Test: an animate animation." expect="reject" error="a <animate> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <animate attributeName='x' values='0;9'/>}
```

```{.tikz fig-alt="Test: a link element." expect="reject" error="a <a> element"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <a href='https://example.org/'><path d='M0 0L9 9'/></a>}
```

```{.tikz fig-alt="Test: a use element linking outside." expect="reject" error="xlink:href='https://example.org/x.svg##a' on <use>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <use xlink:href='https://example.org/x.svg#a'/>}
```

```{.tikz fig-alt="Test: a use element linking to javascript." expect="reject" error="on <use>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <use xlink:href='javascript:alert(1)'/>}
```

```{.tikz fig-alt="Test: a link hidden with a character reference." expect="reject" error="on <use>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <use xlink:href='&#x6A;avascript:alert(1)'/>}
```

```{.tikz fig-alt="Test: a link on an element that may not link." expect="reject" error="xlink:href attribute on <path>"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <path d='M0 0L9 9' xlink:href='#x'/>}
```

```{.tikz fig-alt="Test: a fill loaded from outside." expect="reject" error="fill='url("}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <path d='M0 0L9 9' fill='url(https://example.org/p.svg#p)'/>}
```

```{.tikz fig-alt="Test: a comment." expect="reject" error="markup diagrams may not use"}
\tikz\draw (0,0) -- (1,1);\special{dvisvgm:raw <!-- hidden -->}
```
