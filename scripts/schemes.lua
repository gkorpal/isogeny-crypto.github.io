-- schemes.lua
-- Everything the site derives from schemes.yml (rules: CONTRIBUTING.md §6.7).
--
-- 1. Home-page lists. In index.qmd, a placeholder
--
--      ::: {.scheme-list list="key-establishment"}
--      :::
--
--    becomes that list: one line per scheme, made of its disc, its name (linked
--    when schemes/<list>/<slug>.qmd exists) and its year from references.bib,
--    e.g. "[]{r=100} [SIDH](/schemes/key-establishment/sidh.qmd) (2011--2022)".
--    Lines are sorted by year, keeping the schemes.yml order within a year.
--
-- 2. Broken banners. A scheme page whose schemes.yml line has "broken: YEAR"
--    gets "> Broken in YEAR: see [Progress](#progress)." above its Overview.
--
-- Runs before discs.lua, which draws the discs. scripts/lint.py checks
-- schemes.yml; this filter only warns.

local stringify = pandoc.utils.stringify

-- Absolute project root, as in contributors.lua: quarto.project.directory, or
-- else <root>/scripts/ from PANDOC_SCRIPT_FILE (relative to the page's folder).
local function project_root()
  local dir = quarto.project and quarto.project.directory
  if dir and dir ~= "" then return dir end
  local root = pandoc.path.directory(pandoc.path.directory(PANDOC_SCRIPT_FILE))
  if pandoc.path.is_absolute(root) then return root end
  local abs = pandoc.system.get_working_directory()
  for _, part in ipairs(pandoc.path.split(root)) do
    if part == ".." then
      abs = pandoc.path.directory(abs)
    elseif part ~= "." then
      abs = pandoc.path.join({ abs, part })
    end
  end
  return abs
end

local root = project_root()

local function read(rel)
  local f = assert(io.open(pandoc.path.join({ root, rel }), "r"), "schemes.lua: can't read " .. rel)
  local text = f:read("a")
  f:close()
  return text
end

local function exists(rel)
  local f = io.open(pandoc.path.join({ root, rel }), "r")
  if f then f:close() end
  return f ~= nil
end

local function warn(msg)
  io.stderr:write("[schemes.lua] WARNING: " .. msg .. "\n")
end

-- Page slug, as normalize() in scripts/wiki.py: 'POKÉ' -> 'poke', '$\Pi$-SIDE' -> 'piside'.
-- Accented letters are folded with this table; keep it in sync with FOLD in scripts/wiki.py.
local FOLD = {}
for base, chars in pairs({ a = "àáâãäåÀÁÂÃÄÅ", c = "çÇ", e = "èéêëÈÉÊË", i = "ìíîïÌÍÎÏ",
                           n = "ñÑ", o = "òóôõöÒÓÔÕÖ", u = "ùúûüÙÚÛÜ", y = "ýÿÝ" }) do
  for _, cp in utf8.codes(chars) do
    FOLD[utf8.char(cp)] = base
  end
end

local function slug(name)
  local s = name:gsub("\\Pi", "pi"):gsub(utf8.charpattern, function(c) return FOLD[c] end)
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

local function build_lists()
  local years = {}
  for _, ref in ipairs(pandoc.read(read("references.bib"), "bibtex").meta.references or {}) do
    years[stringify(ref.id)] = stringify(ref.issued or ""):match("%d%d%d%d")
  end

  lists = {}
  for list, entries in pairs(load_schemes()) do
    local rows = {}
    for i, e in ipairs(entries) do
      local name, key = stringify(e.name or ""), stringify(e.bib or "")
      local year = years[key]
      if not year then
        warn("schemes.yml: '" .. name .. "' has no year (bib key '" .. key .. "' not in references.bib)")
      end

      local attrs = {}
      for k, v in stringify(e.disc or ""):gmatch("([rgb])=(%d+)") do
        table.insert(attrs, { k, v })
      end

      local inlines = pandoc.List({ pandoc.Span({}, pandoc.Attr("", {}, attrs)), pandoc.Space() })
      local page = "schemes/" .. list .. "/" .. slug(name) .. ".qmd"
      if exists(page) then
        inlines:insert(pandoc.Link(e.name, "/" .. page))
      else
        inlines:extend(e.name)
      end
      local span = (year or "?") .. (e.broken and ("\u{2013}" .. stringify(e.broken)) or "")
      inlines:extend({ pandoc.Space(), pandoc.Str("(" .. span .. ")") })

      table.insert(rows, { year = tonumber(year) or 0, i = i, item = { pandoc.Plain(inlines) } })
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
    warn("index.qmd: no list '" .. tostring(list) .. "' in schemes.yml")
    return {}
  end
  return pandoc.Div({ lists[list] }, pandoc.Attr("", { "unlisted-schemes" }))
end

-- 2. Broken banners ----------------------------------------------------------

function Pandoc(doc)
  local input = quarto.doc.input_file
  if not input or input == "" then return nil end
  local list, page = pandoc.path.make_relative(input, root):match("^schemes/([^/]+)/([^/]+)%.qmd$")
  if not list then return nil end
  for _, e in ipairs(load_schemes()[list] or {}) do
    if slug(stringify(e.name or "")) == page and e.broken then
      doc.blocks:insert(1, pandoc.BlockQuote({ pandoc.Para({
        pandoc.Str("Broken"), pandoc.Space(), pandoc.Str("in"), pandoc.Space(),
        pandoc.Str(stringify(e.broken) .. ":"), pandoc.Space(), pandoc.Str("see"), pandoc.Space(),
        pandoc.Link("Progress", "#progress"), pandoc.Str("."),
      }) }))
      return doc
    end
  end
  return nil
end
