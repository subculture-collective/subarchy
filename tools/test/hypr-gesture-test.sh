#!/usr/bin/env bash
# The default touchpad gestures (default/hypr/gestures.lua): your own
# gesture on the same fingers and direction replaces one, and
# sub.gestures_off() removes them all. The Lua runs with a stand-in `hl`
# that refuses overlaps as Hyprland does; where Hyprland is installed, the
# same user configs must also pass --verify-config.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "hypr-gesture-test: $*" >&2; exit 1; }
lua=$(command -v lua5.4 || command -v lua || true)
[[ -n $lua ]] || { echo "hypr-gesture-test: lua not installed, skipped"; exit 0; }

home=$(mktemp -d)
trap 'rm -rf -- "$home"' EXIT

swipe() { # fingers direction [more fields]
  echo "hl.gesture({ fingers = $1, direction = \"$2\", action = ${3:-\"close\"} })"
}

# Prints the gestures left after the defaults and the user's lines, in order.
run() {
  printf '%s\n' "$@" >"$home/user.lua"
  SUBCULT_PATH=$root "$lua" - "$home/user.lua" <<'LUA'
local registered = {}
local canon = { l = "left", r = "right", u = "up", top = "up", t = "up", d = "down",
  bottom = "down", b = "down", horiz = "horizontal", vert = "vertical" }
local axis = { left = "horizontal", right = "horizontal", horizontal = "horizontal",
  up = "vertical", down = "vertical", vertical = "vertical" }
local function dir(g) local d = g.direction:lower() return canon[d] or d end
hl = { dispatch = function() end, dsp = { global = function(n) return n end } }
hl.gesture = function(g)
  for i, o in ipairs(registered) do
    if o.fingers == g.fingers and (o.mods or "") == (g.mods or "") then
      if g.action == "unset" then
        if dir(o) == dir(g) then table.remove(registered, i) return end
      elseif dir(o) == axis[dir(g)] or dir(o) == dir(g) or (axis[dir(g)] and dir(o) == "swipe") then
        error("overshadowed: " .. dir(o) .. " then " .. dir(g))
      end
    end
  end
  assert(g.action ~= "unset", "can't remove a non-existent gesture")
  registered[#registered + 1] = g
end
sub = {}
dofile(os.getenv("SUBCULT_PATH") .. "/default/hypr/gestures.lua")
dofile(arg[1])
local out = {}
for _, g in ipairs(registered) do
  out[#out + 1] = g.fingers .. (g.mods and ("+" .. g.mods) or "") .. ":" .. dir(g) .. "=" ..
    (type(g.action) == "string" and g.action or "overview")
end
print(table.concat(out, " "))
LUA
}

defaults="3:horizontal=workspace 3:up=overview 3:down=overview"
check() { # expected, then the user's lines
  local want=$1 got
  shift
  got=$(run "$@") || fail "errored for: $*"
  [[ $got == "$want" ]] || fail "for '$*' got '$got', want '$want'"
  # The real compositor agrees: no overlap is reported.
  if command -v Hyprland >/dev/null; then
    { echo "dofile(\"$root/default/hypr/bootstrap.lua\")"; echo 'require("default.hypr.subcult")'; printf '%s\n' "$@"; } >"$home/hyprland.lua"
    SUBCULT_PATH=$root HOME=$home XDG_RUNTIME_DIR=$home Hyprland --verify-config -c "$home/hyprland.lua" >"$home/verify" 2>&1 || true
    grep -qx 'config ok' "$home/verify" || fail "Hyprland rejects '$*': $(sed -n '/Config parsing result/,$p' "$home/verify")"
  fi
}

check "$defaults"
# The same fingers and axis: yours stays, the default goes.
check "3:up=overview 3:down=overview 3:horizontal=close" "$(swipe 3 horizontal)"
check "3:up=overview 3:down=overview 3:left=close" "$(swipe 3 left)"
check "3:horizontal=workspace 3:down=overview 3:up=close" "$(swipe 3 TOP)"
check "3:horizontal=workspace 3:vertical=close" "$(swipe 3 vertical)"
check "3:swipe=close" "$(swipe 3 swipe)"
# Other fingers or a modifier do not overlap.
check "$defaults 4:horizontal=close" "$(swipe 4 horizontal)"
check "$defaults 3+SUPER:horizontal=close" 'hl.gesture({ fingers = 3, direction = "horizontal", mods = "SUPER", action = "close" })'
# Reversal: one default, or all of them.
check "3:horizontal=workspace 3:down=overview" 'hl.gesture({ fingers = 3, direction = "up", action = "unset" })'
check "" 'sub.gestures_off()'
check "3:up=close" "$(swipe 3 up)" 'sub.gestures_off()'
check "3:horizontal=close" 'sub.gestures_off()' "$(swipe 3 horizontal)"

echo "hypr-gesture-test: ok"
