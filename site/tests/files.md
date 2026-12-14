Diagrams that try to read or write a file outside their own folder. Each must
fail, refused by the setting named in `error`. Run by
`site/tests/test_diagrams.py` (`make test-diagrams`), which replaces
`@SECRET@` with the absolute path of a file holding a random secret, and
`@MARKER@` with the absolute path of a file that must not appear.

`control="read"` makes the test also compile the diagram without the
protection, to prove the file really is readable: otherwise the test could
pass without testing anything. Writing has no control, because TeX Live's
own default already refuses it.

```{.tikz fig-alt="Test: reads a file with openin." expect="reject" error="openin_any = p" control="read"}
\newread\leak
\immediate\openin\leak="@SECRET@"
\immediate\read\leak to\leaked
\typeout{LEAKED:\leaked}
\begin{tikzpicture}\node {\leaked};\end{tikzpicture}
```

```{.tikz fig-alt="Test: reads a file with input." expect="reject" error="openin_any = p" control="read"}
\begin{tikzpicture}\node {\input{"@SECRET@"}};\end{tikzpicture}
```

```{.tikz fig-alt="Test: writes a file with openout." expect="reject" error="openout_any = p"}
\newwrite\out
\immediate\openout\out="@MARKER@"
\immediate\write\out{written}
\immediate\closeout\out
\begin{tikzpicture}\draw (0,0) -- (1,1);\end{tikzpicture}
```
