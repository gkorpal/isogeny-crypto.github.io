-- tikz.lua: ```{.tikz fig-alt="..."} blocks become inline SVG, drawn by LaTeX
-- (shell escape off) and dvisvgm (fonts embedded). SVGs are cached by a hash
-- of the source, so only new or changed diagrams are compiled.
local cache = assert(os.getenv("TIKZ_CACHE"), "tikz.lua: TIKZ_CACHE not set")
-- Tool paths, set by the Makefile (make LATEX=... DVISVGM=...).
local LATEX = os.getenv("LATEX") or "latex"
local DVISVGM = os.getenv("DVISVGM") or "dvisvgm"
pandoc.system.make_directory(cache, true)

local PREAMBLE = [[
\documentclass{article}
\def\pgfsysdriver{pgfsys-dvisvgm.def}
\usepackage{amsmath,amssymb,tikz,tikz-cd}
\pagestyle{empty}
\begin{document}
]]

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

local function render(src)
  return pandoc.system.with_temporary_directory("tikz", function(dir)
    write(pandoc.path.join({ dir, "d.tex" }), PREAMBLE .. src .. "\n\\end{document}\n")
    local ok, err = pcall(pandoc.pipe, LATEX,
      { "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
        "-output-directory=" .. dir, pandoc.path.join({ dir, "d.tex" }) }, "")
    if not ok then
      local log = read(pandoc.path.join({ dir, "d.log" })) or ""
      error("TikZ diagram failed in " .. tostring(PANDOC_STATE.input_files[1]) .. ":\n"
            .. (log:match("\n(! .-)\n\n") or tostring(err)))
    end
    pandoc.pipe(DVISVGM, { "--font-format=woff2", "--bbox=min", "--exact-bbox", "--optimize",
      "-o", pandoc.path.join({ dir, "d.svg" }), pandoc.path.join({ dir, "d.dvi" }) }, "")
    return read(pandoc.path.join({ dir, "d.svg" }))
  end)
end

function CodeBlock(el)
  if not el.classes:includes("tikz") then return nil end
  local path = pandoc.path.join({ cache, pandoc.sha1(PREAMBLE .. el.text) .. ".svg" })
  local svg = read(path)
  if not svg then
    svg = render(el.text)
    write(path, svg)
  end
  svg = svg:gsub("^<%?xml.-%?>%s*", "")
  local alt = el.attributes["fig-alt"] or ""
  local attrs = 'class="tikz-diagram"'
  if alt ~= "" then
    attrs = attrs .. ' role="img" aria-label="' .. alt:gsub("&", "&amp;"):gsub('"', "&quot;"):gsub("<", "&lt;") .. '"'
  end
  return pandoc.RawBlock("html", "<figure " .. attrs .. ">" .. svg .. "</figure>")
end
