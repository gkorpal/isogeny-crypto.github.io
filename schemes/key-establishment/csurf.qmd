---
title: "CSURF"
subtitle: "CSIDH on the surface"
date: 2026-06-26
---

## Overview

The CSURF scheme is a variant of the [CSIDH](/schemes/key-establishment/csidh.qmd) scheme, designed to operate on the "surface" of the supersingular isogeny graph rather than the "floor" [@csurf]. CSURF utilizes supersingular elliptic curves over a finite prime field $\mathbb{F}_p$ (where $p \equiv 3 \pmod 4$) whose endomorphism rings are isomorphic to the maximal order $\mathbb{Z}[(1+\sqrt{-p})/2]$. This is in contrast to original CSIDH, which relies on curves with the non-maximal endomorphism ring $\mathbb{Z}[\sqrt{-p}]$ (the floor).

A key operational advantage of CSURF is unlocked when the prime satisfies $p \equiv 7 \pmod 8$. In this setting, horizontal 2-isogenies can be efficiently computed to evaluate the class group action. This efficiency stems from the fact that computing these 2-isogenies requires little more than a single exponentiation in the base field $\mathbb{F}_p$. Additionally, moving to the surface eliminates the redundant $\mathbb{Z}/3\mathbb{Z}$ factor present in the acting ideal-class group of standard CSIDH, which provides no extra security.

## Scheme Design

### Curve Representation
CSURF relies on a tweaked Montgomery curve representation. The set of valid public keys is defined by the set 
$$S_p^- = \{A \in \mathbb{F}_p \mid y^2 = x^3 + Ax^2 - x \text{ is supersingular}\}$$
This adjusted equation, $y^2 = x^3 + Ax^2 - x$, allows any curve on the surface to be uniquely represented by its coefficient $A$. Crucially, the set $S_p^-$ contains $0$, making the curve $y^2 = x^3 - x$ an ideal, natural starting curve $s_0$ for the scheme.

### Key Exchange

The CSURF scheme models a hard homogeneous space, where a finite commutative group acts freely and transitively on a set. The acting group is the ideal-class group $\mathcal{C}l(\mathbb{Z}[(1+\sqrt{-p})/2])$ acting on the set $S_p^-$ of tweaked Montgomery coefficients.

The steps for a non-interactive key exchange between two parties, Alice and Bob, proceed as follows:

1.  **Public Parameters:** The system establishes a large prime $p \equiv 7 \pmod 8$ constructed as $p = 4 \cdot \prod_{i=1}^n \ell_i - 1$, where $\ell_i$ are small distinct odd primes, alongside the starting prime $\ell_0 = 2$. The base curve coefficient is $E_0 = 0 \in S_p^-$.
2.  **Private Key Generation:** Alice secretely samples a vector of exponents $(e_0, e_1, \dots, e_n)$ from a designated range. This vector represents an ideal class $[\mathfrak{a}] = [\mathfrak{l}_0^{e_0}\mathfrak{l}_1^{e_1} \dots \mathfrak{l}_n^{e_n}]$ in the class group $\mathcal{C}l(\mathbb{Z}[(1+\sqrt{-p})/2])$. For $\ell_0=2$, the exponent $e_0$ can be sampled from a much larger interval because 2-isogenies are very fast to compute. Bob similarly samples his own secret exponent vector to form ideal $[\mathfrak{b}]$.
3.  **Public Key Evaluation:** Alice computes her public key by evaluating the class group action on the starting curve: $E_A = [\mathfrak{a}] E_0$.
    * *Action Evaluation:* To evaluate $[\mathfrak{a}] E_0$, Alice computes a chain of isogenies. Because 2-isogenies are extremely efficient, they are evaluated first without needing to push through points. 
    * For the odd primes $\ell_i$, Alice generates points of order $\ell_i$ and uses tweaked Montgomery ladder arithmetic and Vélu's formulas (requiring just a few sign flips from standard formulas) to compute the odd-degree isogenies and move across the surface graph.
    * Bob performs the same group action evaluation to compute his public key $E_B = [\mathfrak{b}] E_0$.
4.  **Key Exchange:** Alice and Bob exchange their public keys $E_A$ and $E_B$ over a public channel.
5.  **Shared Secret:** Alice computes the shared secret by applying her private group action to Bob's public key: $S = [\mathfrak{a}] E_B$. Bob does the corresponding calculation: $S = [\mathfrak{b}] E_A$. By the commutativity of the class group action, both arrive at the exact same curve coefficient $S \in S_p^-$, which serves as their shared secret.

## Security Assumptions

* **Hard Homogeneous Spaces:** The security of CSURF is rooted in the framework of Hard Homogeneous Spaces originally proposed by [Couveignes](https://eprint.iacr.org/2006/291) and [Rostovtsev–Stolbunov](https://eprint.iacr.org/2006/145). The fundamental security assumption is the hardness of the parallelization problem: given a starting element $s_0$ and elements $s_1, s_2 \in S$, it must be computationally infeasible to find $g_1 g_2 * s_0$ where $s_1 = g_1 * s_0$ and $s_2 = g_2 * s_0$.

* **Quantum Resistance:** Because the action relies on isogenies of elliptic curves rather than standard cyclic group exponentiation, it does not succumb to Shor's polynomial-time quantum algorithm. The most efficient known quantum attack against the hard homogeneous space constructed by CSURF is Kuperberg's algorithm for finding hidden shifts, which operates in subexponential time.

* **The $\mathbb{Z}/3\mathbb{Z}$ Factor and Equivalent Security:** A specific topological quirk of the isogeny graph when $p \equiv 3 \pmod 8$ (the standard CSIDH setting) is the presence of a $\mathbb{Z}/3\mathbb{Z}$ factor in the ideal class group $\mathcal{C}l(\mathbb{Z}[\sqrt{-p}])$. Operating on the surface inherently avoids this redundant factor, matching the security profile of standard CSIDH.

## Progress

TODO
