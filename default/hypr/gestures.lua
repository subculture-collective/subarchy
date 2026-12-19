-- Touchpad gestures: three fingers sideways moves between workspaces, up
-- opens the window overview and down closes it. To change them in
-- ~/.config/hypr/hyprland.lua: your own hl.gesture on the same fingers and
-- direction replaces the default, action = "unset" removes one, and
-- sub.gestures_off() removes them all.

local gesture = hl.gesture

local function shell(name)
  return function()
    hl.dispatch(hl.dsp.global("subcult:" .. name))
  end
end

local defaults = {
  { fingers = 3, direction = "horizontal", action = "workspace" },
  { fingers = 3, direction = "up", action = shell("overview") },
  { fingers = 3, direction = "down", action = shell("overview-close") },
}

for _, spec in ipairs(defaults) do
  gesture(spec)
end

local function remove(i)
  local d = defaults[i]
  defaults[i] = nil
  gesture({ fingers = d.fingers, direction = d.direction, action = "unset" })
end

function sub.gestures_off()
  for i in pairs(defaults) do
    remove(i)
  end
end

-- Hyprland's other spellings of a direction.
local spelled = { l = "left", r = "right", u = "up", top = "up", t = "up", d = "down",
  bottom = "down", b = "down", horiz = "horizontal", vert = "vertical" }

local function overlaps(yours, default)
  if yours == default or yours == "swipe" then
    return true
  end
  if default == "horizontal" then
    return yours == "left" or yours == "right"
  end
  return yours == "vertical"
end

-- Hyprland keeps the first of two overlapping gestures and reports the
-- second as a config error, so a default steps aside before yours is added.
-- A gesture with a modifier does not overlap.
hl.gesture = function(spec)
  if type(spec) == "table" and type(spec.direction) == "string" and (spec.mods or "") == "" then
    local yours = spec.direction:lower()
    yours = spelled[yours] or yours
    for i, d in pairs(defaults) do
      if d.fingers == tonumber(spec.fingers) and overlaps(yours, d.direction) then
        remove(i)
        -- Unsetting the default itself is now done.
        if spec.action == "unset" and yours == d.direction then
          return
        end
      end
    end
  end
  return gesture(spec)
end
