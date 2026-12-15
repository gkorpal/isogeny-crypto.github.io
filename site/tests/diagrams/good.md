Diagrams that must build. Both are on one page, so their ids must not clash.
The first checks that `tikz-cd` and the AMS fonts, including `\mathfrak`, work.
Run by `site/tests/test_diagrams.py` (`make test-diagrams`).

```{.tikz fig-alt="Test: a tikz-cd square with fraktur labels." expect="build"}
\begin{tikzcd}
E_0 \arrow[r, "\mathfrak{a}"] \arrow[d, "\varphi"'] & E_A \arrow[d, "\psi"] \\
E_B \arrow[r, "\mathfrak{b}"'] & E_{AB} \supseteq \mathfrak{O}
\end{tikzcd}
```

```{.tikz fig-alt="Test: two curves joined by a dashed isogeny." expect="build"}
\begin{tikzpicture}
\node (A) at (0,0) {$E_0$};
\node (B) at (3,0) {$E_1$};
\draw[->, dashed] (A) -- node[above] {$\phi$} (B);
\end{tikzpicture}
```

The third uses every palette color, as TikZ options and as `\color` inside
maths in a node (which dvisvgm's collapse-groups optimizer drops, so the
filter turns it off), and a light tint for an area. The filter fails if any
of them is missing.

```{.tikz fig-alt="Test: every palette color, in maths and as lines, with a tinted area." expect="build"}
\begin{tikzpicture}
\fill[teal!15] (-0.5,-0.5) rectangle (6.5,0.5);
\node at (0,0) {${\color{blue}E_A}$};
\node at (1.5,0) {${\color{teal}E_B}$};
\node[brown] at (3,0) {$\phi$};
\node at (4.5,0) {\textcolor{purple}{$\psi$}};
\draw[magenta, thick] (5.5,-0.3) -- (6.3,0.3);
\end{tikzpicture}
```
