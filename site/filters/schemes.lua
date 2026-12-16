-- schemes.lua
-- Everything the site derives from schemes.yml (rules: CONTRIBUTING.md,
-- "Home-page lists").
--
-- 1. Home-page lists. In index.md, a placeholder
--
--      ::: {.scheme-list list="key-establishment"}
--      :::
--
--    becomes that list: one line per scheme, made of its disc, its name (linked
--    when schemes/<list>/<slug>.md exists) and its year from references.bib,
--    e.g. "[]{torsion=100} [SIDH](/schemes/key-establishment/sidh.md) (2011--2022)".
--    Lines are sorted by year, keeping the schemes.yml order within a year.
--
-- 2. Broken banners. A scheme page whose schemes.yml line has "broken: YEAR"
--    gets "> Broken in YEAR: see [Progress](#progress)." above its Overview.
--
-- Runs before discs.lua, which draws the discs. site/tools/lint.py checks
-- schemes.yml; this filter only warns.

local stringify = pandoc.utils.stringify

-- Project root, set by the build script.
local root = os.getenv("WIKI_ROOT")

local function read(rel)
  local f = assert(io.open(pandoc.path.join({ root, rel }), "r"),
    "schemes.lua: can't read " .. rel)
  local text = f:read("a")
  f:close()
  return text
end

-- A page exists if its file is there.
local function exists(rel)
  local f = io.open(pandoc.path.join({ root, rel }), "r")
  if not f then return false end
  f:close()
  return true
end

local function warn(msg)
  io.stderr:write("[schemes.lua] WARNING: " .. msg .. "\n")
end

-- Page slug, as normalize() in site/tools/wiki.py: 'POKÉ' -> 'poke',
-- '$\Pi$-SIDE' -> 'piside'. Accented letters are folded with this table; keep
-- it in sync with FOLD in site/tools/wiki.py.
local FOLD = {}
for base, chars in pairs({
  a = "àáâãäåÀÁÂÃÄÅ", c = "çÇ", e = "èéêëÈÉÊË", i = "ìíîïÌÍÎÏ",
  n = "ñÑ", o = "òóôõöÒÓÔÕÖ", u = "ùúûüÙÚÛÜ", y = "ýÿÝ",
}) do
  for _, cp in utf8.codes(chars) do
    FOLD[utf8.char(cp)] = base
  end
end

local function slug(name)
  local s = name:gsub("\\Pi", "pi")
    :gsub(utf8.charpattern, function(c) return FOLD[c] end)
  return (s:lower():gsub("[^a-z0-9]", ""))
end

local schemes -- schemes.yml as Pandoc metadata: list name -> entries; read once

local function load_schemes()
  if not schemes then
    schemes = pandoc.read("---\n" .. read("schemes.yml") .. "\n---\n", "markdown").meta
  end
  return schemes
end

-- 1. Home-page lists ---------------------------------------------------------

local lists -- list name -> pandoc.BulletList, built on first use

-- One scheme's line: its disc, its name (linked if it has a page) and its years.
local function line(list, e, year)
  local name = stringify(e.name or "")
  if not year then
    warn("schemes.yml: '" .. name .. "' has no year (bib key '"
      .. stringify(e.bib or "") .. "' not in references.bib)")
  end
  local attrs = {}
  for k, v in stringify(e.disc or ""):gmatch("([%w-]+)=(%d+)") do
    table.insert(attrs, { k, v })
  end
  local disc = pandoc.Span({}, pandoc.Attr("", {}, attrs))
  local inlines = pandoc.List({ disc, pandoc.Space() })
  local page = "schemes/" .. list .. "/" .. slug(name) .. ".md"
  if exists(page) then
    inlines:insert(pandoc.Link(e.name, "/" .. page))
  else
    inlines:extend(e.name)
  end
  local broken = e.broken and ("\u{2013}" .. stringify(e.broken)) or ""
  inlines:extend({ pandoc.Space(), pandoc.Str("(" .. (year or "?") .. broken .. ")") })
  return inlines
end

local function build_lists()
  local years = {}
  local bib = pandoc.read(read("references.bib"), "bibtex")
  for _, ref in ipairs(bib.meta.references or {}) do
    years[stringify(ref.id)] = stringify(ref.issued or ""):match("%d%d%d%d")
  end

  lists = {}
  for list, entries in pairs(load_schemes()) do
    local rows = {}
    for i, e in ipairs(entries) do
      local year = years[stringify(e.bib or "")]
      local item = { pandoc.Plain(line(list, e, year)) }
      table.insert(rows, { year = tonumber(year) or 0, i = i, item = item })
    end
    table.sort(rows, function(a, b)
      if a.year ~= b.year then return a.year < b.year end
      return a.i < b.i
    end)
    local items = {}
    for _, r in ipairs(rows) do
      table.insert(items, r.item)
    end
    lists[list] = pandoc.BulletList(items)
  end
end

function Div(el)
  if not el.classes:includes("scheme-list") then
    return nil
  end
  if not lists then
    build_lists()
  end
  local list = el.attributes["list"]
  if not lists[list] then
    warn("index.md: no list '" .. tostring(list) .. "' in schemes.yml")
    return {}
  end
  return pandoc.Div({ lists[list] }, pandoc.Attr("", { "unlisted-schemes" }))
end

-- 2. Broken banners ----------------------------------------------------------

function Pandoc(doc)
  -- build.py passes the page's path, relative to the root, in PAGE_SOURCE.
  local rel = os.getenv("PAGE_SOURCE")
  if not rel then return nil end
  local list, page = rel:match("^schemes/([^/]+)/([^/]+)%.md$")
  if not list then return nil end
  for _, e in ipairs(load_schemes()[list] or {}) do
    if slug(stringify(e.name or "")) == page and e.broken then
      doc.blocks:insert(1, pandoc.BlockQuote({ pandoc.Para({
        pandoc.Str("Broken"), pandoc.Space(), pandoc.Str("in"), pandoc.Space(),
        pandoc.Str(stringify(e.broken) .. ":"), pandoc.Space(),
        pandoc.Str("see"), pandoc.Space(),
        pandoc.Link("Progress", "#progress"), pandoc.Str("."),
      }) }))
      return doc
    end
  end
  return nil
end
