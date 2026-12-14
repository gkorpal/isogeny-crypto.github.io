---
title: "QFESTA"
subtitle: "Quaternion Fast Encapsulation from Supersingular Torsion Attacks"
date: 2026-06-22
---

## Overview

QFESTA (Quaternion Fast Encapsulation from Supersingular Torsion Attacks) is a new isogeny-based public-key encryption (PKE) and key encapsulation mechanism (KEM) based on the [FESTA](/schemes/key-establishment/festa.qmd) scheme [@qfesta]. The main innovation in QFESTA's design is the sub-algorithm `RandIsogImages`, which evaluates non-smooth degree isogenies using Kani's lemma and quaternion endomorphisms. Finally, to achieve indistinguishability against chosen ciphertext attacks (IND-CCA) in the quantum random oracle model (QROM), the core One-Way Chosen Plaintext Attack (OW-CPA) secure PKE is wrapped using the Fujisaki-Okamoto ($FO^{\not\perp}$) transform.

### The `RandIsogImages` Algorithm
Given a special supersingular elliptic curve $E_0/\mathbb{F}_{p^2}$ with $j$-invariant 1728, its known maximal order $\mathcal{O}_0 \cong \text{End}(E_0)$, and an target non-smooth isogeny degree $d$:

```{.tikz fig-alt="RandIsogImages. A magenta isogeny tau of degree d maps E_0 to E_A, and a dashed isogeny rho of degree D minus d maps E_A back to E_0; together they form the endomorphism alpha of E_0, drawn as a loop."}
\usetikzlibrary{arrows.meta, bending}
\begin{tikzpicture}[
  every node/.style={font=\large},
  arr/.style={-{Stealth}, thick}
]

  % Nodes
  \node (E0) at (0,0) {$E_0$};
  \node (EA) at (6,0) {$E_A$};

  % Top arc (magenta, solid): E0 -> EA, labeled tau: d-isogeny
  \draw[arr, magenta] (E0) to[bend left=35] node[above, font=\normalsize, yshift=2pt]{$\tau: d\mathrm{-isogeny}$} (EA);

  % Bottom arc (black, dashed): EA -> E0, labeled rho: (D-d)-isogeny
  \draw[arr, dashed] (EA) to[bend left=35] node[below, font=\normalsize, yshift=-2pt]{$\rho: (D-d)\mathrm{-isogeny}$} (E0);

  % alpha: a smooth elongated self-loop at E0, turning near EA with a rounded (non-pointed) tip
  \draw[arr]
    (E0) .. controls (1.8,0.5) and (3.6,0.5) .. (4.7,0.35)
         .. controls (5.35,0.2) and (5.35,-0.2) .. (4.7,-0.35)
         .. controls (3.6,-0.5) and (1.8,-0.5) .. (E0);
  \node[font=\normalsize] at (3,0) {$\alpha$};

\end{tikzpicture}
```

* A smooth integer $D = 2^{3a}$ is chosen such that $E_0[D] \subset E_0(\mathbb{F}_{p^2})$ and $D - d \approx p$.
* The algorithm computes an element $\alpha \in \mathcal{O}_0$ with a reduced norm of $d(D-d)$ using an extension of Cornacchia's algorithm.
* The quaternion element $\alpha$ is formally decomposed into $\hat{\rho} \circ \tau$, where $\tau$ and $\rho$ are isogenies of degrees $d$ and $D-d$, respectively.
* By leveraging Kani's lemma (via SIDH attack components), the algorithm extracts the codomain of $\tau$ and the images of arbitrary torsion points under $\tau$ entirely through (2,2)-isogeny chains.

## Scheme Design

[FESTA uses the SIDH attack machinery for decryption](/schemes/key-establishment/festa.qmd#global-parameters), which natively imposes strong smoothness constraints on the degrees of the underlying isogenies ($d_A, d_1, d_2$), forcing them to be large and leading to significant data sizes and computational overhead. To circumvent these limitations, QFESTA introduces a novel technique leveraging quaternion algebras to compute the codomain and point images of non-smooth degree isogenies from a special starting curve. This eliminates the smoothness restriction for degrees $d_A$ and $d_1$, vastly shrinking parameter sizes.

```{.tikz fig-alt="QFESTA trapdoor. Alice's isogeny phi_A from E_0 to E_A is phi_A2 (degree 3^b) after phi_A1 (degree d_A1, to E_A1); she publishes R_A, S_A, the images of the basis P_0, Q_0 masked by the matrix A. Bob maps E_0 to E_1 by phi_1 (degree d_1) and E_A to E_2 by phi_2 (degree 3^2b), publishing the images masked by the matrix B. Dashed paths psi_1 and psi_2 run from E_A1 to E_1 via E_0 and to E_2 via E_A."}
\usetikzlibrary{arrows.meta, bending, calc}
\begin{tikzpicture}[
  every node/.style={font=\small},
  arr/.style={-{Stealth}, thick},
  magenta arr/.style={arr, magenta},
  blue arr/.style={arr, blue}
]

  % Nodes
  \node (E0)  at (0,   0)  {$E_0$};
  \node (EA1) at (3.2, 0)  {$E_{A,1}$};
  \node (EA)  at (6.4, 0)  {$E_A$};
  \node (E1)  at (0,  -4)  {$E_1$};
  \node (E2)  at (6.4,-4)  {$E_2$};

  % Top row factorization: E0 -> EA1 -> EA
  \draw[magenta arr] (E0)  -- node[below, font=\small, yshift=1pt]{{\footnotesize{$\phi_{A,1}: d_{A,1}\mathrm{-isogeny}$}}} (EA1);
  \draw[magenta arr] (EA1) -- node[below, font=\small, yshift=1pt, xshift=-12pt]{{\footnotesize{$\phi_{A,2}: 3^b\mathrm{-isogeny}$}}} (EA);

  % Top arc: E0 -> EA (overall isogeny), bends well above the straight-line labels
  \draw[magenta arr] (E0) to[bend left=25] node[above, font=\small, yshift=1pt]{$\phi_A$} (EA);

  % Labels above E0 and EA, placed above the arc's peak
  \node at (0,1.6) {$\left(\begin{array}{c} P_0 \\ Q_0 \end{array}\right)$};
  \node at (6.9,1.6) {$\left(\begin{array}{c} R_A \\ S_A \end{array}\right) = \mathbf{A}\left(\begin{array}{c} \phi_A(P_0) \\ \phi_A(Q_0) \end{array}\right)$};

  % Labels below E1 and E2
  \node at (0,-4.9) {$\left(\begin{array}{c} R_1 \\ S_1 \end{array}\right) = \mathbf{B}\left(\begin{array}{c} \phi_1(P_0) \\ \phi_1(Q_0) \end{array}\right)$};
  \node at (6.4,-4.9)  {$\left(\begin{array}{c} R_2 \\ S_2 \end{array}\right) = \mathbf{B}\left(\begin{array}{c} \phi_2(R_A) \\ \phi_2(S_A) \end{array}\right)$};

  % Left arrow: E0 -> E1
  \draw[blue arr] (E0) -- node[left, font=\small]{$\phi_1: d_1\mathrm{-isogeny}$} (E1);

  % Right arrow: EA -> E2
  \draw[blue arr] (EA) -- node[right, font=\small]{$\phi_2: 3^{2b}\mathrm{-isogeny}$} (E2);

  % Dashed bracket 1 (psi_1): from below E0 across to just before EA1
  \draw[dashed, thick] (0.4,-0.6) -- (2.9,-0.6);
  \draw[-{Stealth}, dashed, thick] (0.4,-0.6) -- (0.4,-3.55);
  \node[font=\small] at (1.6,-1.0) {$\psi_1$};

  % Dashed bracket 2 (psi_2): from just after EA1 across to below EA, then drops to E2
  % Gap between 2.9 and 3.5 makes the line visibly break right below EA1
  \draw[dashed, thick] (3.5,-0.6) -- (6.0,-0.6);
  \draw[-{Stealth}, dashed, thick] (6.0,-0.6) -- (6.0,-3.55);
  \node[font=\small] at (4.8,-1.0) {$\psi_2$};

\end{tikzpicture}
```

### System Setup and Parameters

Before key generation, the system initializes global parameters based on a chosen security parameter $\lambda$. This setup routine computes the necessary constants and defines the mathematical structures used by all parties:

* **Degree Exponents ($a, b$):** To achieve the desired security level, the protocol sets $b = \lceil \log_3 2^\lambda \rceil$ and $a = \lceil \log_2 (2^\lambda + 3^b) \rceil$. This ensures the sizes of the isogeny walks are properly balanced.
* **Secret Isogeny Degrees ($d_{A,1}, d_1$):** Using the exponents above, the non-smooth isogeny degrees are defined as $d_{A,1} = 2^a - 3^b$ and $d_1 = 2^{2a} + 2^a \cdot 3^b + 3^{2b}$.
* **Characteristic ($p$):** A prime $p$ is calculated as $p = 2^{3a} \cdot 3f - 1$, where $f$ is a small positive integer found by ascending search until $p$ is prime.
* **Base Curve and Ring:** The initial supersingular elliptic curve is defined over $\mathbb{F}_{p^2}$ as $E_0 : y^2 = x^3 + x$, and its known endomorphism ring is $\mathcal{O}_0 = \mathbb{Z}\langle1, i, \frac{i+j}{2}, \frac{1+k}{2}\rangle$.
* **Torsion Basis:** A basis $(P_0, Q_0)$ is established for the $2^{3a}$-torsion subgroup $E_0[2^{3a}]$.
* **Matrix Space ($\mathcal{M}_{2^{3a}}$):** Let $\mathcal{M}_{2^{3a}}$ denote the set of $2 \times 2$ diagonal invertible matrices over the ring $\mathbb{Z}/2^{3a}\mathbb{Z}$. These matrices are used to "mask" the torsion point images.

The resulting public system parameter set available to all parties is $\text{param} = (p, a, b, d_{A,1}, d_1, E_0, \mathcal{O}_0, P_0, Q_0)$.

### Key Generation (Receiver)

* **Secret Isogeny 1 ($\phi_{A,1}$):** Using the global parameters, an intermediate curve $E_{A,1}$ and mapped torsion points $(P_{A,1}, Q_{A,1})$ are generated by executing $\text{RandIsogImages}_{\mathcal{O}_0}(d_{A,1}, 2^{3a}; P_0, Q_0)$.
* **Secret Isogeny 2 ($\phi_{A,2}$):** A random $3^b$-isogeny $\phi_{A,2}$ is computed from $E_{A,1}$ to the final public curve $E_A$, mapping the torsion points to $(P_A, Q_A) = (\phi_{A,2}(P_{A,1}), \phi_{A,2}(Q_{A,1}))$. 
* **Masking:** A diagonal matrix $\mathbf{A} \in_U \mathcal{M}_{2^{3a}}$ is chosen uniformly at random. This matrix is used to mask the torsion points, computing $(R_A, S_A)^\top = \mathbf{A}(P_A, Q_A)^\top$.
* **Keys:** The resulting public key is $\text{pk} = (E_A, R_A, S_A)$, while the secret key is retained as $\text{sk} = (E_{A,1}, P_{A,1}, Q_{A,1}, \mathbf{A})$.

### Encryption (Sender)

* **Message Encoding:** A message $m \in \{0, 1\}^{3a-2}$ is treated as an integer $m \in [0, 2^{3a-2}-1]$. To map this integer bijectively into the invertible elements of the modular ring, the sender maps it to an odd integer: $s_B = 2m + 1$. The sender then reduces $s_B \pmod{2^{3a}}$ and calculates its modular inverse $s_B^{-1} \pmod{2^{3a}}$ to construct the diagonal masking matrix $\mathbf{B} = \text{diag}(s_B, s_B^{-1}) \in \mathcal{M}_{2^{3a}}$.
* **Isogeny $\phi_1$:** An isogeny of degree $d_1$ to curve $E_1$, alongside mapped points $(P_1, Q_1)$, is generated via $\text{RandIsogImages}_{\mathcal{O}_0}(d_1, 2^{3a}; P_0, Q_0)$.
* **First Ciphertext Component:** The intermediate points are masked using the encoded matrix $\mathbf{B}$ to compute $(R_1, S_1)^\top = \mathbf{B}(P_1, Q_1)^\top$.
* **Isogeny $\phi_2$:** A random $3^{2b}$-isogeny $\phi_2$ is computed from the public key's curve $E_A$ to a new curve $E_2$.
* **Second Ciphertext Component:** The masked points from the public key are evaluated through $\phi_2$ and further masked by $\mathbf{B}$ to yield $(R_2, S_2)^\top = \mathbf{B}(\phi_2(R_A), \phi_2(S_A))^\top$.
* **Output:** The final ciphertext encapsulates these elements as $\text{ct} = (E_1, R_1, S_1, E_2, R_2, S_2)$.

### Decryption (Receiver)

* **Initialization & Kani's Criterion:** The receiver begins by setting the combined degrees of the parallel isogeny paths: $N_1 = d_{A,1}d_1$ and $N_2 = 3^{3b}$. Crucially, the system parameters guarantee that $N_1 + N_2 = 2^{3a}$, which perfectly matches the $2^{3a}$-torsion space and strictly satisfies Kani's criterion for the subsequent step.
* **Unmasking Setup:** Using the secret matrix $\mathbf{A}$, the receiver computes the partially unmasked ciphertext points: $(R_2', S_2')^\top = d_1 \mathbf{A}^{-1}(R_2, S_2)^\top$.
* **Kani's Evaluation:** The core of the decryption uses Kani's lemma to navigate the commutative isogeny square. To achieve this, the algorithm constructs a higher-dimensional $(2^{3a}, 2^{3a})$-isogeny originating from the product of the two ciphertext curves, $E_1 \times E_2$. By combining the points $(R_1, S_1)$ from the first curve and the partially unmasked points $(R_2', S_2')$ from the second curve to form the kernel of this product isogeny, the receiver systematically strips away the outer isogeny layers. This geometric projection recovers the target point images $(R_{A,1}, S_{A,1})$ resting on the intermediate secret curve $E_{A,1}$.
* **Matrix Recovery:** Kani's evaluation yields the matrix equation $(R_{A,1}, S_{A,1})^\top = d_1 \mathbf{B}(P_{A,1}, Q_{A,1})^\top$. Because the masking matrix is strictly defined as $\mathbf{B} = \text{diag}(s_B, s_B^{-1})$, this expands into a direct scalar multiplication: $R_{A,1} = [d_1 \cdot s_B] P_{A,1}$. The receiver isolates the unknown scalar $s_B$ by solving this discrete logarithm problem via the $2^{3a}$-Tate pairing, which fully reconstructs $\mathbf{B}$.
* **Message Decoding:** Kani's evaluation recovers the point images up to a curve automorphism (which is $\{\pm 1\}$ for standard curves), yielding a modular representative $s_B$. To resolve the sign ambiguity and step out of the modular ring, the algorithm lifts the value back into a bounded integer: $s_B = \min(s_B, 2^{3a} - s_B)$. This isolates the exact odd integer $s_B \in [1, 2^{3a-1}-1]$ chosen during encoding. Finally, using standard integer arithmetic, the original plaintext message is retrieved: $m = (s_B - 1) / 2$.

## Security Assumptions

The core OW-CPA security of the QFESTA PKE relies on specialized variants of FESTA's distinguishing and computational problems. 

* **Pseudorandomness of `RandIsogImages`:** The foundational assumption assumes that the codomain elliptic curve $E_1$ and its mapped torsion points $(P_1, Q_1)$ produced by `RandIsogImages` are computationally indistinguishable from a tuple drawn uniformly at random from valid configurations.

* **Variant DIST Problem:** The security proof extends this to the public keys themselves, assuming an adversary cannot distinguish the legitimate masked points $(R_A, S_A)$ on $E_A$ from uniformly random torsion points.

* **Hardness of Isogeny Recovery:** Finding the secret isogenies 
($\phi_A, \phi_1, \phi_2$) given the degrees ($d_A, d_1, d_2$) requires $O(2^{\lambda})$ operations classically and $O(2^{\lambda/2})$ operations via quantum attacks (using Grover's algorithm or meet-in-the-middle strategies), satisfying the targeted security levels.

## Progress

TODO
