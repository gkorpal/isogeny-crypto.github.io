---
title: "PIKE"
subtitle: "Pairing-assisted Isogeny-based Key Encryption"
date: 2026-07-13
---

## Overview

PIKE (Pairing-assisted Isogeny-based Key Encryption) is a public key encryption scheme that builds upon the recent ElGamal-type [POKÉ](/schemes/key-establishment/poke.qmd) design framework [@pike]. While POKÉ relies on deriving a shared secret on a higher-dimensional, SIDH-like commutative diagram through basis evaluations and solving discrete logarithms, PIKE modifies this approach by using bilinear pairings to establish the shared secret. This careful integration of pairings preserves post-quantum security while bringing two distinct advantages: it yields faster decryption by bypassing the discrete logarithm step entirely, and it significantly relaxes the required prime form. Consequently, PIKE can operate over smaller prime fields, yielding faster overall runtime performance and competitive compactness compared to other isogeny schemes.

## Scheme Design

Just like POKÉ, the PIKE scheme relies on establishing a commutative diagram between two parties (Alice and Bob) using separate sets of torsion points. 

```{.tikz fig-alt="PIKE commutative square. Alice's phi, of degree q(2^a minus q), maps E_0 to E_A; Bob's psi maps E_0 to E_B and psi' maps E_A to E_AB; phi' from E_B to E_AB factors through a middle curve E_M as phi_2' after phi_1'. E_0 has bases P_0, Q_0 of E_0[2^a], R_0, S_0 of E_0[C], and X_0, Y_0 of E_0[D]. Alice publishes their images under phi scaled by secret scalars alpha_2, beta_2, gamma_C, delta_D; Bob publishes images under psi and psi' scaled by omega_2, 1/omega_2, eta_D and zeta_D."}
\usetikzlibrary{arrows.meta, bending, calc}
\begin{tikzpicture}[
  every node/.style={font=\small},
  arr/.style={-{Stealth}, thick}
]

  % Main square nodess
  \node (E0)  at (0, 0)   {$E_0$};
  \node (EA)  at (9, 0)   {${\color{purple}E_A}$};
  \node (EB)  at (0, -3)  {${\color{blue}E_B}$};
  \node (EM)  at (4.5, -3) {$E_M$};
  \node (EAB) at (9, -3)  {${\color{blue}E_{AB}}$};

  % Arrows
  \draw[arr, magenta] (E0) -- node[pos=0.5, magenta, above=1pt] {$\phi$} node[pos=0.5, below=1pt, magenta, font=\scriptsize] {$\deg \phi = q(2^a - q)$} (EA);
  \draw[arr, brown] (E0) -- node[pos=0.5, brown, left=1pt]  {$\psi$}  (EB);
  \draw[arr, brown] (EA) -- node[pos=0.5, brown, right=1pt] {$\psi'$} (EAB);
  \draw[arr] (EB) -- node[pos=0.5, above] {$\phi_1'$} (EM);
  \draw[arr] (EM) -- node[pos=0.5, above] {$\phi_2'$} (EAB);
  \draw[arr] (EB) to[bend right=15] node[pos=0.5, below] {$\phi' (= \phi_2' \circ \phi_1')$} (EAB);

  % Top-left text block (E0)
  \node[align=left, anchor=south west] at (-1, 0.5) {
    $P_0,Q_0 \in E_0[2^a]$, \\
    $R_0,S_0 \in E_0[C]$, \\
    $X_0,Y_0 \in E_0[D]$
  };

  % Top-right text block (EA)
  \node[align=left, anchor=south west] at (7, 0.5) {
    ${\color{purple}P_A},{\color{purple}Q_A} = [{\color{magenta}\alpha_2}]{\color{magenta}\phi}(P_0),\,[{\color{magenta}\beta_2}]{\color{magenta}\phi}(Q_0)$, \\
    ${\color{purple}R_A},{\color{purple}S_A} = [{\color{magenta}\gamma_C}]{\color{magenta}\phi}(R_0),\,[{\color{magenta}\gamma_C}]{\color{magenta}\phi}(S_0)$, \\
    ${\color{purple}X_A} = [{\color{magenta}\delta_D}]{\color{magenta}\phi}(X_0)$
  };

  % Bottom-left text block (EB)
  \node[align=left] at (-0.5, -4) {
    ${\color{blue}P_B},{\color{blue}Q_B} = [{\color{brown}\omega_2}]{\color{brown}\psi}(P_0),\,[1/{\color{brown}\omega_2}]{\color{brown}\psi}(Q_0)$, \\
    ${\color{blue}Y_B} = [{\color{brown}\eta_D}]{\color{brown}\psi}(Y_0)$
  };

  % Bottom-right text block (EAB)
  \node[align=left] at (10.5, -4) {
    ${\color{blue}P_{AB}},{\color{blue}Q_{AB}} = [{\color{brown}\omega_2}]{\color{brown}\psi'}({\color{purple}P_A}),\,[1/{\color{brown}\omega_2}]{\color{brown}\psi'}({\color{purple}Q_A})$, \\
    ${\color{blue}X_{AB}} = [{\color{brown}\zeta_D}]{\color{brown}\psi'}({\color{purple}X_A})$
  };

\end{tikzpicture}
```

### Public Parameters
The scheme is built on a finite field where the parameters scale strictly with the targeted security parameter $\lambda$.

* **$p$**: A prime chosen such that $2^a C D$ divides $p^2-1$.
    * **$a$**:To resist brute-force message-recovery attacks against the masking nonce, $a$ must be chosen such that $a \approx \lambda$.
    * **$C$**: A smooth integer chosen such that $C \ge 2^{2\lambda}$. Its size is dictated by the need to prevent $O(\sqrt{C})$ meet-in-the-middle attacks against the secret isogeny. 
    * **$D$**: An integer dividing $p^2 - 1$, chosen such that $D \ge 2^\lambda$. This minimum size guarantees $\lambda$-bit resistance against direct brute-force guesses of the shared secret pairing value.
* **$E_0$**: A starting supersingular elliptic curve defined over $\mathbb{F}_{p^2}$ with a known endomorphism ring.
* **$\{P_0, Q_0\}$**: A basis of the $2^a$-torsion subgroup $E_0[2^a]$.
* **$\{R_0, S_0\}$**: A basis of the $C$-torsion subgroup $E_0[C]$.
* **$\{X_0, Y_0\}$**: A basis of the $D$-torsion subgroup $E_0[D]$.
* **$w_0 = e_D(X_0, Y_0)$**: The precomputed Weil pairing value of the $D$-torsion basis, defined over $\mathbb{F}_{p^2}$.
* **$\text{H}$**: A cryptographic hash function modeled as a random oracle. To derive the plaintext pad, it is evaluated with a specific domain-separator prefix as $\text{H}(\text{KDF} \parallel \cdot)$.

The public parameters for PIKE are defined as $\mathsf{pp} = (p, a, C, D, E_0, (P_0, Q_0), (R_0, S_0), (X_0, Y_0), w_0)$. 

### Key Generation (Alice)
The receiver (Alice) computes a secret isogeny and masked basis evaluations to form the public key.

1.  **Secret Prime Selection**: Alice samples a positive integer $q < 2^a$ such that $q(2^a - q)$ is coprime to $2$, $C$, and $D$.
2.  **Secret Isogeny**: She generates a random isogeny $\phi: E_0 \rightarrow E_A$ of degree $q(2^a - q)$ by adapting [`RandIsogImages` algorithm](/schemes/key-establishment/qfesta.qmd#the-randisogimages-algorithm) proposed in QFESTA. 
3.  **Masking Scalars**: Alice randomly samples $\alpha_2, \beta_2 \in (\mathbb{Z}/2^a\mathbb{Z})^\times$, $\gamma_C \in (\mathbb{Z}/C\mathbb{Z})^\times$, and $\delta_D \in (\mathbb{Z}/D\mathbb{Z})^\times$.
4.  **Basis Evaluation**: She evaluates $\phi$ on the torsion bases and masks them using the scalars:
    * $P_A = [\alpha_2]\phi(P_0)$, $Q_A = [\beta_2]\phi(Q_0)$
    * $R_A = [\gamma_C]\phi(R_0)$, $S_A = [\gamma_C]\phi(S_0)$. And $\gamma_C$ is deleted.
    * $X_A = [\delta_D]\phi(X_0)$
5.  **Output**: 
    * Secret Key $\mathsf{sk} = \{q, \alpha_2, \beta_2, \delta_D\}$.
    * Public Key $\mathsf{pk} = \{E_A, P_A, Q_A, R_A, S_A, X_A\}$.

### Encryption (Bob)
The sender (Bob) encrypts a message $\text{msg} \in \{0,1\}^{2\lambda}$ using the public key.

1.  **Nonce Selection**: Bob samples $r_3 \in \mathbb{Z}/C\mathbb{Z}$ uniformly at random, alongside random masking scalars $\omega_2 \in (\mathbb{Z}/2^a\mathbb{Z})^\times$, and $\eta_D, \zeta_D \in (\mathbb{Z}/D\mathbb{Z})^\times$.
2.  **Shared Secret Hash**: Bob computes the plaintext padding $\text{pad} = \text{H}(KDF || tr(w_0^{\eta_D \zeta_D}))$, where $tr$ denotes the trace over $\mathbb{F}_p$ to avoid ambiguity in coordinate transmission.
3.  **Sender Isogenies**: Bob computes a 1-dimensional isogeny $\psi: E_0 \rightarrow E_B$ of degree $C$ with kernel $\langle R_0 + [r_3]S_0 \rangle$. Concurrently, he computes the parallel isogeny $\psi': E_A \rightarrow E_{AB}$ with kernel $\langle R_A + [r_3]S_A \rangle$.
4.  **Masked Evaluations**: Bob evaluates these isogenies on the remaining torsion points:
    * On $E_B$: 
        * $P_B = [\omega_2]\psi(P_0)$, 
        * $Q_B = [1/\omega_2]\psi(Q_0)$, 
        * $Y_B = [\eta_D]\psi(Y_0)$
    * On $E_{AB}$: 
        * $P_{AB} = [\omega_2]\psi'(P_A)$, 
        * $Q_{AB} = [1/\omega_2]\psi'(Q_A)$, 
        * $X_{AB} = [\zeta_D]\psi'(X_A)$
5.  **Output**: The ciphertext $\mathsf{ct} = (E_B, P_B, Q_B, Y_B, E_{AB}, P_{AB}, Q_{AB}, X_{AB}, \text{pad} \oplus \text{msg})$.

### Decryption (Alice)
Alice’s goal is to reconstruct the exact shared pairing value Bob used, $w_0^{\eta_D \zeta_D}$, without knowing Bob's secret scalars ($\eta_D, \zeta_D$). She achieves this by mapping Bob's public points to a "middle" curve and using her own secret key to strip away the mathematical pollution.

1.  **Construct the 2D Isogeny**: Alice uses her secret key ($q, \alpha_2, \beta_2$) alongside the $2^a$-torsion points from the ciphertext ($P_B, Q_B, P_{AB}, Q_{AB}$) to construct a 2-dimensional isogeny $\Phi: E_B \times E_{AB} \rightarrow E_M \times E$. Kani's Lemma guarantees that the kernel of this isogeny is $\langle ([-q]P_B, [1/\alpha_2]P_{AB}), ([-q]Q_B, [1/\beta_2]Q_{AB}) \rangle$. 
2.  **Map to the Middle Curve ($E_M$)**: Alice pushes the $D$-torsion points provided by Bob ($Y_B$ and $X_{AB}$) through this 2-dimensional isogeny. This maps them to a new, shared "middle" curve, $E_M$.
    * $(X_M, \_) = \Phi(O_{E_B}, X_{AB})$
    * $(Y_M, \_) = \Phi(Y_B, O_{E_{AB}})$
3.  **Compute the Polluted Pairing**: Alice calculates the Weil pairing of these two new points on the middle curve: $w = e_D(X_M, Y_M)$. Due to the properties of the commutative diagram, this pairing contains Bob's secret combined with Alice's parameters: 
    $$w = e_D(X_0, Y_0)^{q(2^a - q) C \cdot \delta_D \cdot \eta_D \zeta_D}$$
4.  **Unmasking (Scalar Inversion)**: To strip away her own variables ($q, \delta_D$) and the public constants ($2^a, C$) from the exponent, Alice computes their modular inverse: 
    $$t = [ \delta_D \cdot C \cdot q(2^a - q) ]^{-1} \pmod D$$
    She raises the polluted pairing $w$ to this power $t$, perfectly isolating Bob's shared secret:
    $$w^t = e_D(X_0, Y_0)^{\eta_D \zeta_D} = w_0^{\eta_D \zeta_D}$$
5.  **Message Recovery**: Alice takes the $\mathbb{F}_p$-trace of this recovered value and hashes it to recreate the padding, denoted as $\widetilde{\text{pad}}$. She then XORs this recreated padding against the ciphertext component to read the original message:
    $$\widetilde{\text{pad}} = H(\text{KDF} \parallel tr(w^t))$$
    $$\text{msg} = \widetilde{\text{pad}} \oplus (\text{pad} \oplus \text{msg})$$

## Security Assumptions

PIKE's IND-CPA security reduces to the underlying **Computational-PIKE (C-PIKE)** problem in the random oracle model. 

* **The C-PIKE Problem**: Given the public parameters and the protocol's transmitted tuple $(E_A, P_A, Q_A, R_A, S_A, X_A)$ and $(P_B, Q_B, Y_B, P_{AB}, Q_{AB}, X_{AB})$, an adversary must compute the target pairing value $e_D(X_0, Y_0)^{\eta_D \zeta_D}$. The problem bears heuristic equivalence to [C-LIT-SiGamal](/schemes/key-establishment/litsigamal.qmd) where $X_A, X_B, X_{AB}$ are revealed. However, there is no known one-sided reduction between C-PIKE and  [C-POKÉ](/schemes/key-establishment/poke.qmd#security-assumptions).

* **Resistance to Concrete Attacks**: The core of the C-PIKE problem assumes the hardness of the *Receiver Isogeny Recovery Problem* and the *Sender Isogeny Recovery Problem*. The masking scalars ($\alpha_2, \beta_2, \gamma_C, \delta_D$) are drawn randomly and independently, which neutralizes the vulnerabilities exploited by [SIDH key-recovery attacks](/schemes/key-establishment/sidh.qmd#progress). Furthermore, the scheme resists meet-in-the-middle attacks and variants mapped in FESTA by keeping torsion points evaluated sufficiently masked or restricted.

## Progress

TODO
