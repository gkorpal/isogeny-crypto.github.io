// site.js: the theme switch, the menu button on small screens, and search over
// search.json. The pages work without it: the theme then follows the system.
// Written from scratch for the wiki.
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
  } catch (e) { /* storage blocked: the choice lasts for this page only */ }
  showTheme();
});

// --- Menu (small screens) -----------------------------------------------------

const menuButton = document.querySelector(".nav-toggle");
const sidebar = document.getElementById("sidebar");

function setMenu(open) {
  sidebar.classList.toggle("open", open);
  menuButton.setAttribute("aria-expanded", String(open));
}

menuButton.addEventListener("click", () => setMenu(!sidebar.classList.contains("open")));
sidebar.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && sidebar.classList.contains("open") && e.target.id !== "search") {
    setMenu(false);
    menuButton.focus();
  }
});

// --- Search -------------------------------------------------------------------
// search.json has one entry per section: {page, subtitle, section, url, text}.
// Matching ignores case and accents ("seta" finds "Séta"). Every term must occur;
// terms in the page or section title rank above terms only in the text.

const input = document.getElementById("search");
const results = document.getElementById("search-results");
const root = input.dataset.root;
let index = null;

// Text folded for matching: lower case, accents dropped ("Séta" -> "seta").
// Each UTF-16 unit folds to exactly one, so positions in the folded text are
// positions in the original, as String.slice counts them.
function fold(text) {
  return text.split("").map((c) => c.normalize("NFD")[0].toLowerCase()[0]).join("");
}

async function loadIndex() {
  if (!index) {
    const entries = await (await fetch(root + "search.json")).json();
    index = entries.map((e) => ({
      ...e,
      heading: fold([e.page, e.subtitle, e.section].join(" ")),
      body: fold(e.text),
    }));
  }
  return index;
}

// A short extract of the text around the first term found, with every term marked.
function snippet(entry, terms) {
  const folded = entry.body;
  const text = entry.text;
  const first = Math.min(...terms.map((t) => folded.indexOf(t)).filter((i) => i >= 0));
  if (!isFinite(first)) return document.createTextNode(text.slice(0, 140) + (text.length > 140 ? " …" : ""));
  let start = Math.max(0, first - 50);
  const end = Math.min(folded.length, first + 110);
  const space = folded.indexOf(" ", start);
  if (start > 0 && space >= 0 && space < first) start = space + 1;   // begin at a word
  const spans = [];
  for (const t of terms) {
    for (let i = folded.indexOf(t, start); i >= 0 && i < end; i = folded.indexOf(t, i + t.length)) {
      spans.push([i, i + t.length]);
    }
  }
  spans.sort((a, b) => a[0] - b[0]);
  const out = document.createElement("span");
  if (start > 0) out.append("… ");
  let pos = start;
  for (const [s, e] of spans) {
    if (s < pos) continue;   // overlaps a term already marked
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
  if (matches.length === 0) {
    const li = document.createElement("li");
    li.className = "none";
    li.textContent = "No results";
    results.replaceChildren(li);
  } else {
    results.replaceChildren(...matches.slice(0, 8).map((m) => {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = root + m.url;
      const title = document.createElement("span");
      title.className = "result-title";
      title.textContent = m.section ? m.page + " › " + m.section : m.page;
      const small = document.createElement("small");
      small.append(snippet(m, terms));
      a.append(title, small);
      li.append(a);
      return li;
    }));
  }
  results.hidden = false;
}

function clearSearch() {
  results.replaceChildren();
  results.hidden = true;
}

input.addEventListener("input", async () => {
  const terms = fold(input.value).split(/\s+/).filter(Boolean);
  if (terms.length === 0) return clearSearch();
  const entries = await loadIndex();
  const scored = [];
  entries.forEach((e, order) => {
    if (!terms.every((t) => e.heading.includes(t) || e.body.includes(t))) return;
    scored.push({ e, order, score: terms.filter((t) => e.heading.includes(t)).length });
  });
  scored.sort((a, b) => b.score - a.score || a.order - b.order);
  show(scored.map((s) => s.e), terms);
});

input.form.addEventListener("submit", (e) => {
  e.preventDefault();   // Enter opens the first result
  const first = results.querySelector("a");
  if (first) first.click();
});
input.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    input.value = "";
    clearSearch();
  }
});
