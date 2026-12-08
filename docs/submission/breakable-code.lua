-- Let long inline code (file paths, identifiers) wrap inside narrow PDF table cells:
-- emit \texttt with a break opportunity after / _ . - and every 18 characters otherwise.
local function esc(c)
  local map = { ["\\"]="\\textbackslash{}", ["{"]="\\{", ["}"]="\\}", ["#"]="\\#", ["$"]="\\$",
                ["%"]="\\%", ["&"]="\\&", ["_"]="\\_", ["^"]="\\^{}", ["~"]="\\~{}" }
  return map[c] or c
end
function Code(el)
  if not FORMAT:match("latex") then return nil end
  local out, run = {}, 0
  for _, cp in utf8.codes(el.text) do
    local c = utf8.char(cp)
    out[#out+1] = esc(c)
    run = run + 1
    if c == "/" or c == "_" or c == "." or c == "-" or c == "," then
      out[#out+1] = "\\allowbreak{}"; run = 0
    elseif run >= 18 then
      out[#out+1] = "\\allowbreak{}"; run = 0
    end
  end
  return pandoc.RawInline("latex", "\\texttt{" .. table.concat(out) .. "}")
end

-- Code blocks: wrap long lines instead of running past the margin (fvextra, small font).
function CodeBlock(el)
  if not FORMAT:match("latex") then return nil end
  return pandoc.RawBlock("latex",
    "\\begin{Verbatim}[breaklines=true,breakanywhere=true,fontsize=\\small]\n" .. el.text .. "\n\\end{Verbatim}")
end
