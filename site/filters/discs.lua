-- discs.lua
-- Draws the home page's discs: each scheme's share of each technique.
--
--   []{torsion=50 quaternion=50}   a disc (the lists that schemes.lua builds
--                                  from schemes.yml): one technique fills it,
--                                  several split it clockwise from 12 o'clock
--                                  in the order of TECHNIQUES
--   []{.disc-legend}               the legend: every technique's disc and name
--
-- Each technique has a color from the wiki's palette and a pattern, so the
-- discs read with any color vision, in grayscale and in print, and a label,
-- which screen readers hear ("torsion points 50%, quaternion algebra 50%").
--
-- TECHNIQUES is the one list of techniques: lint and `make add-scheme` take
-- the keys from it (site/tools/wiki.py), and the legend is drawn from it. To
-- add a technique, add a row, its pattern to PATTERNS, its color class to
-- site/css/style.css, and a checkbox to the Propose a scheme form
-- (.github/ISSUE_TEMPLATE/propose-scheme.yml); site/tests/test_colors.py
-- checks all four. The palette has two colors left (brown, purple).
--
-- The patterns are defined once per page, in a hidden SVG before the first
-- disc. Written from scratch for the wiki.

-- key (in schemes.yml), label, CSS class of its color (style.css), pattern id
-- (or nil: solid)
local TECHNIQUES = {
  { key = "torsion", label = "torsion points", class = "disc-torsion", pattern = nil },
  { key = "quaternion", label = "quaternion algebra",
    class = "disc-quaternion", pattern = "disc-stripes" },
  { key = "group-action", label = "group action",
    class = "disc-group-action", pattern = "disc-dots" },
}

-- Each pattern is the technique's color with marks in the page's color.
-- The disc is drawn on a 20 x 20 grid; at 1em, a pattern repeats every 4–5 px.
local PATTERNS = {
  ["disc-stripes"] = function(class)
    return '<pattern id="disc-stripes" width="5" height="5" '
        .. 'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        .. '<rect class="' .. class .. '" width="5" height="5"/>'
        .. '<rect class="disc-paper" width="1.8" height="5"/></pattern>'
  end,
  ["disc-dots"] = function(class)
    return '<pattern id="disc-dots" width="5" height="5" patternUnits="userSpaceOnUse">'
        .. '<rect class="' .. class .. '" width="5" height="5"/>'
        .. '<circle class="disc-paper" cx="2.5" cy="2.5" r="1.25"/></pattern>'
  end,
}

local defined = false   -- the patterns are written before the first disc on a page

local function defs()
  local parts = {}
  for _, t in ipairs(TECHNIQUES) do
    if t.pattern then parts[#parts + 1] = PATTERNS[t.pattern](t.class) end
  end
  return '<svg class="disc-defs" width="0" height="0" aria-hidden="true" '
      .. 'focusable="false"><defs>'
      .. table.concat(parts) .. "</defs></svg>"
end

local function paint(t)
  if t.pattern then return 'fill="url(#' .. t.pattern .. ')"' end
  return 'class="' .. t.class .. '"'
end

local C, R = 10, 9.25   -- center and radius on the 20 x 20 grid

local function point(fraction)
  local a = 2 * math.pi * fraction
  return string.format("%.3f %.3f", C + R * math.sin(a), C - R * math.cos(a))
end

local function percent(x)
  return (x == math.floor(x)) and string.format("%d%%", x) or string.format("%g%%", x)
end

-- The SVG of a disc split into stops ({ t = technique, pct = share }, in order).
local function disc(stops)
  local total = 0
  for _, s in ipairs(stops) do total = total + s.pct end

  local shapes, labels = {}, {}
  if #stops == 1 then
    shapes[1] = string.format('<circle cx="%d" cy="%d" r="%g" %s/>',
      C, C, R, paint(stops[1].t))
    labels[1] = stops[1].t.label
  else
    local cursor = 0
    for _, s in ipairs(stops) do
      local from, to = cursor / total, (cursor + s.pct) / total
      shapes[#shapes + 1] = string.format('<path d="M%d %d L%s A%g %g 0 %d 1 %sZ" %s/>',
        C, C, point(from), R, R, (to - from > 0.5) and 1 or 0, point(to), paint(s.t))
      labels[#labels + 1] = s.t.label .. " " .. percent(s.pct)
      cursor = cursor + s.pct
    end
  end
  shapes[#shapes + 1] = string.format(
    '<circle class="disc-ring" cx="%d" cy="%d" r="%g"/>', C, C, R)

  local svg = '<svg class="scheme-disc" viewBox="0 0 20 20" role="img" aria-label="'
      .. table.concat(labels, ", ") .. '">' .. table.concat(shapes) .. "</svg>"
  if not defined then
    defined = true
    svg = defs() .. svg
  end
  return pandoc.RawInline("html", svg)
end

-- The legend: "<disc> torsion points; <disc> quaternion algebra; ...".
local function legend()
  local out = pandoc.List()
  for i, t in ipairs(TECHNIQUES) do
    if i > 1 then out:extend({ pandoc.Str(";"), pandoc.Space() }) end
    out:insert(disc({ { t = t, pct = 100 } }))
    out:insert(pandoc.Space())
    out:extend(pandoc.Inlines(t.label))
  end
  return out
end

function Span(el)
  if el.classes:includes("disc-legend") then
    return legend()
  end
  local stops = {}
  for _, t in ipairs(TECHNIQUES) do
    local pct = tonumber(el.attributes[t.key] or "")
    if pct and pct > 0 then
      stops[#stops + 1] = { t = t, pct = pct }
    end
  end
  if #stops == 0 then
    return nil -- not one of ours, leave untouched
  end
  return disc(stops)
end
