-- refs.lua: a page that cites anything gets a "References" section at the end.
local function cites(doc)
  local found = false
  doc:walk({ Cite = function() found = true end })
  return found
end

function Pandoc(doc)
  if cites(doc) then
    doc.blocks:insert(pandoc.Header(2, "References", pandoc.Attr("references")))
    doc.blocks:insert(pandoc.Div({}, pandoc.Attr("refs")))
  end
  return doc
end
