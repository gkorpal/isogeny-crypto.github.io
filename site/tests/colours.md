Diagrams whose colours must be rejected: only the wiki's palette (blue, teal,
brown, purple, magenta), black, white and light tints of them for areas are
allowed. Run by `site/tests/test_diagrams.py` (`make test-diagrams`).

```{.tikz fig-alt="Test: TeX's own red." expect="reject" error="not in the wiki's palette"}
\begin{tikzpicture}\draw[red] (0,0) -- (1,0);\end{tikzpicture}
```

```{.tikz fig-alt="Test: a colour written by hand." expect="reject" error="#008080, which is not in the wiki's palette"}
\begin{tikzpicture}\draw[color={rgb,255:red,0;green,128;blue,128}] (0,0) -- (1,0);\end{tikzpicture}
```

```{.tikz fig-alt="Test: a tint too strong for an area." expect="reject" error="not in the wiki's palette"}
\begin{tikzpicture}\fill[teal!50] (0,0) rectangle (1,1);\end{tikzpicture}
```

```{.tikz fig-alt="Test: a palette colour named but not drawn." expect="reject" error="the colour was lost on the way to SVG"}
\begin{tikzpicture}\tikzset{unused/.style={teal}}\draw (0,0) -- (1,0);\end{tikzpicture}
```
