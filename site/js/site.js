// site.js: the theme switch, the menu button on small screens, search over
// search.json, and keyboard access to wide formulas and tables. The pages work
// without it: the theme then follows the system, the search box is hidden, and
// on small screens the sidebar is shown in full instead of behind the Menu
// button (style.css).
// Written from scratch for the wiki.
// biome-ignore lint/suspicious/noRedundantUseStrict: a classic script, not a module
"use strict";

// --- Dark mode: a light/dark switch that starts by following the system -------
// A choice that differs from the system's is remembered in this browser; switching
// back to what the system uses forgets it, so the page follows the system again.
// The inline script in <head> applies a remembered choice before the page is drawn.

const themeButton = document.querySelector(".theme-toggle");
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
const html = document.documentElement;

function isDark() {
  return html.dataset.theme ? html.dataset.theme === "dark" : systemDark.matches;
}

function showTheme() {
  themeButton.setAttribute("aria-pressed", String(isDark()));
}

themeButton.hidden = false;
showTheme();
systemDark.addEventListener("change", showTheme);
themeButton.addEventListener("click", () => {
  const dark = !isDark();
  const asSystem = dark === systemDark.matches;
  if (asSystem) delete html.dataset.theme;
  else html.dataset.theme = dark ? "dark" : "light";
  try {
    if (asSystem) localStorage.removeItem("theme");
    else localStorage.setItem("theme", html.dataset.theme);
  } catch {
    // Storage is blocked: the choice lasts for this page only.
  }
  showTheme();
});

// --- Menu (small screens) -----------------------------------------------------

const menuButton = document.querySelector(".nav-toggle");
const sidebar = document.getElementById("sidebar");

function setMenu(open) {
  sidebar.classList.toggle("open", open);
  menuButton.setAttribute("aria-expanded", String(open));
}

menuButton.addEventListener("click", () =>
  setMenu(!sidebar.classList.contains("open")),
);
sidebar.addEventListener("keydown", (e) => {
  if (
    e.key === "Escape" &&
    sidebar.classList.contains("open") &&
    e.target.id !== "search"
  ) {
    setMenu(false);
    menuButton.focus();
  }
});

// --- Search -------------------------------------------------------------------
// search.json has one entry per section: {page, subtitle, section, url, text}.
// Matching ignores case and accents ("seta" finds "Séta"). Every term must occur;
// terms in the page or section title rank above terms only in the text.
// The index is downloaded once, at the first search. Only the latest search's
// results are shown, and if the index can't be loaded the box says so.

const input = document.getElementById("search");
const results = document.getElementById("search-results");
// Read out by screen readers.
const searchStatus = document.getElementById("search-status");
const root = input.dataset.root;
// The download of search.json, as a promise; null until the first search.
let index = null;
// Counts searches, so that an older one never replaces a newer one's results.
let latest = 0;

// Text folded for matching: lower case, accents dropped ("Séta" -> "seta").
// Each UTF-16 unit folds to exactly one, so positions in the folded text are
// positions in the original, as String.slice counts them.
function fold(text) {
  return text
    .split("")
    .map((c) => c.normalize("NFD")[0].toLowerCase()[0])
    .join("");
}

function loadIndex() {
  if (!index) {
    index = fetch(`${root}search.json`)
      .then((response) => {
        if (!response.ok) throw new Error(`search.json: HTTP ${response.status}`);
        return response.json();
      })
      .then((entries) =>
        entries.map((e) => ({
          ...e,
          heading: fold([e.page, e.subtitle, e.section].join(" ")),
          body: fold(e.text),
        })),
      );
    // The next search tries again.
    index.catch(() => {
      index = null;
    });
  }
  return index;
}

// A short extract of the text around the first term found, with every term marked.
function snippet(entry, terms) {
  const folded = entry.body;
  const text = entry.text;
  const first = Math.min(...terms.map((t) => folded.indexOf(t)).filter((i) => i >= 0));
  if (!Number.isFinite(first))
    return document.createTextNode(
      text.slice(0, 140) + (text.length > 140 ? " …" : ""),
    );
  let start = Math.max(0, first - 50);
  const end = Math.min(folded.length, first + 110);
  const space = folded.indexOf(" ", start);
  if (start > 0 && space >= 0 && space < first) start = space + 1; // begin at a word
  const spans = [];
  for (const t of terms) {
    for (
      let i = folded.indexOf(t, start);
      i >= 0 && i < end;
      i = folded.indexOf(t, i + t.length)
    ) {
      spans.push([i, i + t.length]);
    }
  }
  spans.sort((a, b) => a[0] - b[0]);
  const out = document.createElement("span");
  if (start > 0) out.append("… ");
  let pos = start;
  for (const [s, e] of spans) {
    if (s < pos) continue; // overlaps a term already marked
    out.append(text.slice(pos, s));
    const mark = document.createElement("mark");
    mark.textContent = text.slice(s, Math.min(e, end));
    out.append(mark);
    pos = Math.min(e, end);
  }
  out.append(text.slice(pos, end));
  if (end < folded.length) out.append(" …");
  return out;
}

function show(matches, terms) {
  const shown = Math.min(matches.length, 8);
  searchStatus.textContent =
    matches.length === 0
      ? "No results"
      : shown === matches.length
        ? `${shown} result${shown === 1 ? "" : "s"}`
        : `${shown} of ${matches.length} results`;
  if (matches.length === 0) {
    const li = document.createElement("li");
    li.className = "none";
    li.textContent = "No results";
    results.replaceChildren(li);
  } else {
    results.replaceChildren(
      ...matches.slice(0, 8).map((m) => {
        const li = document.createElement("li");
        const a = document.createElement("a");
        a.href = root + m.url;
        const title = document.createElement("span");
        title.className = "result-title";
        title.textContent = m.section ? `${m.page} › ${m.section}` : m.page;
        const small = document.createElement("small");
        small.append(snippet(m, terms));
        a.append(title, small);
        li.append(a);
        return li;
      }),
    );
  }
  results.hidden = false;
}

function clearSearch() {
  latest++; // a search still waiting for the index shows nothing
  results.replaceChildren();
  results.hidden = true;
  searchStatus.textContent = "";
}

function unavailable() {
  const li = document.createElement("li");
  li.className = "none";
  li.textContent = "Search is unavailable: the search index could not be loaded.";
  results.replaceChildren(li);
  results.hidden = false;
  searchStatus.textContent = "Search is unavailable";
}

input.addEventListener("input", async () => {
  const terms = fold(input.value).split(/\s+/).filter(Boolean);
  if (terms.length === 0) return clearSearch();
  const search = ++latest;
  let entries;
  try {
    entries = await loadIndex();
  } catch {
    if (search === latest) unavailable();
    return;
  }
  if (search !== latest) return; // a newer search has started
  const scored = [];
  entries.forEach((e, order) => {
    if (!terms.every((t) => e.heading.includes(t) || e.body.includes(t))) return;
    scored.push({ e, order, score: terms.filter((t) => e.heading.includes(t)).length });
  });
  scored.sort((a, b) => b.score - a.score || a.order - b.order);
  show(
    scored.map((s) => s.e),
    terms,
  );
});

input.form.addEventListener("submit", (e) => {
  e.preventDefault(); // Enter opens the first result
  const first = results.querySelector("a");
  if (first) first.click();
});
input.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    input.value = "";
    clearSearch();
  }
});

// --- Wide formulas and tables -------------------------------------------------
// A formula or table wider than the column scrolls in its own box
// (filters/layout.lua). Where a box does overflow, it is made reachable by
// keyboard, so it can be scrolled with the arrow keys: Safari does not do this
// itself. Boxes that fit stay out of the Tab order.

function labelScrollBoxes() {
  for (const box of document.querySelectorAll(".scroll")) {
    if (box.scrollWidth > box.clientWidth + 1) {
      box.tabIndex = 0;
      box.setAttribute("role", "region");
      box.setAttribute(
        "aria-label",
        box.querySelector("table") ? "Wide table" : "Wide formula",
      );
    } else if (box.hasAttribute("tabindex")) {
      box.removeAttribute("tabindex");
      box.removeAttribute("role");
      box.removeAttribute("aria-label");
    }
  }
}

labelScrollBoxes();
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(labelScrollBoxes, 150);
});
document.fonts.ready.then(labelScrollBoxes); // the maths font changes formulas' widths
