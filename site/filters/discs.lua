-- discs.lua
-- Draws []{r=50 b=50} spans (the legend in index.qmd, the lists from
-- schemes.lua) as a small disc: one ingredient fills it, several split it
-- clockwise from 12 o'clock in r, b, g order (CONTRIBUTING.md, "Home-page lists").
--
-- Each ingredient has a color from the wiki's palette and a pattern, so the
-- discs read with any color vision, in grayscale and in print, and a label,
-- which screen readers hear ("torsion points 50%, quaternion algebra 50%").
-- To add an ingredient, add a row to INGREDIENTS, its pattern to PATTERNS if
-- it needs a new one, and its color class to site/css/style.css; the
-- color tests (site/tests/test_colors.py) check each has all three.
--
-- The patterns are defined once per page, in a hidden SVG before the first
-- disc. Written from scratch for the wiki.

-- key, label, CSS class of its color (style.css), pattern id (or nil: solid)
local INGREDIENTS = {
  { key = "r", label = "torsion points", class = "disc-r", pattern = nil },
  { key = "b", label = "quaternion algebra", class = "disc-b", pattern = "disc-stripes" },
  { key = "g", label = "group action", class = "disc-g", pattern = "disc-dots" },
}

-- Each pattern is the ingredient's color with marks in the page's color.
-- The disc is drawn on a 20 x 20 grid; at 1em, a pattern repeats every 4–5 px.
local PATTERNS = {
  ["disc-stripes"] = function(class)
    return '<pattern id="disc-stripes" width="5" height="5" patternUnits="userSpaceOnUse" '
        .. 'patternTransform="rotate(45)"><rect class="' .. class .. '" width="5" height="5"/>'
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
  for _, ing in ipairs(INGREDIENTS) do
    if ing.pattern then parts[#parts + 1] = PATTERNS[ing.pattern](ing.class) end
  end
  return '<svg class="disc-defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
      .. table.concat(parts) .. "</defs></svg>"
end

local function paint(ing)
  if ing.pattern then return 'fill="url(#' .. ing.pattern .. ')"' end
  return 'class="' .. ing.class .. '"'
end

local C, R = 10, 9.25   -- center and radius on the 20 x 20 grid

local function point(fraction)
  local a = 2 * math.pi * fraction
  return string.format("%.3f %.3f", C + R * math.sin(a), C - R * math.cos(a))
end

local function percent(x)
  return (x == math.floor(x)) and string.format("%d%%", x) or string.format("%g%%", x)
end

function Span(el)
  local stops, total = {}, 0
  for _, ing in ipairs(INGREDIENTS) do
    local pct = tonumber(el.attributes[ing.key] or "")
    if pct and pct > 0 then
      stops[#stops + 1] = { ing = ing, pct = pct }
      total = total + pct
    end
  end
  if #stops == 0 then
    return nil -- not one of ours, leave untouched
  end

  local shapes, labels = {}, {}
  if #stops == 1 then
    shapes[1] = string.format('<circle cx="%d" cy="%d" r="%g" %s/>', C, C, R, paint(stops[1].ing))
    labels[1] = stops[1].ing.label
  else
    local cursor = 0
    for _, s in ipairs(stops) do
      local from, to = cursor / total, (cursor + s.pct) / total
      shapes[#shapes + 1] = string.format('<path d="M%d %d L%s A%g %g 0 %d 1 %sZ" %s/>',
        C, C, point(from), R, R, (to - from > 0.5) and 1 or 0, point(to), paint(s.ing))
      labels[#labels + 1] = s.ing.label .. " " .. percent(s.pct)
      cursor = cursor + s.pct
    end
  end
  shapes[#shapes + 1] = string.format('<circle class="disc-ring" cx="%d" cy="%d" r="%g"/>', C, C, R)

  local svg = '<svg class="scheme-disc" viewBox="0 0 20 20" role="img" aria-label="'
      .. table.concat(labels, ", ") .. '">' .. table.concat(shapes) .. "</svg>"
  if not defined then
    defined = true
    svg = defs() .. svg
  end
  return pandoc.RawInline("html", svg)
end
