-- tikz.lua: ```{.tikz fig-alt="..."} blocks become inline SVG figures.
--
-- A diagram is code written by a contributor, and its output goes into a
-- published page, so:
--   * LaTeX runs in its own temporary folder with shell escape off, and may
--     read and write files only there (openin_any=p, openout_any=p). A diagram
--     that tries to run a command (\write18) is rejected.
--   * dvisvgm draws glyphs as paths (--no-fonts), so the SVG needs no CSS.
--   * The SVG may use only the elements, attributes and values in ALLOWED
--     below. Anything else (scripts, styles, event handlers, links that point
--     outside the diagram) is rejected, before it is cached.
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
pandoc.system.make_directory(cache, true)

-- max_print_line: no line wrapping in the log, so errors are quoted whole.
local LATEX_ARGS = { "-no-shell-escape", "-cnf-line=openin_any=p", "-cnf-line=openout_any=p",
                     "-cnf-line=max_print_line=10000", "-interaction=nonstopmode", "-halt-on-error" }
-- --verbosity=3: errors and warnings only.
local DVISVGM_ARGS = { "--no-fonts", "--bbox=min", "--exact-bbox", "--optimize", "--verbosity=3" }

local PREAMBLE = [[
\documentclass{article}
\def\pgfsysdriver{pgfsys-dvisvgm.def}
\usepackage{amsmath,amssymb,tikz,tikz-cd}
\pagestyle{empty}
\begin{document}
]]
local PREAMBLE_LINES = select(2, PREAMBLE:gsub("\n", ""))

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

local function write(path, s)
  local f = assert(io.open(path, "wb"))
  f:write(s)
  f:close()
end

local function lines(s)
  local t = {}
  for line in (s .. "\n"):gmatch("([^\n]*)\n") do t[#t + 1] = line end
  return t
end

local function indent(s)
  return "  " .. s:gsub("\n", "\n  ")
end

-- --- error messages ----------------------------------------------------------

-- "schemes/key-establishment/sidh.md, diagram 1 ("SIDH key exchange. Alice's…")"
local function describe(n, alt)
  local page = tostring(PANDOC_STATE.input_files[1] or "(standard input)")
  if ROOT then page = pandoc.path.make_relative(page, ROOT) end
  page = page:gsub("\\", "/")
  alt = (alt or ""):gsub("%s+", " ")
  if alt == "" then
    alt = "no fig-alt"
  elseif pandoc.text.len(alt) > 60 then
    alt = pandoc.text.sub(alt, 1, 57) .. "…"
  end
  return string.format('%s, diagram %d ("%s")', page, n, alt)
end

-- Stop the build with a plain message (no Lua traceback).
local function fail(where, msg)
  io.stderr:write(where .. ":\n" .. indent(msg) .. "\n")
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
  local text = "TeX error: " .. table.concat(msg, "\n"):gsub("input line (%d+)", diagram_line)
  if lnum then
    local k = lnum - PREAMBLE_LINES
    if k >= 1 and k <= #src_lines then
      text = text .. string.format("\nat line %d of the diagram:\n  %s", k, src_lines[k])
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
  fill = plain, stroke = plain, ["stroke-width"] = plain, ["stroke-dasharray"] = plain,
  ["stroke-dashoffset"] = plain, ["stroke-linejoin"] = plain, ["stroke-linecap"] = plain,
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
    viewBox = matches("^" .. NUMBER .. "%s+" .. NUMBER .. "%s+" .. NUMBER .. "%s+" .. NUMBER .. "$"),
  },
  g = with_paint({ id = name }),
  defs = { id = name },
  path = with_paint({ id = name, d = plain }),
  use = with_paint({ id = name, x = plain, y = plain, ["xlink:href"] = internal, href = internal }),
}

local function shorten(s)
  s = s:gsub("%s+", " ")
  return pandoc.text.len(s) > 50 and pandoc.text.sub(s, 1, 47) .. "…" or s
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
      if not el then return "it contains markup diagrams may not use: <" .. shorten(tag) .. ">" end
      if #stack == 0 and el ~= "svg" then return "it does not start with <svg>" end
      if #stack > 0 and el == "svg" then return "it contains a nested <svg> element" end
      local allowed = ALLOWED[el]
      if not allowed then return "it contains a <" .. el .. "> element, which diagrams may not use" end
      local self_closing = rest:match("/%s*$") ~= nil
      rest = rest:gsub("/%s*$", "")
      local seen = {}
      rest = rest:gsub("%s+([%w:%-]+)%s*=%s*(['\"])(.-)%2", function(attr, _, value)
        seen[#seen + 1] = { attr, value }
        return ""
      end)
      if rest:find("%S") then return "it has a malformed <" .. el .. "> tag: <" .. shorten(tag) .. ">" end
      for _, av in ipairs(seen) do
        local attr, value = av[1], av[2]
        local test = allowed[attr]
        if not test then
          return "it has a " .. attr .. " attribute on <" .. el .. ">, which diagrams may not use"
        end
        if not test(value) then
          return "it has " .. attr .. "='" .. shorten(value) .. "' on <" .. el .. ">, which diagrams may not use"
        end
      end
      if not self_closing then stack[#stack + 1] = el end
    end
    pos = e + 1
  end
  if not done then return "it is not a complete <svg> element" end
  return nil
end

-- --- rendering ---------------------------------------------------------------

-- The SVG, or nil and what went wrong.

local function render(src)
  return pandoc.system.with_temporary_directory("tikz", function(dir)
    return pandoc.system.with_working_directory(dir, function()
      write("d.tex", PREAMBLE .. src .. "\n\\end{document}\n")
      local args = { table.unpack(LATEX_ARGS) }
      args[#args + 1] = "d.tex"
      local ok, err = pcall(pandoc.pipe, LATEX, args, "")
      local log = read("d.log") or ""
      if not ok then
        return nil, tex_error(log, src) or ("LaTeX did not run: " .. tostring(err))
      end
      if log:find("runsystem(", 1, true) then
        return nil, "the diagram tries to run a command (\\write18), which diagrams may not do."
      end
      args = { table.unpack(DVISVGM_ARGS) }
      for _, a in ipairs({ "-o", "d.svg", "d.dvi" }) do args[#args + 1] = a end
      ok, err = pcall(pandoc.pipe, DVISVGM, args, "")
      local svg = read("d.svg")
      if not ok or not svg then
        return nil, "dvisvgm could not convert the diagram to SVG (its message is printed above)."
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
  local key = table.concat(LATEX_ARGS, " ") .. "\n" .. table.concat(DVISVGM_ARGS, " ") .. "\n"
              .. PREAMBLE .. el.text
  local path = pandoc.path.join({ cache, pandoc.sha1(key) .. ".svg" })
  local svg = read(path)
  local cached = svg ~= nil
  if not cached then
    local problem
    svg, problem = render(el.text)
    if not svg then fail(where, problem) end
  end
  local problem = check_svg(svg)
  if problem then
    fail(where, "the SVG drawn from this diagram is not allowed: " .. problem .. ".\n"
                .. "Diagrams may only draw with TikZ; raw SVG (\\special) is not allowed.")
  end
  if not cached then write(path, svg) end
  local attrs = 'class="tikz-diagram"'
  if alt ~= "" then
    attrs = attrs .. ' role="img" aria-label="' .. alt:gsub("&", "&amp;"):gsub('"', "&quot;"):gsub("<", "&lt;") .. '"'
  end
  return pandoc.RawBlock("html", "<figure " .. attrs .. ">" .. place(svg, count) .. "</figure>")
end
