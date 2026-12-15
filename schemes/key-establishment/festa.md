---
title: "FESTA"
subtitle: "Fast Encryption from Supersingular Torsion Attacks"
date: 2026-06-18
---

## Overview

FESTA is a public-key encryption (PKE) scheme that creatively repurposes the devastating attacks on the [SIDH](/schemes/key-establishment/sidh.qmd) scheme. While SIDH's security was compromised by torsion-point attacks when auxiliary torsion information is revealed, FESTA relies on a novel trapdoor function where these very attacks are leveraged by the legitimate trapdoor holder to invert a one-way function [@festa]. 


## Scheme Design

The foundation of FESTA is an injective trapdoor function evaluated over supersingular elliptic curves. By scaling the revealed torsion points with a secret matrix, FESTA prevents malicious attackers from utilizing the SIDH attacks. Using standard transformations (like OAEP), this trapdoor mechanism enables the construction of an efficient IND-CCA secure PKE in the Quantum Random Oracle Model (QROM).


```{.tikz fig-alt="FESTA trapdoor. Alice's isogeny phi_A maps E_0 to E_A; she publishes R_A, S_A, the images of the basis P_b, Q_b masked by the matrix A. Bob's phi_1 maps E_0 to E_1 and phi_2 maps E_A to E_2, and the images of P_b, Q_b and of R_A, S_A are masked by the matrix B. A dashed path psi runs from E_1 through E_0 and E_A to E_2."}
\usetikzlibrary{arrows.meta, bending, calc}
\begin{tikzpicture}[
  every node/.style={font=\small},
  arr/.style={-{Stealth}, thick},
  magenta arr/.style={arr, magenta},
  blue arr/.style={arr, blue}
]

  % Nodes
  \node (E0) at (0,   0)  {$E_0$};
  \node (EA) at (6,   0)  {$E_A$};
  \node (E1) at (-1.5,-3) {$E_1$};
  \node (E2) at (7.5, -3) {$E_2$};

  % Labels above E0 and EA (closer to nodes)
  \node at (0,1.0) {$\left(\begin{array}{c} P_b \\ Q_b \end{array}\right)$};
  \node at (6,1.1) {$\left(\begin{array}{c} R_A \\ S_A \end{array}\right) = \mathbf{A}\left(\begin{array}{c} \varphi_A(P_b) \\ \varphi_A(Q_b) \end{array}\right)$};

  % Labels below E1 and E2 (closer to nodes)
  \node at (-1.5,-3.8) {$\mathbf{B}\left(\begin{array}{c} \varphi_1(P_b) \\ \varphi_1(Q_b) \end{array}\right)$};
  \node at (7.5,-3.8)  {$\mathbf{B}\left(\begin{array}{c} \varphi_2(R_A) \\ \varphi_2(S_A) \end{array}\right)$};

  % Top arrow: E0 -> EA
  \draw[magenta arr] (E0) -- node[above, font=\small]{$\varphi_A$} (EA);

  % Left arrow: E0 -> E1
  \draw[blue arr] (E0) -- node[left, font=\small]{$\varphi_1$} (E1);

  % Right arrow: EA -> E2
  \draw[blue arr] (EA) -- node[right, font=\small]{$\varphi_2$} (E2);

  % Dashed teal trapezoid arrow: long flat top parallel to and just below E0-EA, short diagonal drops to E1/E2
  \draw[-{Stealth}, dashed, thick, teal]
    (-1.0,-2.6) -- (0.3,-0.5) -- (5.7,-0.5) -- (7.0,-2.6);
  \node[teal] at (3,-0.2) {$\psi$};

\end{tikzpicture}
```

### Global Parameters
* $p$: A prime defined as $2^b d_1 (d_A)_{sf} d_2 f - 1$, where $d_1, d_2, d_A$ are smooth numbers and $(d_A)_{sf}$ is the square free part of $d_A$.
* $E_0$: A starting supersingular elliptic curve defined over $\mathbb{F}_{p^2}$ (chosen with $j(E_0) \neq 0, 1728$ to avoid non-trivial automorphisms).
* $\langle P_b, Q_b \rangle = E_0[2^b]$: A canonical basis for the $2^b$-torsion on $E_0$.
* $\mathcal{M}_b$: A set of commutative, invertible diagonal matrices over $(\mathbb{Z}/2^b\mathbb{Z})^\times$ modulo $\langle -I_2 \rangle$.

### Setup and Key Generation
The trapdoor key generation works as follows:

1.  Compute a secret $d_A$-isogeny $\varphi_A: E_0 \rightarrow E_A$.
2.  Sample a random matrix $\mathbf{A} \in \mathcal{M}_b$.
3.  Calculate the scaled torsion images on $E_A$: 
    $$ \begin{pmatrix} R_A \\ S_A \end{pmatrix} = \mathbf{A} \begin{pmatrix} \varphi_A(P_b) \\ \varphi_A(Q_b) \end{pmatrix} $$
* **Secret Key (Trapdoor)**: $(\mathbf{A}, \varphi_A)$.
* **Public Key**: $(E_A, R_A, S_A)$.

### Function Evaluation (Forward Direction)
To evaluate the one-way function on an input consisting of two isogenies $\varphi_1: E_0 \rightarrow E_1$ (degree $d_1$), $\varphi_2: E_A \rightarrow E_2$ (degree $d_2$), and a matrix $\mathbf{B} \in \mathcal{M}_b$:

1.  Compute $\varphi_1: E_0 \rightarrow E_1$ and $\varphi_2: E_A \rightarrow E_2$.
2.  Scale the torsion basis images under $\varphi_1$ by $\mathbf{B}$: 
    $$ \begin{pmatrix} R_1 \\ S_1 \end{pmatrix} = \mathbf{B} \begin{pmatrix} \varphi_1(P_b) \\ \varphi_1(Q_b) \end{pmatrix} $$ 
3.  Scale the public torsion parameters under $\varphi_2$ by $\mathbf{B}$:
    $$ \begin{pmatrix} R_2 \\ S_2 \end{pmatrix} = \mathbf{B} \begin{pmatrix} \varphi_2(R_A) \\ \varphi_2(S_A) \end{pmatrix} $$ 
* **Output**: The tuple $(E_1, R_1, S_1, E_2, R_2, S_2)$.

Without the knowledge of $\mathbf{A}$, the scaling by $\mathbf{B}$ (and natively $\mathbf{A}$) thoroughly obfuscates the torsion point information, blocking the SIDH attack machinery.

### Trapdoor Inversion 
The trapdoor owner can invert the function by utilizing the commutativity of matrices $\mathbf{A}$ and $\mathbf{B}$:

1.  Undo the secret scaling on $E_2$ by applying $d_1 \mathbf{A}^{-1}$:
    $$ \begin{pmatrix} R_2' \\ S_2' \end{pmatrix} = d_1 \mathbf{A}^{-1} \begin{pmatrix} R_2 \\ S_2 \end{pmatrix} $$ 
    Because $\mathbf{A}$ and $\mathbf{B}$ commute, this effectively isolates the scaling to just $\mathbf{B}$, bridging the torsion mappings between $E_1$ and $E_2$.
2.  The resulting points reflect the exact unscaled images of $R_1, S_1$ under the bridging isogeny $\psi := \varphi_2 \circ \varphi_A \circ \hat{\varphi}_1$.
3.  Invoke an arbitrary torsion-point attack (e.g., Kani's criterion generalizing to higher dimensions via (2,2)-isogenies) on $(E_1, R_1, S_1, E_2, R_2', S_2')$ to efficiently compute $\psi$.
4.  Reconstruct the original kernels of $\varphi_1, \varphi_2$ and the matrix $\mathbf{B}$ from $\psi$.

## Security Assumptions

FESTA introduces generalized hardness assumptions for the scaled-torsion setting.

* **Decisional Isogeny with Scaled-Torsion (DIST):** Distinguishing a curve and its scaled torsion images (via matrix $A$) from a random supersingular curve and random basis points.

* **Computational Isogeny with Scaled-Torsion (CIST):** Extracting the isogeny $\varphi$ given $E_0, E_1$, the domain basis, and the scaled target basis $\mathbf{A}(\varphi(P_0), \varphi(Q_0))^T$.

* **Computational Isogeny with Double Scaled-Torsion (CIST$^2$):** Recovering two distinct isogenies $\varphi, \varphi'$ given two instances of scaled target bases that use the *same* scaling matrix $\mathbf{A}$.

## Progress

TODO: ePrint 2023/1092, 2023/1433, 2024/459, 2025/2075.
