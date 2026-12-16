-- biblinks.lua: runs after citeproc. Each reference's title links to the
-- entry's url field (the ePrint, where there is one), never to its DOI.
-- Pandoc links the title to the DOI whenever an entry has one; the wiki keeps
-- doi fields in references.bib for maintenance only.
--
-- Written from scratch for the wiki.

-- citation key -> url, from the files given with --bibliography.
local function urls(meta)
  local found = {}
  local files = meta.bibliography
  if not files then return found end
  if pandoc.utils.type(files) ~= "List" then files = { files } end
  for _, file in ipairs(files) do
    local path = pandoc.utils.stringify(file)
    local f = assert(io.open(path, "r"), "biblinks.lua: cannot read " .. path)
    local refs = pandoc.read(f:read("a"), "bibtex").meta.references or {}
    f:close()
    for _, ref in ipairs(refs) do
      if ref.url then
        found[pandoc.utils.stringify(ref.id)] = pandoc.utils.stringify(ref.url)
      end
    end
  end
  return found
end

function Pandoc(doc)
  local url = urls(doc.meta)
  return doc:walk({
    Div = function(div)
      local key = div.identifier:match("^ref%-(.+)$")
      if not (key and url[key]) then return nil end
      return div:walk({
        Link = function(link)
          if link.target:match("^https?://doi%.org/") then
            link.target = url[key]
            return link
          end
        end,
      })
    end,
  })
end
