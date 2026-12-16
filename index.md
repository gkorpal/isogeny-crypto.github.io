---
title: "Isogeny-based Cryptography Wiki"
subtitle: "A collaborative, accessible reference for isogeny-based cryptographic schemes."
---

Welcome to the **Isogeny-based Cryptography Wiki**. This site serves as a repository of knowledge detailing post-quantum cryptographic schemes built on the hardness of finding isogenies between elliptic curves.

## Getting Started

Readers new to cryptographic schemes can start with [Mike Rosulek's book](https://joyofcryptography.com/), and with [Steven Galbraith's book](https://www.math.auckland.ac.nz/~sgal018/crypto-book/crypto-book.html) for the underlying mathematics. PhD theses in this area, such as those in [this list](https://github.com/GiacomoPope/maths-theses) curated by Giacomo Pope, are another way in.

For lectures, past schools have recordings and notes: [Bristol 2020](https://isogenyschool2020.co.uk/schedule/), [ANTS 2020](https://www.youtube.com/@ANTSSummerSchool/videos), [PCMI 2022](https://www.youtube.com/playlist?list=PLldN_DpkXL3amFV76Dmimhbrm0MYa4d32), [IPAM 2022](https://www.youtube.com/playlist?list=PLHyI3Fbmv0SdibCMJcJFBZPARwec6fPnQ), [VaNTAGe 2022](https://www.youtube.com/playlist?list=PLo3uxbU5v05z8XnaEeNYI_xbn_IrvgLvJ), [CIMPA 2024](https://www.youtube.com/playlist?list=PLLxG_np9o-2fSsZcOq0woYWBxbiSFy1qI), [SLMath 2024](https://www.slmath.org/summer-schools/1068#schedule_notes), [PQCSA 2025](https://www.youtube.com/playlist?list=PLiHaXFHjrqYcvzIxFEo118XCzxI-KSctT), and [AWS 2026](https://swc-math.github.io/aws/2026/index.html).

To meet the community, readers can join activities such as the [Isogeny Club](https://isogeny.club/), [Leuven Isogeny Days](https://www.esat.kuleuven.be/cosic/projects/isocrypt/workshops/), [BIRS workshops](https://www.birs.ca/events/2025/5-day-workshops/25w5500), [BRISONS](https://brisons.github.io/) and [Swissogeny Day](https://swissogeny.github.io/).

## Cryptographic Schemes

This wiki aims to cover all peer-reviewed isogeny-based key establishment schemes (NIKE, PKE, KEM, UPKE, etc.) and digital signature schemes (blind, ring, adaptor, group, etc.). A name without a link has no page yet; a year range such as (2011–2022) gives the year a scheme was published and the year it was broken. 

**Legend:** []{.disc-legend}. 

Each disc shows a scheme's share of each technique.

:::: {.columns}
::: {.column width="50%"}
### Key Establishment

::: {.scheme-list list="key-establishment"}
:::
:::

::: {.column width="50%"}
### Digital Signature

::: {.scheme-list list="digital-signature"}
:::
:::

::::


## Contributing

This wiki is maintained by the **isogeny-crypto** organization. Humans interested in isogeny-based cryptography are welcome to contribute, with or without AI assistance; a free GitHub account is all it takes to start. Each contributor checks their work and takes responsibility for it.

- **Spotted an error?** Use the *Report an issue* link on any page, or fix it yourself with *Edit this page*. Both links are in the right-hand column, or at the end of the page on a narrow screen.
- **Want to write up a scheme?** Any scheme listed above without a link is waiting for a page. It helps to open an issue first saying which one you plan to write, so no one else starts the same page.

The [contributing guide](https://github.com/isogeny-crypto/isogeny-crypto.github.io/blob/main/CONTRIBUTING.md) walks through every kind of change step by step, from a one-line fix to a new page, in the browser or on your own computer.
