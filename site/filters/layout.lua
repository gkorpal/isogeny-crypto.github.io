-- layout.lua: page layout that Pandoc's HTML needs help with. Runs last of the
-- filters before citeproc, after refs.lua has added the References heading.
--
-- 1. Numbered headings, on pages built with `-M numbered=true` (scheme pages,
--    not the home page). Pandoc's own --number-sections counts from level 1,
--    so a page whose sections are "##" would read "0.1 Overview"; here "##"
--    counts from 1: "1 Overview", "2.1 Key Generation". A heading with the
--    class "unnumbered" (References) gets no number. The number goes in the
--    heading as <span class="header-section-number">, as Pandoc writes it, so
--    the table of contents shows it too. Anchors are not changed.
--
-- 2. Scroll boxes: display maths and tables are wrapped in an element of class
--    "scroll", which scrolls sideways on its own when it is wider than the
--    column (site/css/style.css), so a phone never scrolls the whole page.
--
-- Written from scratch for the wiki.

local function number_headings(blocks)
  local counts = {}   -- counts[2] is the "##" number, counts[3] the "###", ...
  return blocks:walk({
    Header = function(h)
      if h.level < 2 or h.classes:includes("unnumbered") then return nil end
      counts[h.level] = (counts[h.level] or 0) + 1
      for level = h.level + 1, 6 do counts[level] = nil end
      local parts = {}
      for level = 2, h.level do parts[#parts + 1] = tostring(counts[level] or 0) end
      local number = table.concat(parts, ".")
      h.content:insert(1, pandoc.Space())
      local label = pandoc.Span({ pandoc.Str(number) },
        { class = "header-section-number" })
      h.content:insert(1, label)
      h.attributes["data-number"] = number
      return h
    end,
  })
end

local scroll = {
  Math = function(m)
    if m.mathtype == "DisplayMath" then
      return pandoc.Span({ m }, { class = "scroll display-math" })
    end
  end,
  Table = function(t)
    return pandoc.Div({ t }, { class = "scroll" })
  end,
}

function Pandoc(doc)
  if doc.meta.numbered then
    doc.blocks = number_headings(doc.blocks)
  end
  doc.blocks = doc.blocks:walk(scroll)
  return doc
end
