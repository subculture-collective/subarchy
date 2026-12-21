-- Prints the default key bindings as JSON, in order: what bindings.lua
-- (or the file given) binds, read by running it with a stand-in `hl`.
-- Fails when two bindings share a key.
--
--   SUBCULT_PATH=. lua tools/hypr/keymap.lua [bindings.lua] >tools/site/keys.json

local root = os.getenv("SUBCULT_PATH") or "."

-- Any call or index on the stand-in gives another one, so dispatchers can
-- be built without a compositor.
local stub
stub = setmetatable({}, { __index = function() return stub end, __call = function() return stub end })

-- The same key under two names, as on a US keyboard.
local same = { minus = "code:20", equal = "code:21", grave = "code:49", slash = "code:61" }
for n = 1, 10 do
  same[tostring(n % 10)] = "code:" .. (n + 9)
end

local binds, section, taken, clashes = {}, "", {}, {}
hl = setmetatable({}, { __index = function() return stub end })
hl.bind = function(keys, _, options)
  local mods, key = {}, nil
  for part in (keys .. " + "):gmatch("(.-)%s*%+%s+") do
    local lower = part:lower()
    if lower == "super" or lower == "ctrl" or lower == "alt" or lower == "shift" then
      mods[lower] = true
    else
      key = part
    end
  end
  local held = {}
  for _, m in ipairs({ "super", "ctrl", "alt", "shift" }) do
    if mods[m] then held[#held + 1] = m end
  end
  local lower = key:lower()
  local id = table.concat(held, "+") .. " " .. (same[lower] or lower)
  if taken[id] then
    clashes[#clashes + 1] = keys .. " is bound twice: " .. taken[id] .. ", " .. (options.description or "no description")
  end
  taken[id] = options.description or "no description"
  if options.description then
    binds[#binds + 1] = { section = section, mods = held, key = key, description = options.description }
  end
end

dofile(root .. "/default/hypr/helpers.lua")
sub.section = function(name) section = name end
dofile(arg[1] or root .. "/default/hypr/bindings.lua")

if #clashes > 0 then
  io.stderr:write("keymap: ", table.concat(clashes, "\nkeymap: "), "\n")
  os.exit(1)
end

local function quote(s)
  return '"' .. s:gsub('[%c"\\]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
end
local out = {}
for _, b in ipairs(binds) do
  local mods = {}
  for i, m in ipairs(b.mods) do mods[i] = quote(m) end
  out[#out + 1] = string.format('{"section": %s, "mods": [%s], "key": %s, "description": %s}',
    quote(b.section), table.concat(mods, ", "), quote(b.key), quote(b.description))
end
print('{"_source": "default/hypr/bindings.lua; refresh with make site-keys", "bindings": [\n  '
  .. table.concat(out, ",\n  ") .. "\n]}")
