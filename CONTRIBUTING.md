# Contributing

See also: [README.md](README.md) (build), [MAINTAINING.md](MAINTAINING.md) (maintainers), [Code of Conduct](CODE_OF_CONDUCT.md).

1. [Ways to contribute](#1-ways-to-contribute)
   - [In the browser](#in-the-browser)
2. [Scope](#2-scope)
3. [Setup](#3-setup)
4. [Workflow](#4-workflow)
5. [Adding a scheme page](#5-adding-a-scheme-page)
6. [Rules](#6-rules)
7. [Commits and pull requests](#7-commits-and-pull-requests)
8. [Checklist](#8-checklist)

## Principles

What the wiki's content stands for. The rules below put them into practice; [README.md](README.md#principles) has the principles of the system that builds the site.

1. **Open to humans.** Humans interested in isogeny-based cryptography are welcome to contribute, with or without AI assistance. A free GitHub account is needed to contribute.
2. **Humans are responsible.** Each contributor checks what they write and takes responsibility for it. Contributors' changes go through a pull request, reviewed by a maintainer before it's merged. Neither can catch everything, so readers are asked to report errors.
3. **One paper per scheme.** A scheme is listed once its paper is published at a conference or in a journal: a baseline that screens out unsound proposals, not a proof that the paper is right. Everything on a page except *Progress* comes from that paper, which the page cites. *Progress* records what came later (attacks, fixes, errata, implementations), each with a link to its source.
4. **Linked and compared.** Pages link to the other schemes they build on, differ from or break, and compare with them, so a reader can move through the field as in any wiki. A page links to the other scheme's page rather than citing its paper.
5. **Useful before complete.** What is written has been checked by its contributor; what isn't written yet says `TODO`.
6. **A faithful record.** Broken schemes stay, marked by a banner; attacks are recorded in *Progress*.
7. **Written to be understood.** Clear, correct prose. Diagrams in TikZ, each with a text description, using the shared palette, with color never the only difference.
8. **Free to reuse.** CC BY 4.0. Cite the wiki; each page credits its contributors from the git history.

## 1. Ways to contribute

| Goal | How |
|---|---|
| Report an error | **Report an issue** link on the page, or [open an issue](https://github.com/isogeny-crypto/isogeny-crypto.github.io/issues/new/choose) |
| Fix an error, improve a page, add a *Progress* entry | **Edit this page** link on the page, as in [In the browser](#in-the-browser) |
| Suggest a missing scheme | *Propose a scheme* issue |
| Write a page or a *Progress* section | [In the browser](#in-the-browser), or [§4](#4-workflow)–[§5](#5-adding-a-scheme-page) on your own computer. It helps to [open an issue](https://github.com/isogeny-crypto/isogeny-crypto.github.io/issues/new) first saying what you plan, so no one else starts the same work |

To see what others are working on, look at the [open issues](https://github.com/isogeny-crypto/isogeny-crypto.github.io/issues) and [pull requests](https://github.com/isogeny-crypto/isogeny-crypto.github.io/pulls).

There are two ways to work; use either, or both:

- **In the browser:** nothing to install. Your preview takes about 3 minutes to update after each change.
- **On your own computer:** a one-time install of Pandoc, TeX and a few other tools. Then a preview takes seconds, and long pages and diagrams are easier to write.

## In the browser

Every change can be made in a web browser, with nothing to install. You change your own copy of the wiki on GitHub (your *fork*), check the result on your own preview site if you set one up, and then ask for the change to be taken into the wiki (a *pull request*). A maintainer reviews it and merges it. [GitHub's glossary](https://docs.github.com/en/get-started/learning-about-github/github-glossary) explains GitHub's words.

### One-time setup

Optional. It gives you your own preview site, where you see your change as the wiki will show it, maths and diagrams included, before you send it. It takes six steps, once. Without it you can still make changes: the pull request's checks say whether your change builds, but you don't see it. To skip it, sign in to GitHub and go to *Make a change*.

1. Sign in to [GitHub](https://github.com/), or create a free account.
2. Open the [wiki's repository](https://github.com/isogeny-crypto/isogeny-crypto.github.io) and click **Fork** (top right). On the next page, click **Create fork** (bottom right), leaving everything as it is. Your fork is at `https://github.com/YOUR-USERNAME/isogeny-crypto.github.io`.
3. Click the **Actions** tab, then the green button **I understand my workflows, go ahead and enable them**. This lets your fork build the site.
4. Click the **Settings** tab, then **Pages** in the list on the left. Under *Source*, click **Deploy from a branch** and choose **GitHub Actions**. It saves by itself. Leave the rest of the page alone: the wiki has its own workflow, so don't click **Configure**.
5. Build your preview once: click the **Actions** tab, then **Build** in the list on the left. Click **Run workflow** (top right), then **Run workflow** again in the box that opens. The run appears in the list (reload the page if it doesn't) and takes about 3 minutes. When it shows a green tick, your preview is at `https://YOUR-USERNAME.github.io/isogeny-crypto.github.io/`.
6. Click the **Settings** tab, then **Environments** in the list on the left, then **github-pages**. Scroll down to *Deployment branches and tags*, click **Selected branches and tags** (on its right) and choose **No restriction**. It saves by itself. This lets your preview show your changes.

### Make a change

1. On the wiki, open the page and click **Edit this page**. GitHub opens the file in its editor and says that your change will go to a new branch in your fork. That is what should happen. If GitHub asks you to fork the repository first, click **Fork this repository**.

   If you have write access to the wiki's repository (maintainers do), GitHub would change the wiki itself instead. Open the file in your fork: in the editor's address, replace `isogeny-crypto/isogeny-crypto.github.io` with `YOUR-USERNAME/isogeny-crypto.github.io`.
2. Make the change. The **Preview** tab shows the text roughly; the maths and the diagrams appear only on your preview site.
3. Click **Commit changes...** (top right). Replace the message with a short one saying what the change does, such as `Fix degree of phi in QFESTA keygen`. If GitHub offers a choice, choose **Create a new branch for this commit and start a pull request**. Click **Propose changes**. GitHub saves the change on a new branch in your fork, named like `YOUR-USERNAME-patch-1` (any name works), and shows a page called *Comparing changes*. Don't click **Create pull request** there yet. If you did *One-time setup*, check your preview first; if not, go to *Open a pull request*.
4. To change another file as part of the same change, open your fork, choose your branch (`YOUR-USERNAME-patch-1`) in the branch menu at the top left, open the file, click the pencil (**Edit**), and commit to that branch. To add a file, click **Add file** on your branch, then **Create new file**.

### Check your preview

Only if you did *One-time setup*.

1. Each change starts a build in your fork. Open your fork's **Actions** tab and the newest **Build** run: a turning circle means it is running, a green tick that it passed and your preview is updated, a red cross that a check failed.
2. If it failed, click the run and scroll down to *What to fix*. Each problem there says where it is (the file, and the line), the **Error** (what causes it) and the **Fix** (how to make it go away). The same problems are listed again at the bottom, under *Annotations*. Make the fix on the same branch, and a new build starts.
3. When it passes, open your preview, `https://YOUR-USERNAME.github.io/isogeny-crypto.github.io/` (reload if it shows the old page), and check your change in light and dark mode. Your preview shows the branch that built last: after a change on another branch, it shows that one. To see this branch again, open its newest **Build** run and click **Re-run all jobs**.

If something goes wrong:

- **No Build run appears** in the **Actions** tab: Actions are off in your fork. Do step 3 of *One-time setup*.
- **Build passes but Deploy fails** with *Branch "YOUR-BRANCH" is not allowed to deploy to github-pages due to environment protection rules* (under *Annotations*, at the bottom of the run's page): do step 6 of *One-time setup*, then click **Re-run all jobs** (top right of the run's page).
- **Deploy fails for another reason:** the run's Summary says what to check.

### Open a pull request

1. Open your fork's main page and choose your branch in the branch menu (top left). Click **Contribute**, then **Open pull request**. Check the row at the top: it reads *base repository: isogeny-crypto/isogeny-crypto.github.io* and *base: main*, then your fork and your branch.
2. **Title:** GitHub suggests one from your branch's name, such as *Gkorpal patch 1*. Replace it with what the change does, as in your commit message.
3. **Description:** GitHub fills it in from a form. Write the **Change** in a sentence and the **Source** (the paper, such as `ePrint 2024/760`). Tick a box by writing `[x]` in place of `[ ]`, and only when it is true. When the pull request is merged, the title and description become the change's record in the wiki's history.
4. Click **Create pull request**. Two checks run: **Build**, as in your fork, and **Authorship**, which checks that the change is yours. It fails on a `Co-authored-by:` line or a "Generated with" line in a commit message, the title or the description (see [AI tools](#610-ai-tools)). On your first pull request, the checks wait until a maintainer lets them run.

### Review and merge

- A maintainer reads the change against the paper, builds it on their own computer to see the pages, and may comment or ask for changes. Your preview is for you: the review doesn't need it. Make them on the same branch, as in step 4 of *Make a change*: the pull request and your preview update by themselves. Reply to each comment, so the maintainer knows it's done.
- When it's ready, the maintainer merges it (squashed into one change), and it appears on the wiki a few minutes later. GitHub then offers to delete your branch: do.
- If you're stuck, say so in a comment on the pull request, or [open an issue](https://github.com/isogeny-crypto/isogeny-crypto.github.io/issues/new). An unfinished pull request is fine.

### Before your next change

Bring your fork up to date: on its main page, click **Sync fork → Update branch**. Then start again at *Make a change*.

## 2. Scope

The wiki covers isogeny-based **key establishment** (key exchange, PKE, KEM, updatable encryption, PAKE, …) and **signature** schemes (including identification protocols and ring, threshold, blind, adaptor, and designated-verifier signatures). A scheme qualifies if it is:

1. **Peer-reviewed:** published at a conference or in a journal. An ePrint alone doesn't qualify.
2. **Named** by its paper. A scheme its paper doesn't name is listed by its authors' initials, as the literature cites it (JS, GPS, BDKLP).
3. **New or modified:** named variants count (e.g. AprèsSQI). Attacks, implementations and fixes don't; they go in the scheme's [*Progress*](#66-progress-sections) section.

Each scheme gets one page. When one paper introduces several schemes, each gets its own page, and they share one BibTeX entry. For other primitives (hash functions, VDFs, …), open an issue first.

## 3. Setup

Prerequisites: [README → Prerequisites](README.md#prerequisites).

```bash
gh repo fork isogeny-crypto/isogeny-crypto.github.io --clone=false   # or "Fork" on GitHub
git clone https://github.com/<you>/isogeny-crypto.github.io.git
cd isogeny-crypto.github.io
git remote add upstream https://github.com/isogeny-crypto/isogeny-crypto.github.io.git
npm ci
```

## 4. Workflow

One branch per contribution. Never commit to `main`.

```bash
git switch main && git pull upstream main        # start up to date
git switch -c add-sidh-um                        # branch: add-…, fix-…, progress-…
npm run preview                                  # live preview (shows drafts)
npm run lint                                     # quick rule check while writing
npm test                                         # everything CI checks; run before pushing
git add <files>                                  # by name, not `git add .`
git commit -m "Add SIDH UM key-establishment page"
git push -u origin add-sidh-um                   # then open the PR from the printed link
```

- **The PR:** fill in the template, as [In the browser](#open-a-pull-request) explains. CI lints, builds, and checks links. Each push to your fork also updates your preview site, once it is set up as in [In the browser](#one-time-setup).
- **Review changes:** commit and push to the same branch.
- **Conflicts:** `git fetch upstream && git rebase upstream/main`, fix the conflicts, then `git push --force-with-lease`.
- **After merging:** `git switch main && git pull upstream main && git branch -d <branch>`.

## 5. Adding a scheme page

Running example: **Updatable FESTA** ([ePrint 2026/1014](https://eprint.iacr.org/2026/1014)). The scripts do the bookkeeping, so you can spend your time on the content.

1. **Paper:** work from the paper that introduces the scheme (the proceedings version, or the latest ePrint revision).
2. **List it**, if the home page doesn't already: one command writes its `references.bib` entry (from Crossref, or the ePrint if the proceedings aren't out) and its `schemes.yml` line.
   ```bash
   make add-scheme ARGS='2026/1014 "Updatable FESTA" --list key-establishment --disc "torsion=50 quaternion=50"'
   ```
   Use the name exactly as the paper writes it, and choose the disc as in [§6.7](#67-home-page-lists). Add `--dry-run` to see the result first. Then check the entry against the paper.
3. **Page:** create it from the template, with the title, date and citation key filled in:
   ```bash
   npm run new-page -- "Updatable FESTA"     # → schemes/key-establishment/updatablefesta.qmd
   ```
   Write it following [§6](#6-rules), and delete the template comments. `npm run preview` shows it as you write; the home page links to it by itself.
4. **Publish:** delete `draft: true` once Overview, Scheme Design and Security Assumptions are complete. Until then the page is hidden from the site, and links to it show as plain text.

Run `npm test` before you push: it does everything CI does. Its messages say what to change.

## 6. Rules

### 6.1 Page structure

These `##` sections, in this order:

| Section | Content |
|---|---|
| **Overview** | **One paragraph**, plain English: the problem, what the scheme builds on, and its key idea. Cites the introducing paper. |
| **Scheme Design** | The algorithms in the paper's order and with its names, as `###` subsections. Key establishment: parameters → keygen → encrypt/encapsulate → decrypt/decapsulate. Signatures: parameters → keygen → identification protocol → sign → verify, naming the transform used (Fiat–Shamir, …). |
| **Security Assumptions** | Theory only: the security notion proved (e.g. IND-CPA, sEUF-CMA in the QROM), then one bullet per hardness assumption with its **name**, a precise statement, and whether it is **new** or **borrowed**. A borrowed assumption links to the wiki page of the scheme that introduced it (`…/<scheme>.qmd#security-assumptions`). If that scheme has no page yet, create a draft for it ([§5](#5-adding-a-scheme-page), step 3) and link that. No attack costs, parameter conditions, or implementation remarks: attacks belong in *Progress*, and parameter conditions in *Scheme Design*. |
| **Progress** | As in [§6.6](#66-progress-sections). `TODO` is acceptable. |

- **Frontmatter:** `title` is the name exactly as the paper writes it. `subtitle` is the name's expansion as the paper writes it (e.g. `binary SIDH`). `date` is the date the page was created (`YYYY-MM-DD`).
- **Broken schemes:** don't add a banner. A page whose `schemes.yml` line has `broken: YEAR` gets *Broken in YEAR: see Progress.* above its Overview automatically.
- **Don't add** `#` headings, hand-numbered headings, or a *References* section; all three are generated.

### 6.2 Writing

- Write for researchers. Every claim must be **traceable to a cited paper**. Never guess; leave the point out or write `TODO`.
- **Define every symbol before first use.** Keep the paper's notation.
- Use a neutral tone. No *novel*, *groundbreaking*, *elegant*. Quote comparisons as the paper states them.
- Spell out each acronym on first use: *indistinguishability under chosen-ciphertext attack (IND-CCA)*.
- Parties: Alice/Bob for key establishment, prover/verifier for identification, signer/verifier for signatures.
- **No emoji** anywhere: pages, docs, code, comments, commit messages, issues, PRs.

### 6.3 Maths and diagrams

- MathJax only, for screen-reader accessibility: `$…$` inline, `$$…$$` display. No images of equations, and don't override `html-math-method`.
- Diagrams are optional. Add one only when the paper has a figure illustrating the protocol and it helps the reader.
- Diagrams are ` ```{.tikz fig-alt="…"} ` blocks (syntax in [README](README.md#tikz)). `fig-alt` is required: a one- or two-sentence description for screen readers.
- In TikZ, write symbols as the text does (`\mathfrak` works), and put every library in a single `\usetikzlibrary{…}` line.
- Redraw the paper's figure faithfully. Don't rely on color alone, because dark mode inverts it.

### 6.4 Links and citations

- Cite with `[@key]` or `[@key1; @key2]`.
- Link wiki pages by absolute path: `[FESTA](/schemes/key-establishment/festa.qmd)`. To link a section, add its anchor (the heading in lowercase, spaces → hyphens): `…/csidh.qmd#security-assumptions`.
- Couveignes and Rostovtsev–Stolbunov have no wiki pages, so always link their ePrints: `[Couveignes](https://eprint.iacr.org/2006/291)`, `[Rostovtsev–Stolbunov](https://eprint.iacr.org/2006/145)`.

### 6.5 Bibliography

`references.bib` holds **only papers that introduce a scheme in `schemes.yml`**; follow-up work is linked directly ([§6.6](#66-progress-sections)). `npm run add-scheme` writes new entries in this form, so you rarely edit the file by hand. Three commands keep it consistent:

| Command | Does |
|---|---|
| `npm run format` | Applies the layout, including the braces around titles |
| `npm run verify-bib -- --fix` | Compares entries with Crossref (the published version) and applies the safe fixes: DOI, missing pages/volume/number, capitalization. It lists anything else for you to decide. CI runs it, as advice, on the entries a PR changes. |
| `npm run lint` | Checks everything else, including that every entry is used in `schemes.yml` |

- **Key:** the scheme name in lowercase letters and digits (`poke`, `ksidh`). A paper introducing several schemes has one entry with a joint key (`msidh-mdsidh`).
- **Order:** by year. A new entry goes after the existing entries with the same year.
- **Types:** `@inproceedings` needs `booktitle`; `@article` needs `journal`. Both need `author`, `title`, `year`, and `url`.
- **Venues:** short names (`CRYPTO`, `EUROCRYPT`, `PKC`, …). Put volume and number in their own fields.
- **Year:** the conference year, even if the proceedings appeared later. For journals, the publication year.
- **Authors:** as Crossref lists them, in "First Last" order, with accented letters as Unicode (`Péter`, not `P{\'e}ter`).
- **Title:** as Crossref writes it, capitalization included. Don't add braces: `npm run format` wraps each title in one pair (`title = {{...}}`), so it renders exactly as written instead of being lowercased by Pandoc.
- **URL:** the IACR ePrint page if there is one, otherwise the DOI link. The lint flags duplicate URLs and DOIs.
- **DOI:** the bare DOI of the published version (`doi = {10.1007/978-3-030-03332-3_15}`). For a paper accepted but not yet in proceedings, leave it out; once the proceedings appear, `npm run verify-bib -- --fix <key>` adds it with the pages.

### 6.6 Progress sections

What happened after publication: attacks, security analyses, fixes, parameter changes, and performance improvements. Leave out papers that merely cite the scheme, and surveys.

```markdown
- **2022**: Polynomial-time key recovery for all SIDH parameter sets ([ePrint 2022/975](https://eprint.iacr.org/2022/975)).
```

- One bullet per paper, oldest first. The year is when the result was first made public (usually its ePrint year); within a year, order by ePrint number.
- One neutral sentence per bullet.
- **Link the paper directly**, not with a citation: `([ePrint YYYY/NNNN](https://eprint.iacr.org/YYYY/NNNN))`, or the DOI if there is no ePrint. Follow-up papers don't go in `references.bib`. If the result is itself a listed scheme, link its wiki page and cite its entry: `[M-SIDH](/schemes/key-establishment/msidh.qmd) [@msidh-mdsidh]`.
- A breaking attack **must** be listed.
- Until the section is written: `TODO`, or `TODO: ePrint 2019/890, 2023/779.` listing papers to cover. Further lines starting `TODO: ` may carry reminders for whoever writes the section.

### 6.7 Home-page lists

`schemes.yml` lists **every** in-scope scheme, with or without a page, one line each. The home-page lists are built from it when the site renders, so `index.qmd` holds no scheme lines:

```yaml
key-establishment:
  - {name: SIDH, bib: sidh, disc: torsion=100, broken: 2022}
  - {name: $k$-SIDH, bib: ksidh, disc: torsion=100, broken: 2022}
  - {name: CSIDH, bib: csidh, disc: group-action=100}
```

The home page shows these as `● SIDH (2011–2022)`. The year comes from the `references.bib` entry, and the name links to `schemes/<list>/<name>.qmd` once that page exists.

- **List:** `key-establishment` for key exchange, PKE, KEM, etc.; `digital-signature` for signatures and identification protocols.
- **`name`:** exactly as the paper writes it (`POKÉ`, `$\Pi$-CSIDH`). Markdown and `$maths$` work; values aren't quoted, and can't contain commas, braces or brackets.
- **`bib`:** the `references.bib` key ([§6.5](#65-bibliography)). Add the entry in the same PR.
- **`broken`** (optional): the year of an attack that no parameter change can fix, i.e. the year it became public. It shows as a year range on the home page and as a banner on the scheme's page. Attacks that are fixable go in *Progress*, not here.
- **Order:** the home page sorts by year and keeps the file order within a year, so append a new line at the end of its list (`npm run add-scheme` does this).
- **`disc`:** each technique's share of the scheme, as percentages summing to 100 (e.g. `torsion=100`, `torsion=50 quaternion=50`):
  - `torsion` **torsion points:** publishes or relies on images of torsion points under secret isogenies (SIDH-style, higher-dimensional/Kani).
  - `quaternion` **quaternion algebra:** computes with quaternion orders and ideals via the Deuring correspondence (KLPT, ideal-to-isogeny).
  - `group-action` **group action:** built on a commutative class-group action (CSIDH, CSURF, SCALLOP).

  Write it as `torsion=50 quaternion=50`, with any of these techniques. If you're unsure which apply, ask in the PR; maintainers decide. A new technique is added by the maintainers: its list is `TECHNIQUES` in `site/filters/discs.lua`, which says what else it needs.

### 6.8 Other home-page links

*Getting Started* and community links must be **freely accessible** (books, theses, school recordings or materials, open recurring events), listed chronologically. Maintainers decide what to include.

### 6.9 Don't edit

- Generated (gitignored): `docs/`, `.contributors/`, `.tikz-cache/`, `.quarto/`, `.cache/`.
- Infrastructure (`_quarto.yml`, `scripts/`, `.github/`): open an issue first.

### 6.10 AI tools

Allowed, but **you are the author**: verify every statement against the paper. Don't commit prompts, agent configuration, or downloaded papers.

## 7. Commits and pull requests

- One scheme or fix per PR.
- Imperative commit messages: `Add PIKE key-establishment page`, `Fix degree of phi in QFESTA keygen`. Not `update` or `typos`.
- A PR is merged after maintainer approval and green CI, usually squashed.

## 8. Checklist

`npm test` checks the mechanical rules. You check the rest:

- [ ] `npm test` passes: lint shows 0 errors and no warnings for your files, and no `diff` for your `references.bib` entries (`npm run verify-bib -- --fix <key>` fixes the rest).
- [ ] Every claim is traceable to a cited paper, and every symbol is defined before use.
- [ ] Assumptions are theory only, marked new or borrowed, and borrowed ones link to their wiki page.
- [ ] Every diagram has meaningful `fig-alt` text and matches the paper.
- [ ] Any new `schemes.yml` line has the right list, name and disc.
- [ ] The preview looks right in light and dark mode.
- [ ] Only this scheme's files are changed: the page, `references.bib`, and `schemes.yml`.

---

Contributions are licensed under [CC BY 4.0](LICENSE). Contributors are credited automatically on each page they edit.
