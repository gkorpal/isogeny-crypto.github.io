Diagrams that try to run a command. Each must fail, and the command must not
run: `site/tests/test_diagrams.py` (`make test-diagrams`) replaces `@MARKER@`
with the absolute path of a file the command would create.

```{.tikz fig-alt="Test: runs a command with write18." expect="reject" error="tries to run a command"}
\immediate\write18{echo pwned > "@MARKER@"}
\begin{tikzpicture}\draw (0,0) -- (1,1);\end{tikzpicture}
```

```{.tikz fig-alt="Test: runs a command at shipout with write18." expect="reject" error="tries to run a command"}
\write18{echo pwned > "@MARKER@"}
\begin{tikzpicture}\draw (0,0) -- (1,1);\end{tikzpicture}
```

```{.tikz fig-alt="Test: runs a command through piped input." expect="reject" error="I can't find file"}
\input|"echo pwned > @MARKER@"
\begin{tikzpicture}\draw (0,0) -- (1,1);\end{tikzpicture}
```
