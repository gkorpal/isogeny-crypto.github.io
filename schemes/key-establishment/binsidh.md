---
title: "binSIDH"
subtitle: "binary SIDH"
date: 2026-07-09
---

## Overview

The binSIDH scheme is designed to provide a secure and efficient isogeny-based key exchange in the wake of the polynomial-time key-recovery attacks that broke the original [SIDH](/schemes/key-establishment/sidh.qmd) scheme [@binsidh-tersidh]. Originally, SIDH required revealing the images of torsion points to enable parties to compute parallel isogenies and arrive at a shared secret, but this extra torsion information was ultimately exploited to recover the secret isogeny. To circumvent these attacks without sacrificing the efficiency of SIDH too heavily, binSIDH introduces the concept of "artificially oriented curves." By equipping an elliptic curve with a pair of cyclic disjoint subgroups (an artificial orientation), the scheme limits the set of allowable isogenies and restricts the revealed information strictly to the push-forwards of these orientations. This formulation interpolates between the original SIDH and group-action based schemes (like [CSIDH](/schemes/key-establishment/csidh.qmd)), revealing sufficiently less information to prevent the known torsion-based attacks while preserving the parallel isogeny structure necessary for a Diffie-Hellman-like key agreement.

## Scheme Design

The binSIDH scheme restricts computations to full-degree artificially oriented isogenies. Below is a detailed walkthrough of the scheme setup, key generation, and shared key derivation.

### Setup

The public parameters are generated as follows:

* **$\lambda$**: The security parameter (e.g., 128, 192, 256) that dictates the targeted security level. 
* **$t$**: An integer depending on $\lambda$, representing the number of distinct prime factors required to achieve the desired security.
* **$l_i, q_i$**: Small, distinct prime numbers for $i \in \{1, \dots, t\}$.
* **$A, B$**: Coprime integers where $A = \prod_{i=1}^t l_i$ and $B = \prod_{i=1}^t q_i$. $A$ dictates the degree of Alice's isogenies, while $B$ dictates Bob's. The values are chosen such that $A \approx B \approx \sqrt{p}$.
* **$f$**: A small cofactor used to ensure the resulting $p$ is a valid prime.
* **$p$**: A large prime of the form $p = ABf - 1$.
* **$E_0$**: A starting supersingular elliptic curve defined over $\mathbb{F}_{p^2}$ with cardinality $\#E_0(\mathbb{F}_{p^2}) = (p+1)^2$. To avoid special endomorphism ring properties that could lead to attacks, this curve should be generated via a uniformly random walk.
* **$\mathfrak{A}, \mathfrak{B}$**: Artificial orientations on $E_0$. Specifically, the artificial $A$-orientation is defined as $\mathfrak{A} = (G_1, G_2)$, where $G_1, G_2 \subset E_0[A]$ are cyclic disjoint subgroups of order $A$. The artificial $B$-orientation is similarly defined as $\mathfrak{B} = (H_1, H_2)$, a pair of cyclic disjoint subgroups of order $B$.

The globally public parameters are $(E_0, p, A, B, \mathfrak{A}, \mathfrak{B})$.

### Key Generation

Both parties independently sample random secret vectors that dictate the specific subgroups used to construct their secret isogenies. 

**Alice:**

1. Samples a secret vector $\mathbf{a}$ uniformly at random from $\{1, 2\}^t$. 
2. Decomposes her artificial $A$-orientation $\mathfrak{A} = (G_1, G_2)$. Since $G_1$ and $G_2$ are cyclic groups of order $A = \prod_{i=1}^t l_i$, they can be written as the direct sum of their prime-order components: $G_1 = G_1^1 \oplus \dots \oplus G_1^t$ and $G_2 = G_2^1 \oplus \dots \oplus G_2^t$, where each $G_1^i$ and $G_2^i$ has order $l_i$.
3. Constructs the $\mathfrak{A}$-isogeny $\phi_A : E_0 \to E_A$ of degree $A$. The kernel of $\phi_A$ is strictly dictated by the vector $\mathbf{a}$: for each $i$-th prime factor $l_i$, she selects the kernel component from either $G_1^i$ (if $\mathbf{a}_i = 1$) or $G_2^i$ (if $\mathbf{a}_i = 2$). Formally, $\ker \phi_A = \langle G_{\mathbf{a}_1}^1, G_{\mathbf{a}_2}^2, \dots, G_{\mathbf{a}_t}^t \rangle$.
4. Computes the image of Bob's artificial $B$-orientation $\mathfrak{B}$ under her isogeny. This is simply the evaluation of $\phi_A$ on the subgroups of $\mathfrak{B}$, yielding $\mathfrak{B}' = \phi_A(\mathfrak{B}) = (\phi_A(H_1),\phi_A(H_2))$.
5. Alice's secret key is $\mathbf{a}$ and her public key is $(E_A, \mathfrak{B}')$.

**Bob:**

1. Samples a secret vector $\mathbf{b}$ uniformly at random from $\{1, 2\}^t$.
2. Decomposes his artificial $B$-orientation $\mathfrak{B} = (H_1, H_2)$ into its prime-order components $H_1^i$ and $H_2^i$ of order $q_i$.
3. Constructs the $\mathfrak{B}$-isogeny $\phi_B : E_0 \to E_B$ of degree $B$. The kernel is chosen from $\mathfrak{B}$ according to the vector $\mathbf{b}$, such that $\ker \phi_B = \langle H_{\mathbf{b}_1}^1, H_{\mathbf{b}_2}^2, \dots, H_{\mathbf{b}_t}^t \rangle$.
4. Computes the image of Alice's artificial $A$-orientation $\mathfrak{A}$ under his isogeny, yielding $\mathfrak{A}' = \phi_B(\mathfrak{A})$.
5. Bob's secret key is $\mathbf{b}$ and his public key is $(E_B, \mathfrak{A}')$.

### Shared Key Computation

Upon exchanging public keys, the parties compute their parallel isogenies to arrive at a common curve.

**Alice:**

1. Receives Bob's public key $(E_B, \mathfrak{A}')$. She verifies that $\mathfrak{A}'$ is indeed a valid artificial $A$-orientation on $E_B$; if not, she aborts.
2. She computes the $\mathfrak{A}'$-isogeny $\phi_A' : E_B \to E_{BA}$ of degree $A$, defined by her secret vector $\mathbf{a}$.
3. Her shared key is the $j$-invariant of the resulting curve, $j(E_{BA})$.

**Bob:**

1. Receives Alice's public key $(E_A, \mathfrak{B}')$. He verifies that $\mathfrak{B}'$ is a valid artificial $B$-orientation on $E_A$; if not, he aborts.
2. He computes the $\mathfrak{B}'$-isogeny $\phi_B' : E_A \to E_{AB}$ of degree $B$, defined by his secret vector $\mathbf{b}$.
3. His shared key is the $j$-invariant of the resulting curve, $j(E_{AB})$.

Due to the structure of parallel isogenies over artificially oriented curves, the resulting codomain curves $E_{AB}$ and $E_{BA}$ are isomorphic, ensuring $j(E_{AB}) = j(E_{BA})$.

## Security Assumptions

The security of binSIDH relies on a set of computational problems related to artificially oriented curves, some of which are generalizations of recently introduced isogeny problems. 

1. **Supersingular Isogeny Problem for artificially A-oriented curves (SSIP-A)**: Given an artificially $A$-oriented curve $(E, \mathfrak{A})$, a codomain curve $E'$, the image orientation $\mathfrak{A}'$, and a degree $B$, compute the isogeny of degree $B$ connecting them. This is a generalization of the CIST problem previously introduced in the [FESTA](/schemes/key-establishment/festa.qmd#security-assumptions) cryptosystem.

2. **Artificially Oriented Isogeny Problem (AOIP)**: Given a starting curve $E$ with an artificial $A$-orientation $\mathfrak{A}$ and an artificial $B$-orientation $\mathfrak{B}$, along with the codomain curve $E'$ and the image orientation $\mathfrak{A}'$, compute the cyclic $B$-isogeny. 

3. **Artificially Oriented Computational Diffie-Hellman (AO-CDH)**: Given the initial public parameters and the two public keys $(E_A, \phi_A(\mathfrak{B}))$ and $(E_B, \phi_B(\mathfrak{A}))$, compute the shared invariant $j(E_{AB})$.

## Progress

TODO: ePrint 2026/032.
