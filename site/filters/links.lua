-- links.lua: site-absolute links to source pages ("/schemes/x/y.qmd#a",
-- "/index.md") become relative links to the built pages ("../../schemes/x/y.html#a"),
-- so the site works at any address: the domain root, a project subpath, or file://.
local root = os.getenv("PAGE_ROOT") or ""

function Link(el)
  local path, anchor = el.target:match("^/([^#]+)%.q?md(#?.*)$")
  if path then
    el.target = root .. path .. ".html" .. anchor
    return el
  end
end
