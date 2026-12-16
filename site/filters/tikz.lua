-- tikz.lua: ```{.tikz fig-alt="..."} blocks become inline SVG figures.
--
-- A diagram is code written by a contributor, and its output goes into a
-- published page, so:
--   * LaTeX runs in its own temporary folder with shell escape off, and may
--     read and write files only there (openin_any=p, openout_any=p). A diagram
--     that tries to run a command (\write18) is rejected.
--   * dvisvgm draws glyphs as paths (--no-fonts), so the SVG needs no CSS.
--   * An SVG over MAX_SVG bytes is rejected before it is read further.
--   * The SVG may use only the elements, attributes and values in ALLOWED
--     below. Anything else (scripts, styles, event handlers, links that point
--     outside the diagram) is rejected, before it is cached.
--   * Colors come from the wiki's palette (PALETTE below, defined in the
--     preamble under these names): black, white, the palette, and light tints
--     of them for areas. Any other color fails, and so does a palette color
--     the source asks for but the SVG lacks (a color lost on the way).
-- On the page, each diagram's ids get a prefix unique on that page, so two
-- diagrams cannot clash, and its size is set in em: TeX's 10 pt is the body
-- text's 1 em. The CSS caps the width at the column.
-- SVGs are cached in TIKZ_CACHE, named by a hash of the source and the
-- settings, exactly as dvisvgm wrote them.
--
-- Written from scratch for the wiki. Requires TeX Live (for -cnf-line).

local cache = assert(os.getenv("TIKZ_CACHE"), "tikz.lua: TIKZ_CACHE not set")
local ROOT = os.getenv("WIKI_ROOT")
-- Tool paths, set by the Makefile (make LATEX=... DVISVGM=...).
local LATEX = os.getenv("LATEX") or "latex"
local DVISVGM = os.getenv("DVISVGM") or "dvisvgm"
if not pcall(pandoc.system.make_directory, cache, true) then
  io.stderr:write(cache .. ":\nError: tikz.lua could not create the diagram cache.\n"
    .. "Fix: check that its parent folder exists and can be written, then build "
    .. "again.\n")
  os.exit(1)
end

-- max_print_line: no line wrapping in the log, so errors are quoted whole.
local LATEX_ARGS = {
  "-no-shell-escape", "-cnf-line=openin_any=p", "-cnf-line=openout_any=p",
  "-cnf-line=max_print_line=10000", "-interaction=nonstopmode", "-halt-on-error",
}
-- --verbosity=3: errors and warnings only. The optimizer's collapse-groups
-- module is left out: with --no-fonts it drops the color of text colored
-- inside maths ({\color{teal} E_A}) in dvisvgm 3.4.4 (Debian 13).
local DVISVGM_ARGS = {
  "--no-fonts", "--bbox=min", "--exact-bbox", "--optimize=all,-collapse-groups",
  "--verbosity=3",
}

-- The preamble of every diagram. Its \definecolor lines are the wiki's
-- palette: the same colors as --blue and the others in site/css/style.css,
-- which site/tests/test_colors.py checks. Diagrams use these names;
-- TeX's own colors are not allowed.
local PREAMBLE = [[
\documentclass{article}
\def\pgfsysdriver{pgfsys-dvisvgm.def}
\usepackage{amsmath,amssymb,tikz,tikz-cd}
\definecolor{blue}{HTML}{0000FF}
\definecolor{teal}{HTML}{007E5E}
\definecolor{brown}{HTML}{642204}
\definecolor{purple}{HTML}{584072}
\definecolor{magenta}{HTML}{AA20CA}
\pagestyle{empty}
\begin{document}
]]
-- { name, hex in lower case }, from the preamble.
local PALETTE = {}
for name, hex in PREAMBLE:gmatch("\\definecolor{(%a+)}{HTML}{(%x+)}") do
  PALETTE[#PALETTE + 1] = { name, hex:lower() }
end
-- Areas may be filled with a tint of a palette color or black: at most this
-- share of the color, the rest white (teal!15).
local MAX_TINT = 20
local PREAMBLE_LINES = select(2, PREAMBLE:gsub("\n", ""))

-- The largest SVG a diagram may draw (the largest was 71 KB on 2026-12-16).
local MAX_SVG = 1024 * 1024

-- TeX's 10 pt in PostScript points (bp), the unit of dvisvgm's width and height.
local EM_IN_BP = 10 * 72 / 72.27

-- --- files -------------------------------------------------------------------

local function read(path)
  local f = io.open(path, "rb")
  if not f then return nil end
  local s = f:read("a")
  f:close()
  return s
end

-- true, or nil and why the file can't be written.
local function write(path, s)
  local f, err = io.open(path, "wb")
  if not f then return nil, err end
  local ok, werr = f:write(s)
  f:close()
  if not ok then return nil, werr end
  return true
end

local function lines(s)
  local t = {}
  for line in (s .. "\n"):gmatch("([^\n]*)\n") do t[#t + 1] = line end
  return t
end

-- --- error messages ----------------------------------------------------------

-- "schemes/key-establishment/sidh.md, diagram 1 ("SIDH key exchange. Alice's…")"
local function describe(n, alt)
  -- build.py passes the page's path in PAGE_SOURCE.
  local page = os.getenv("PAGE_SOURCE")
  if not page then
    page = tostring(PANDOC_STATE.input_files[1] or "(standard input)")
    if ROOT then page = pandoc.path.make_relative(page, ROOT) end
  end
  page = page:gsub("\\", "/")
  alt = (alt or ""):gsub("%s+", " ")
  if alt == "" then
    alt = "no fig-alt"
  elseif pandoc.text.len(alt) > 60 then
    alt = pandoc.text.sub(alt, 1, 57) .. "…"
  end
  return string.format('%s, diagram %d ("%s")', page, n, alt)
end

-- Stop the build with a plain message (no Lua traceback), in the form every
-- tool writes (site/tools/wiki.py, message): where, then "Error:", what causes
-- it, then "Fix:", how to make it go away. A blank line would end the message.
local function fail(where, error, fix)
  local function clean(s)
    return (s:gsub("\n[ \t]*\n", "\n"):gsub("^%s+", ""):gsub("%s+$", ""))
  end
  io.stderr:write(where .. ":\nError: " .. clean(error) .. "\nFix: " .. clean(fix)
    .. "\n")
  os.exit(1)
end

-- The first TeX error in the log, and the diagram line it points at.
local function tex_error(log, src)
  local start = log:find("\n! ")
  if not start then return nil end
  local src_lines = lines(src)
  -- TeX counts lines from the top of the file, including the hidden preamble.
  local function diagram_line(n)
    local k = tonumber(n) - PREAMBLE_LINES
    if k >= 1 and k <= #src_lines then return "line " .. k .. " of the diagram" end
    return k > #src_lines and "the end of the diagram" or "the preamble"
  end
  local msg, lnum, ended = {}, nil, false
  for _, line in ipairs(lines(log:sub(start + 1))) do
    local n = line:match("^l%.(%d+)")
    if n then lnum = tonumber(n); break end
    if not line:find("%S") then
      ended = ended or #msg > 0
    elseif not ended and #msg < 6 then
      msg[#msg + 1] = line:gsub("%s+$", "")
    end
  end
  local quoted = table.concat(msg, "\n"):gsub("input line (%d+)", diagram_line)
  local text = "TeX error: " .. quoted
  if lnum then
    local k = lnum - PREAMBLE_LINES
    if k >= 1 and k <= #src_lines then
      text = text
        .. string.format("\nat line %d of the diagram:\n  %s", k, src_lines[k])
    elseif k > #src_lines then
      text = text .. "\nafter the diagram's last line"
    end
  end
  return text
end

-- --- the SVG check -----------------------------------------------------------

local function matches(pattern)
  return function(v) return v:match(pattern) ~= nil end
end
local function equals(s)
  return function(v) return v == s end
end
local NUMBER = "%-?[%d%.]+"
local plain = matches("^[%w%s%.,#%+%-]*$")       -- no ( ) : ; & quotes or slashes
local name = matches("^[%w_%.%-]+$")
local internal = matches("^#[%w_%.%-]+$")         -- a link to an id in the same SVG
local function transform(v)
  for fn, args in v:gmatch("(%a+)%(([^()]*)%)") do
    if not (fn == "matrix" or fn == "translate" or fn == "scale" or fn == "rotate")
        or not args:match("^[%d%s%.,eE%+%-]*$") then
      return false
    end
  end
  return v:gsub("%a+%([^()]*%)", ""):match("^[%s,]*$") ~= nil
end

local PAINT = {
  fill = plain, stroke = plain, ["stroke-width"] = plain,
  ["stroke-dasharray"] = plain, ["stroke-dashoffset"] = plain,
  ["stroke-linejoin"] = plain, ["stroke-linecap"] = plain,
  ["stroke-miterlimit"] = plain, ["fill-rule"] = plain, opacity = plain,
  ["fill-opacity"] = plain, ["stroke-opacity"] = plain, transform = transform,
}
local function with_paint(t)
  for k, v in pairs(PAINT) do t[k] = v end
  return t
end

-- Element -> attribute -> test of its value. Nothing else is allowed.
local ALLOWED = {
  svg = {
    version = equals("1.1"),
    xmlns = equals("http://www.w3.org/2000/svg"),
    ["xmlns:xlink"] = equals("http://www.w3.org/1999/xlink"),
    width = matches("^[%d%.]+pt$"),
    height = matches("^[%d%.]+pt$"),
    viewBox = matches(
      "^" .. NUMBER .. "%s+" .. NUMBER .. "%s+" .. NUMBER .. "%s+" .. NUMBER .. "$"),
  },
  g = with_paint({ id = name }),
  defs = { id = name },
  path = with_paint({ id = name, d = plain }),
  use = with_paint({
    id = name, x = plain, y = plain, ["xlink:href"] = internal, href = internal,
  }),
}

local function shorten(s)
  s = s:gsub("%s+", " ")
  return pandoc.text.len(s) > 50 and pandoc.text.sub(s, 1, 47) .. "…" or s
end

-- One opening tag, <el rest>, at a depth in the SVG: whether it closes itself,
-- or what is wrong.
local function check_tag(el, rest, tag, depth)
  if depth == 0 and el ~= "svg" then return nil, "it does not start with <svg>" end
  if depth > 0 and el == "svg" then return nil, "it contains a nested <svg> element" end
  local allowed = ALLOWED[el]
  if not allowed then
    return nil, "it contains a <" .. el .. "> element, which diagrams may not use"
  end
  local self_closing = rest:match("/%s*$") ~= nil
  rest = rest:gsub("/%s*$", "")
  local seen = {}
  rest = rest:gsub("%s+([%w:%-]+)%s*=%s*(['\"])(.-)%2", function(attr, _, value)
    seen[#seen + 1] = { attr, value }
    return ""
  end)
  if rest:find("%S") then
    return nil, "it has a malformed <" .. el .. "> tag: <" .. shorten(tag) .. ">"
  end
  for _, av in ipairs(seen) do
    local attr, value = av[1], av[2]
    local test = allowed[attr]
    if not test then
      return nil, "it has a " .. attr .. " attribute on <" .. el
        .. ">, which diagrams may not use"
    end
    if not test(value) then
      return nil, "it has " .. attr .. "='" .. shorten(value) .. "' on <" .. el
        .. ">, which diagrams may not use"
    end
  end
  return self_closing, nil
end

-- nil if the SVG uses only what ALLOWED permits, otherwise what is wrong.
local function check_svg(svg)
  -- dvisvgm's XML declaration and its comment naming itself, at the very top,
  -- before anything a diagram can write.
  local body = svg:gsub("^%s*<%?xml[^<>]-%?>", "", 1)
  body = body:gsub("^%s*<!%-%- This file was generated by dvisvgm [%d%.]+ %-%->", "", 1)
  local pos, stack, done = 1, {}, false
  while true do
    local s, e, tag = body:find("<([^>]*)>", pos)
    if body:sub(pos, (s or #body + 1) - 1):find("%S") then
      return "it contains text outside the drawing"
    end
    if not s then break end
    if done then return "it contains something after </svg>" end
    local closing = tag:match("^/([%w:%-]+)%s*$")
    if closing then
      if stack[#stack] ~= closing then return "its elements are not properly nested" end
      stack[#stack] = nil
      done = #stack == 0
    else
      local el, rest = tag:match("^([%w:%-]+)(.-)$")
      if not el then
        return "it contains markup diagrams may not use: <" .. shorten(tag) .. ">"
      end
      local self_closing, problem = check_tag(el, rest, tag, #stack)
      if problem then return problem end
      if not self_closing then stack[#stack + 1] = el end
    end
    pos = e + 1
  end
  if not done then return "it is not a complete <svg> element" end
  return nil
end

-- --- the color check -------------------------------------------------------

local function rgb(hex)
  if #hex == 3 then hex = hex:gsub(".", "%0%0") end
  return {
    tonumber(hex:sub(1, 2), 16),
    tonumber(hex:sub(3, 4), 16),
    tonumber(hex:sub(5, 6), 16),
  }
end

-- Is c (r, g, b) p% of base and the rest white, for some p up to MAX_TINT?
local function is_tint(c, base)
  for p = 0, MAX_TINT do
    local ok = true
    for i = 1, 3 do
      local want = 255 - (255 - base[i]) * p / 100
      if math.abs(c[i] - want) > 1.01 then ok = false; break end
    end
    if ok then return true end
  end
  return false
end

local function allowed_color(hex)
  local c = rgb(hex)
  if is_tint(c, { 0, 0, 0 }) or (c[1] == 0 and c[2] == 0 and c[3] == 0) then
    return true
  end
  for _, p in ipairs(PALETTE) do
    local base = rgb(p[2])
    local same = c[1] == base[1] and c[2] == base[2] and c[3] == base[3]
    if same or is_tint(c, base) then return true end
  end
  return false
end

local function palette_names()
  local t = {}
  for _, c in ipairs(PALETTE) do t[#t + 1] = c[1] end
  return table.concat(t, ", ")
end

-- nil if the diagram's colors are the palette's, otherwise the error and fix.
local function check_colors(svg, src)
  local found = {}
  for attr, hex in svg:gmatch("%s([%w%-]+)=['\"]#(%x+)['\"]") do
    if attr == "fill" or attr == "stroke" then
      hex = hex:lower()
      if #hex == 3 then hex = hex:gsub(".", "%0%0") end
      found[hex] = true
      if not allowed_color(hex) then
        return "the diagram uses the color #" .. hex
            .. ", which is not in the wiki's palette.",
          "use only " .. palette_names() .. ", black and white, or light tints of "
            .. "them for areas (at most " .. MAX_TINT .. "%, as in teal!15). TeX's "
            .. "own colors, such as red and green, are not available."
      end
    end
  end
  -- A palette color the source names (not as a tint, name!15) must appear:
  -- otherwise it was lost between TeX and the SVG.
  local code = src:gsub("\\%%", ""):gsub("%%[^\n]*", "")
  for _, p in ipairs(PALETTE) do
    for after in code:gmatch("%f[%a]" .. p[1] .. "%f[%A](.?)") do
      if after ~= "!" and not found[p[2]] then
        return "the diagram asks for " .. p[1] .. ", but the drawing has no " .. p[1]
            .. " in it: the color was lost on the way to SVG.",
          "this is a bug in the diagram filter, not in the diagram: say so in the "
            .. "pull request, so that a maintainer looks at it."
      end
    end
  end
  return nil
end

-- --- rendering ---------------------------------------------------------------

-- How to fix a TeX error in a diagram.
local TEX_FIX = "correct the diagram's TeX where the error points. To try it on "
  .. "its own, paste it into Overleaf, in a document with \\usepackage{tikz-cd}. "
  .. 'STYLE.md, "Maths and diagrams" says more.'

-- The SVG, or nil, what went wrong and how to fix it.
local function render(src)
  return pandoc.system.with_temporary_directory("tikz", function(dir)
    return pandoc.system.with_working_directory(dir, function()
      local written, err = write("d.tex", PREAMBLE .. src .. "\n\\end{document}\n")
      if not written then
        return nil, "could not write the diagram to a temporary folder: " .. err,
          "check that the system's temporary folder can be written, then build "
            .. "again."
      end
      local args = { table.unpack(LATEX_ARGS) }
      args[#args + 1] = "d.tex"
      local ok
      ok, err = pcall(pandoc.pipe, LATEX, args, "")
      local log = read("d.log") or ""
      if not ok then
        local tex = tex_error(log, src)
        if tex then return nil, tex, TEX_FIX end
        return nil, "LaTeX did not run: " .. tostring(err),
          "check that LaTeX works on its own (latex --version), then build again."
      end
      if log:find("runsystem(", 1, true) then
        return nil,
          "the diagram tries to run a command (\\write18), which diagrams may not do.",
          "remove the command: a diagram draws with TikZ only."
      end
      args = { table.unpack(DVISVGM_ARGS) }
      for _, a in ipairs({ "-o", "d.svg", "d.dvi" }) do args[#args + 1] = a end
      ok = pcall(pandoc.pipe, DVISVGM, args, "")
      local svg = read("d.svg")
      if not ok or not svg then
        return nil,
          "dvisvgm could not convert the diagram to SVG (its message is printed "
            .. "above).",
          "draw the diagram with plain TikZ commands; if it still fails, ask in the "
            .. "pull request."
      end
      return svg
    end)
  end)
end

-- Unique ids on the page, and the size in em.
local function place(svg, n)
  local prefix = "tikz" .. n .. "-"
  svg = svg:gsub("^%s*<%?xml[^<>]-%?>%s*", "", 1)
  svg = svg:gsub("^<!%-%- This file was generated by dvisvgm [%d%.]+ %-%->%s*", "", 1)
  svg = svg:gsub("(%sid=)(['\"])", "%1%2" .. prefix)
  svg = svg:gsub("([%s:]href=)(['\"])#", "%1%2#" .. prefix)   -- href and xlink:href
  return (svg:gsub("^<svg[^>]*>", function(tag)
    return (tag:gsub("(%s)(%a+)=(['\"])([%d%.]+)pt%3", function(sp, attr, q, bp)
      if attr ~= "width" and attr ~= "height" then return nil end
      return string.format("%s%s=%s%.3fem%s", sp, attr, q, tonumber(bp) / EM_IN_BP, q)
    end))
  end, 1))
end

local count = 0

function CodeBlock(el)
  if not el.classes:includes("tikz") then return nil end
  count = count + 1
  local alt = el.attributes["fig-alt"] or ""
  local where = describe(count, alt)
  local key = table.concat(LATEX_ARGS, " ") .. "\n"
    .. table.concat(DVISVGM_ARGS, " ") .. "\n" .. PREAMBLE .. el.text
  local path = pandoc.path.join({ cache, pandoc.sha1(key) .. ".svg" })
  local svg = read(path)
  local cached = svg ~= nil
  if not cached then
    local error, fix
    svg, error, fix = render(el.text)
    if not svg then fail(where, error, fix) end
  end
  if #svg > MAX_SVG then
    fail(where, string.format("its SVG is larger than %d MB (%d KB), the limit for "
      .. "one diagram.", MAX_SVG // (1024 * 1024), #svg // 1024),
      "draw it with fewer elements, or split it into several diagrams.")
  end
  local problem = check_svg(svg)
  if problem then
    fail(where, "the SVG drawn from this diagram is not allowed: " .. problem .. ".",
      "draw only with TikZ commands: raw SVG (\\special) is not allowed in "
        .. "diagrams.")
  end
  local error, fix = check_colors(svg, el.text)
  if error then fail(where, error, fix) end
  if not cached then
    local written, err = write(path, svg)
    if not written then
      fail(where, "could not save the drawing in the diagram cache, " .. cache
        .. ": " .. err .. ".", "check that the folder can be written, or delete it, "
        .. "then build again.")
    end
  end
  local attrs = 'class="tikz-diagram"'
  if alt ~= "" then
    local label = alt:gsub("&", "&amp;"):gsub('"', "&quot;"):gsub("<", "&lt;")
    attrs = attrs .. ' role="img" aria-label="' .. label .. '"'
  end
  local figure = "<figure " .. attrs .. ">" .. place(svg, count) .. "</figure>"
  return pandoc.RawBlock("html", figure)
end
