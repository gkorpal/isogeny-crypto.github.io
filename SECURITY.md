# Security

## Reporting a vulnerability

Report it privately: on the repository's *Security* tab, choose **Report a vulnerability** ([direct link](https://github.com/isogeny-crypto/isogeny-crypto.github.io/security/advisories/new)). Don't open a public issue or pull request for it. Say what you found, how to reproduce it, and what it could lead to.

The wiki is run by volunteers. A maintainer replies as soon as they can, fixes the problem, and credits you when the fix is published, unless you'd rather not be named.

An error in a page's content is not a vulnerability: use *Report an issue* on the page.

## Threat model

What the wiki protects, who might attack it, and what defends each way in. It is public, as the code it describes is: the wiki's security must not depend on keeping its defenses secret. A weakness found and not yet fixed is reported privately, as above, and written down only once fixed. The maintainers review this model each December, and whenever a change touches an entry point below.

### What is protected

1. **Readers.** What the site shows and runs at `isogeny-crypto.github.io`: it serves only reviewed content and the wiki's own small script, and loads nothing from other sites.
2. **The repository and its publishing.** `main`, the deployment of the site, and the tokens CI uses for them.
3. **The machines that build changes.** CI's runners, and the computer of anyone who builds a change made by someone else, as a maintainer does when reviewing a pull request locally.
4. **The content and its history.** What the pages say, who is credited for it, and the record of every change.

### Who might attack

- **A contributor** who sends harmful content in a pull request, or an AI agent acting for someone.
- **Automated scanners** that look for weak workflows in public repositories.
- **A compromised dependency:** a package, a GitHub action, or a tool.
- **Someone who tries to mislead a reviewer,** or the AI assistant a reviewer uses: instructions hidden in a pull request's text, invisible or look-alike characters, or plausible but wrong mathematics.

### Ways in, and their defenses

| Way in | What could go wrong | Defenses |
|---|---|---|
| A page's Markdown | A script, a frame, an event handler or a `javascript:` link published on the site; a page that loads something from another site | Pages are read without raw HTML, so HTML in a page shows as text. After the build, an allowlist check of every page accepts only the elements and attributes Pandoc and the template write, `<script>` only where the template puts it, no `on…` attributes, only `http`, `https`, `mailto`, relative and `#` links, and nothing loaded from another site, not even an image (`site/tests/test_html.py`). Behind it, every page carries a Content-Security-Policy that lets browsers run only `site.js` and the template's theme line, by its hash, and load only the site's own files. |
| A diagram's TikZ | TeX reading or writing files, or running a command, on CI or on a reviewer's computer; SVG output carrying a script or a style; a diagram that never finishes, or draws a huge SVG | LaTeX runs with shell escape off and `openin_any=p` and `openout_any=p`, in its own temporary folder, and the build stops if the log shows a command run. The SVG passes an allowlist of elements, attributes and values before it is cached and again when it is read from the cache; one over 1 MB is refused first. A page's build is stopped after `PAGE_TIME_LIMIT` seconds (60), with LaTeX and dvisvgm, and every CI job has a time limit. Tests prove each protection (`site/tests/diagrams/`). |
| `references.bib`, `schemes.yml`, a page's frontmatter | Input that breaks the build, takes very long to check, or becomes markup; YAML that expands without end (aliases), or sets what the template shows | Pandoc reads no YAML from pages: `build.py` reads the frontmatter itself (only `title`, `subtitle` and `date`, one plain line each) and gives Pandoc the fields, so a YAML block anywhere in a page shows as text. `schemes.yml` is a strict subset of YAML, read the same way by Python and by Pandoc, and `build.py` checks its layout before Pandoc reads it. Lint checks every entry's layout and fields, each file has a size limit, and lint's patterns take time linear in their input, tested on crafted input. Pandoc escapes all text it writes. |
| File names | A page that overwrites another, or a broken address | Lint ties each file name to its scheme's name and list. |
| A pull request's title, description and commit messages | Text that runs as a command in a workflow, or that misleads reviewers | Workflows run on `pull_request`, never `pull_request_target`, so a pull request from a fork gets a read-only token and no secrets. Event text never appears in a shell command: workflows pass values through environment variables. The authorship check reads the text as data, and rejects invisible characters in it. CI's Summary page shows the log, which quotes contributors' text, in code blocks the text can't close. GitHub's workflow commands are off while the checks run, with a token random for each run, so a line quoted from a page can't be one; each problem then becomes an annotation, its text escaped (`site/tools/github_summary.py`, tested in `test_workflows.py`). Reviewers treat it as data too, AI assistants included. |
| Git names and GitHub usernames | Markup in a page's credits | Both are escaped before they enter the page. |
| Issues | Text that misleads a maintainer or their tools | No automation acts on an issue's text. The monthly link job only opens an issue. |
| Dependencies | A compromised package, action or tool | Debian packages from Debian's archive, with its security updates, in a container image pinned by digest. Only GitHub's own actions, pinned by commit SHA. The maths font is a byte-for-byte copy with its SHA-256 recorded. Tools that are not Debian packages never run in CI. Upgrades happen once a year, with a diff of the output. |
| Publishing | A change reaching the live site without review | Only `main` in this repository publishes. A pull request never does. Only the deployment job holds the right to publish. Maintainers review every contributor's change. |
| Links to other sites | A link that dies, or whose site changes hands; a link to a site nobody chose | Pages and `references.bib` link only to IACR ePrint, HAL, arXiv, doi.org, the wiki's own site and repository, and the exceptions in `site/external-links.txt`, each one link on one page with its reason, which a reviewer approves (lint and `site/tools/check_links.py`). A monthly job checks every external link and opens an issue for dead ones. Links that leave the wiki are marked ↗. |
| Hidden characters | Text that reads differently from what it is, or hides instructions from a reviewer | Lint rejects invisible and bidirectional Unicode characters in every file, and the authorship check in commit messages and pull requests' text. |

### Not covered

GitHub's own platform and the security of contributors' accounts (turn on two-factor authentication), readers' browsers, contributors' own preview sites, and the correctness of the papers the pages describe.
