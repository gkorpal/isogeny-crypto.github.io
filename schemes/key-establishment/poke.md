---
title: "POKÉ"
subtitle: "POint-based Key Exchange"
date: 2026-07-11
---

## Overview

POKÉ is a public-key encryption scheme constructed from isogenies of unknown degrees. The primary motivation behind POKÉ is to bridge two distinct paradigms in isogeny-based cryptography: the traditional one-dimensional SIDH-like commutative diagrams, and the newer, higher-dimensional representations (such as those used in [FESTA](/schemes/key-establishment/festa.qmd) or SQIsignHD (TODO: link)) [@poke]. By having one party compute isogenies of an unknown, non-smooth degree (requiring higher-dimensional representation techniques to evaluate) and the other party compute smooth-degree isogenies (with kernel generators defined over the base field), POKÉ establishes a commutative diagram where all four elliptic curves are made public. Despite the curves being known, the scheme achieves a shared secret by exploiting the commutativity of the hidden isogenies evaluated on a set of auxiliary torsion points. This structural choice completely circumvents the polynomial-time attacks that broke [SIDH](/schemes/key-establishment/sidh.qmd), which intrinsically require the exact degree of the targeted isogeny to be known.

## Scheme Design

The POKÉ scheme relies on establishing a commutative diagram between two parties (Alice and Bob) using separate sets of torsion points. Before any operations take place, a set of global public parameters is defined.

```{.tikz fig-alt="POKÉ commutative square. Alice's phi, of degree q(2^a minus q), maps E_0 to E_A; Bob's psi maps E_0 to E_B and psi' maps E_A to E_AB; phi' maps E_B to E_AB. E_0 has bases P_0, Q_0 of E_0[2^a], R_0, S_0 of E_0[3^b], and X_0, Y_0 of E_0[5^c]. Alice publishes their images under phi scaled by secret scalars alpha_2, beta_2, gamma_3, delta_5. Bob publishes images under psi and psi', with the 2^a-torsion scaled by omega_2 and 1/omega_2 and the 5^c-torsion transformed by the matrix D_5."}
\usetikzlibrary{arrows.meta, bending, calc}
\begin{tikzpicture}[
  every node/.style={font=\small},
  arr/.style={-{Stealth}, thick}
]

  % Main square nodes
  \node (E0)  at (0, 0)   {$E_0$};
  \node (EA)  at (7, 0)   {${\color{purple}E_A}$};
  \node (EB)  at (0, -3)  {${\color{blue}E_B}$};
  \node (EAB) at (7, -3)  {${\color{blue}E_{AB}}$};

  % Arrows
  \draw[arr, magenta] (E0) -- node[pos=0.5, magenta, above=1pt] {$\phi$} node[pos=0.5, below=1pt, magenta, font=\scriptsize] {$\deg \phi = q(2^a - q)$} (EA);
  \draw[arr, brown] (E0) -- node[pos=0.5, brown, left=1pt]  {$\psi$}  (EB);
  \draw[arr, brown] (EA) -- node[pos=0.5, brown, right=1pt] {$\psi'$} (EAB);
  \draw[arr, magenta] (EB) -- node[pos=0.5, magenta, below=1pt] {$\phi'$} (EAB);

  % Top-left text block (E0)
  \node[align=left, anchor=south west] at (-1, 0.5) {
    $P_0,Q_0 \in E_0[2^a]$, \\
    $R_0,S_0 \in E_0[3^b]$, \\
    $X_0,Y_0 \in E_0[5^c]$
  };

  % Top-right text block (EA)
  \node[align=left, anchor=south west] at (5, 0.5) {
    ${\color{purple}P_A},{\color{purple}Q_A} = [{\color{magenta}\alpha_2}]{\color{magenta}\phi}(P_0),\,[{\color{magenta}\beta_2}]{\color{magenta}\phi}(Q_0)$, \\
    ${\color{purple}R_A},{\color{purple}S_A} = [{\color{magenta}\gamma_3}]{\color{magenta}\phi}(R_0),\,[{\color{magenta}\gamma_3}]{\color{magenta}\phi}(S_0)$, \\
    ${\color{purple}X_A},{\color{purple}Y_A} = [{\color{magenta}\delta_5}]{\color{magenta}\phi}(X_0),\,[{\color{magenta}\delta_5}]{\color{magenta}\phi}(Y_0)$
  };

  % Bottom-left text block (EB)
  \node[align=left] at (-0.5, -4) {
    ${\color{blue}P_B},{\color{blue}Q_B} = [{\color{brown}\omega_2}]{\color{brown}\psi}(P_0),\,[1/{\color{brown}\omega_2}]{\color{brown}\psi}(Q_0)$, \\
    ${\color{blue}X_B},{\color{blue}Y_B} = {\color{brown}\mathbf{D}_5}[{\color{brown}\psi}(X_0),\,{\color{brown}\psi}(Y_0)]^T$
  };

  % Bottom-right text block (EAB)
  \node[align=left] at (8.5, -4) {
    ${\color{blue}P_{AB}},{\color{blue}Q_{AB}} = [{\color{brown}\omega_2}]{\color{brown}\psi'}({\color{purple}P_A}),\,[1/{\color{brown}\omega_2}]{\color{brown}\psi'}({\color{purple}Q_A})$, \\
    ${\color{teal}X_{AB}},{\color{teal}Y_{AB}} = {\color{brown}\mathbf{D}_5}[{\color{brown}\psi'}({\color{purple}X_A}),\,{\color{brown}\psi'}({\color{purple}Y_A})]^T = [{\color{magenta}\delta_5}]{\color{magenta}\phi'}({\color{blue}X_B}),\,[{\color{magenta}\delta_5}]{\color{magenta}\phi'}({\color{blue}Y_B})$
  };

\end{tikzpicture}
```

### Setup and Parameters
The scheme is built on a finite field where the parameters scale strictly with the targeted security parameter $\lambda$.

* **$p$**: A prime characteristic $p = 2^a 3^b 5^c f - 1$.
  * **$a \approx \lambda$**: Bounds the search space for the Alice's secret degree $q(2^a - q)$. $a \approx \lambda$ ensures brute-forcing the unknown degree is exponentially hard.
  * **$3^b \approx 2^{2\lambda}$**: The known degree of the Bob's isogeny. It is sized to prevent meet-in-the-middle key-recovery attacks while keeping evaluations fast.
  * **$5^c \approx 2^{\lambda/3}$**: The order of the shared secret points. It provides exactly enough entropy to prevent an attacker from guessing the three unknown change-of-basis coefficients.
* **$E_0$**: A supersingular elliptic curve over $\mathbb{F}_{p^2}$ with $j$-invariant 1728.
* **Bases**: $(P_0, Q_0) \in E_0[2^a]$, $(R_0, S_0) \in E_0[3^b]$, and $(X_0, Y_0) \in E_0[5^c]$.
* **$\text{KDF}$**: A standard key derivation function.

### Key Generation (Alice)
* **Secret Variables**: 
  * $q \in [1, 2^a - 1]$: A random integer coprime to 2, 3, and 5.
  * $\phi: E_0 \to E_A$: The secret isogeny of degree $q(2^a - q)$ is generated by adapting [`RandIsogImages` algorithm](/schemes/key-establishment/qfesta.qmd#the-randisogimages-algorithm) proposed in QFESTA. 
  * $\alpha_2, \beta_2 \in (\mathbb{Z}/2^a\mathbb{Z})^\times$: Independent diagonal masking scalars.
  * $\gamma_3 \in (\mathbb{Z}/3^b\mathbb{Z})^\times, \delta_5 \in (\mathbb{Z}/5^c\mathbb{Z})^\times$: Uniform masking scalars.
* **Masked Points on $E_A$**:
  * **$2^a$-torsion**: $P_A = [\alpha_2]\phi(P_0), \quad Q_A = [\beta_2]\phi(Q_0)$
  * **$3^b$-torsion**: $R_A = [\gamma_3]\phi(R_0), \quad S_A = [\gamma_3]\phi(S_0)$
  * **$5^c$-torsion**: $X_A = [\delta_5]\phi(X_0), \quad Y_A = [\delta_5]\phi(Y_0)$
* **Output**: 
  * **Public Key**: $(E_A, P_A, Q_A, R_A, S_A, X_A, Y_A)$
  * **Secret Key**: $(q, \alpha_2, \beta_2, \delta_5)$ alongside the higher-dimensional representation of $\phi$.

### Encryption (Bob)
* **Secret Variables**:
  * $r_3 \in \mathbb{Z}/3^b\mathbb{Z}$: An ephemeral scalar to define the isogeny kernel.
  * $\omega_2 \in (\mathbb{Z}/2^a\mathbb{Z})^\times$: A masking scalar to prevent pairing leakage.
  * $\mathbf{D}_5 \in SL_2(\mathbb{Z}/5^c\mathbb{Z})$: A determinant-1 masking matrix.
* **Parallel Isogenies**:
  * $\psi: E_0 \to E_B$: Degree $3^b$ isogeny with kernel $\langle R_0 + [r_3]S_0 \rangle$.
  * $\psi': E_A \to E_{AB}$: Pushforward isogeny $[\phi]_*\psi$ with kernel $\langle R_A + [r_3]S_A \rangle=\phi(\mathrm{ker}(\psi))$.
* **Masked Points on $E_B$ and $E_{AB}$**:
  * $P_B = [\omega_2]\psi(P_0), \quad Q_B = [1/\omega_2]\psi(Q_0)$
  * $P_{AB} = [\omega_2]\psi'(P_A), \quad Q_{AB} = [1/\omega_2]\psi'(Q_A)$
  * $[X_B, Y_B]^T = \mathbf{D}_5[\psi(X_0), \psi(Y_0)]^T$
* **Shared Secret Points**:
  * $[X_{AB}, Y_{AB}]^T = \mathbf{D}_5[\psi'(X_A), \psi'(Y_A)]^T$
* **Message Encoding**: 
  * $ct' = m \oplus \text{KDF}(X_{AB}, Y_{AB})$
* **Output**: 
  * **Ciphertext**: $((E_B, P_B, Q_B, X_B, Y_B), (E_{AB}, P_{AB}, Q_{AB}), ct')$

### Decryption (Alice)

The goal of decryption is for Alice (receiver) to push the Bob's (sender) points $(X_B, Y_B)$ through their secret pushforward isogeny $\phi': E_B \to E_{AB}$ to reconstruct the shared secret $(X_{AB}, Y_{AB})$.

* **Unmask Anchor Points:** 
   * Compute $P'_{AB} = [1/\alpha_2]P_{AB}$ and $Q'_{AB} = [1/\beta_2]Q_{AB}$.
* **Construct 2D Isogeny ($\Phi'$):** 
   * Define kernel $\langle([-q]P_B, P'_{AB}), ([-q]Q_B, Q'_{AB})\rangle$.
   * Apply Kani's Theorem to generate a 2-dimensional isogeny matrix $\Phi': E_B \times E_{AB} \to F \times F'$.
* **2D Evaluation:** 
   * Embed input points as $(X_B, \mathcal{O}_{E_{AB}})$ and $(Y_B, \mathcal{O}_{E_{AB}})$.
   * Evaluate via $\Phi'$ to obtain points $X'_B$ and $Y'_B$ on the intermediate curve $F$.
* **Coordinate Translation:** 
   * Generate a reference basis $(U, V)$ on $E_{AB}$.
   * Embed and evaluate $(\mathcal{O}_{E_B}, U)$ and $(\mathcal{O}_{E_B}, V)$ via $\Phi'$ to obtain basis $U'$ and $V'$ on $F$.
   * Solve discrete logarithms in $\mathbb{Z}_{5^c}$ to find coefficients $x, y, w, z$ such that:
     * $X'_B = [x]U' + [y]V'$
     * $Y'_B = [w]U' + [z]V'$
* **Reconstruct Shared Secret:** Compute target points on $E_{AB}$:
     * $X_{AB} = [\delta_5][2^a-q]([x]U + [y]V)$
     * $Y_{AB} = [\delta_5][2^a-q]([w]U + [z]V)$
* **Message Decoding:** $m = ct' \oplus \text{KDF}(X_{AB}, Y_{AB})$

## Security Assumptions

* **C-POKE Problem (Computational)**: Given the public transcripts of Key Generation and Encryption, an adversary cannot efficiently compute the shared secret points $X_{AB}$ and $Y_{AB}$. It relies on the hardness of recovering either secret isogeny.
* **D-POKE Problem (Decisional)**: An adversary cannot distinguish the true shared secret points $(X_{AB}, Y_{AB})$ from a pair of random points on $E_{AB}[5^c]$ with identical Weil pairings. (Required for standard-model IND-CPA security).
* **Receiver's Isogeny Security**: The use of an unknown degree $q(2^a-q)$ combined with independent diagonal masking ($\alpha_2 \neq \beta_2$) breaks the structural prerequisites needed for known pairing-based or torsion-exploiting attacks.
* **Sender's Isogeny Security**: The hardness of recovering the sender's isogeny $\psi$ from diagonally scaled target points reduces to a parallel variant of the [CIST problem](/schemes/key-establishment/festa.qmd#security-assumptions).
* **Heuristic Key Generation Indistinguishability**: If the optimized heuristic approach is used for Key Generation, it relies on the assumption that the output curve is computationally indistinguishable from a uniformly sampled $q(2^a-q)$-isogenous curve.

## Progress

TODO
