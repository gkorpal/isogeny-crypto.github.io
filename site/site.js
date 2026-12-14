// site.js: the menu button on small screens, and search over search.json.
"use strict";

document.querySelector(".nav-toggle").addEventListener("click", (e) => {
  const open = document.getElementById("sidebar").classList.toggle("open");
  e.currentTarget.setAttribute("aria-expanded", String(open));
});

const input = document.getElementById("search");
const results = document.getElementById("search-results");
const root = input.dataset.root;
let index = null;

async function loadIndex() {
  if (!index) index = await (await fetch(root + "search.json")).json();
  return index;
}

function show(matches) {
  results.replaceChildren(...matches.slice(0, 8).map((m) => {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = root + m.url;
    a.textContent = m.title;
    if (m.subtitle) {
      const small = document.createElement("small");
      small.textContent = m.subtitle;
      a.append(small);
    }
    li.append(a);
    return li;
  }));
  results.hidden = matches.length === 0;
}

input.addEventListener("input", async () => {
  const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
  if (terms.length === 0) return show([]);
  const pages = await loadIndex();
  // Every term must occur; title hits rank above text hits.
  const scored = pages
    .map((p) => {
      const title = (p.title + " " + p.subtitle).toLowerCase();
      if (!terms.every((t) => title.includes(t) || p.text.includes(t))) return null;
      return { p, score: terms.filter((t) => title.includes(t)).length };
    })
    .filter(Boolean)
    .sort((a, b) => b.score - a.score);
  show(scored.map((s) => s.p));
});
