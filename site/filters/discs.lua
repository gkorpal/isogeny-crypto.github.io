-- discs.lua
-- Draws []{r=50 b=50} spans (the legend in index.qmd, the lists from
-- schemes.lua) as a coloured disc: one colour is solid, several split it
-- clockwise from 12 o'clock in r, b, g order. r torsion points, b quaternion
-- algebra, g group action (CONTRIBUTING.md, "Home-page lists").

local order = { "r", "b", "g" }
local color_var = {
  r = "var(--dot-red)",
  b = "var(--dot-blue)",
  g = "var(--dot-green)",
}

function Span(el)
  local stops = {}
  for _, key in ipairs(order) do
    local raw = el.attributes[key]
    if raw then
      local pct = tonumber(raw)
      if pct and pct > 0 then
        table.insert(stops, { key = key, pct = pct })
      end
    end
  end

  if #stops == 0 then
    return nil -- not one of ours, leave untouched
  end

  local css
  if #stops == 1 then
    css = "background: " .. color_var[stops[1].key] .. ";"
  else
    local parts = {}
    local cursor = 0
    for _, s in ipairs(stops) do
      local from, to = cursor, cursor + s.pct
      table.insert(parts, color_var[s.key] .. " " .. from .. "% " .. to .. "%")
      cursor = to
    end
    css = "background: conic-gradient(" .. table.concat(parts, ", ") .. ");"
  end

  return pandoc.RawInline(
    "html",
    '<span class="scheme-disc" style="' .. css .. '"></span>'
  )
end