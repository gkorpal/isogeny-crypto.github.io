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
