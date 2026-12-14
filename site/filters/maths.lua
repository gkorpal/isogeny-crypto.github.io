-- maths.lua: maths looks as LaTeX sets it, where Pandoc's MathML differs.
--
-- The filter rewrites the TeX of every formula before Pandoc converts it.
--
-- 1. Brackets stretch only where the TeX says so.
-- Pandoc 3.1.11 marks every ( ) [ ] | in a formula as stretchy in MathML, so
-- E_0[2^{2a}] gets brackets as tall as the exponent, which crowd it. In LaTeX
-- only \left, \right and \middle stretch. Pandoc writes a bracket inside
-- braces, {[}, as not stretchy, so this filter rewrites the TeX of every
-- formula before Pandoc converts it: each plain ( ) [ ] | becomes {(} {)}
-- {[} {]} {|}.
--
-- 2. Symbols Pandoc writes differently from LaTeX (found in step 4 of the
-- launch plan, checked with Pandoc 3.1.11):
--   * a plain * becomes {∗}: Pandoc writes the keyboard asterisk, which sits
--     high; LaTeX's is the centered ∗ (U+2217);
--   * \setminus becomes {\smallsetminus}: Pandoc writes a keyboard backslash,
--     with no operator spacing; this gives ∖ (U+2216);
--   * \tilde becomes \overset{˜}: Pandoc writes \tilde as a combining
--     character (U+0303), which browsers place off-center; this gives the
--     spacing tilde ˜ (U+02DC), still marked as an accent.
-- \hat, \check and the wide accents could not be fixed this way: no TeX gives
-- Pandoc's MathML a centered accent for them.
--
-- Everywhere, the filter leaves alone:
--   * the delimiter after \left, \right, \middle and \big, \Bigl, ...;
--   * escaped characters (\{ \| ...);
--   * the optional argument of \sqrt[...] and the spacing in \\[...];
--   * \begin{...}, its optional argument, an array's column spec, and \end{...};
--   * the argument of \text{...} and the other text commands;
--   * comments (% to the end of the line).
-- The page files are not changed. build.py undoes each rewrite in the TeX it
-- quotes (the MathML annotation and warnings), so readers and contributors
-- see what was written; keep its REWRITES in step with this filter.
--
-- Written from scratch for the wiki.

local BRACKETS = { ["("] = true, [")"] = true, ["["] = true, ["]"] = true, ["|"] = true }

-- Commands whose next delimiter is kept as written.
local function takes_delimiter(name)
  return name == "left" or name == "right" or name == "middle"
      or name:match("^[bB]igg?[lrm]?$") ~= nil
end

-- Commands whose braced argument is text, copied as written.
local TEXT = {
  text = true, textrm = true, textit = true, textbf = true, textsf = true, texttt = true,
  textnormal = true, textup = true, mbox = true, hbox = true, operatorname = true,
  label = true, tag = true,
}

-- Environments whose first braced argument is a column spec, like {c|c}.
local COLUMNS = { array = true, subarray = true }

-- The position just after the group that opens at s[i] ("{" or "["), or
-- #s + 1 if it is never closed. Braces nest; for "[", the closing "]" counts
-- only outside braces, as in LaTeX.
local function group_end(s, i)
  local open = s:sub(i, i)
  local close = open == "{" and "}" or "]"
  local depth, j = 0, i + 1
  while j <= #s do
    local c = s:sub(j, j)
    if c == "\\" then
      j = j + 2
    else
      if c == "{" then
        depth = depth + 1
      elseif c == "}" then
        if open == "{" and depth == 0 then return j + 1 end
        depth = depth - 1
      elseif c == close and depth == 0 then
        return j + 1
      end
      j = j + 1
    end
  end
  return #s + 1
end

local function skip_spaces(s, i)
  return (s:find("[^ \t\n]", i)) or #s + 1
end

local rewrite

-- Copies an optional argument [...] at i, if there is one, rewriting inside
-- it only when inner is true. Returns the copied text and the next position.
local function optional(s, i, inner)
  local j = skip_spaces(s, i)
  if s:sub(j, j) ~= "[" then return "", i end
  local e = group_end(s, j)
  local closed = e - 1 > j and s:sub(e - 1, e - 1) == "]"
  local body = s:sub(j + 1, closed and e - 2 or e - 1)
  return s:sub(i, j) .. (inner and rewrite(body) or body) .. (closed and "]" or ""), e
end

-- Copies a braced group {...} at i (after spaces) as written, if there is one.
local function verbatim_group(s, i)
  local j = skip_spaces(s, i)
  if s:sub(j, j) ~= "{" then return "", i end
  local e = group_end(s, j)
  return s:sub(i, e - 1), e
end

rewrite = function(s)
  local out, i = {}, 1
  while i <= #s do
    local c = s:sub(i, i)
    if c == "\\" then
      local name = s:match("^%a+", i + 1)
      if name then
        out[#out + 1] = "\\" .. name
        i = i + 1 + #name
        if s:sub(i, i) == "*" and TEXT[name] then   -- \operatorname*{...}: the star kept as written
          out[#out + 1] = "*"
          i = i + 1
        end
        if name == "tilde" then
          out[#out] = "\\overset{˜}"
        elseif name == "setminus" then
          out[#out] = "{\\smallsetminus}"
        elseif takes_delimiter(name) then
          -- The delimiter: one character, or a command such as \{ or \langle.
          local j = skip_spaces(s, i)
          local d = s:match("^\\%a+", j) or s:sub(j, j + (s:sub(j, j) == "\\" and 1 or 0))
          out[#out + 1] = s:sub(i, j - 1) .. d
          i = j + #d
        elseif name == "sqrt" then
          local text
          text, i = optional(s, i, true)
          out[#out + 1] = text
        elseif TEXT[name] then
          local text
          text, i = verbatim_group(s, i)
          out[#out + 1] = text
        elseif name == "end" then
          local text
          text, i = verbatim_group(s, i)
          out[#out + 1] = text
        elseif name == "begin" then
          local env, text = s:match("^%s*{([^}]*)}", i), nil
          text, i = verbatim_group(s, i)
          out[#out + 1] = text
          text, i = optional(s, i, false)
          out[#out + 1] = text
          if env and COLUMNS[env] then
            text, i = verbatim_group(s, i)
            out[#out + 1] = text
          end
        end
      else
        -- A control symbol: \{ \| \, \\ ...
        local sym = s:sub(i, i + 1)
        out[#out + 1] = sym
        i = i + 2
        if sym == "\\\\" then
          if s:sub(i, i) == "*" then   -- \\* : a line break, the star kept as written
            out[#out + 1] = "*"
            i = i + 1
          end
          local text
          text, i = optional(s, i, false)
          out[#out + 1] = text
        end
      end
    elseif c == "%" then
      local e = s:find("\n", i) or #s
      out[#out + 1] = s:sub(i, e)
      i = e + 1
    elseif BRACKETS[c] then
      out[#out + 1] = "{" .. c .. "}"
      i = i + 1
    elseif c == "*" then
      out[#out + 1] = "{∗}"
      i = i + 1
    else
      local j = s:find("[\\%%()%[%]|*]", i) or #s + 1
      out[#out + 1] = s:sub(i, j - 1)
      i = j
    end
  end
  return table.concat(out)
end

function Math(el)
  el.text = rewrite(el.text)
  return el
end
