-- refs.lua: a page that cites anything gets a "References" section at the end.
-- It is not numbered (see layout.lua).
local function cites(doc)
  local found = false
  doc:walk({ Cite = function() found = true end })
  return found
end

function Pandoc(doc)
  if cites(doc) then
    local attr = pandoc.Attr("references", { "unnumbered" })
    doc.blocks:insert(pandoc.Header(2, "References", attr))
    doc.blocks:insert(pandoc.Div({}, pandoc.Attr("refs")))
  end
  return doc
end
