-- Full Omarchy MIT notice: LICENSES/Omarchy-MIT.txt; installed at
-- /usr/share/licenses/subarchy/Omarchy-MIT.txt.
-- Helpers shared by Subarchy's Hyprland defaults and user configs.
-- Borrowed in shape from Omarchy's default/hypr/helpers.lua (MIT).

sub = sub or {}

-- Run a command as a scoped systemd unit in the uwsm session (ADR 0031).
function sub.launch(command)
  return "uwsm-app -- " .. command
end

-- Names the group the bindings after it belong to in the manual's Keys
-- page (tools/hypr/keymap.lua); Hyprland has no use for it.
function sub.section() end

-- Bind keys to a dispatcher, a Lua function, or a shell command given as a
-- string. The description is what Super+K lists; without one it does not.
function sub.bind(keys, description, action, options)
  local opts = options or {}
  opts.description = description
  if type(action) == "string" then
    action = hl.dsp.exec_cmd(action)
  end
  hl.bind(keys, action, opts)
end

-- A launcher alias as a dispatcher: the shell registers one global shortcut
-- per alias in ~/.config/subcult/launcher/aliases.json (ADR 0057).
--   sub.bind("SUPER + ALT + U", "Update", sub.alias("up"))
function sub.alias(name)
  return hl.dsp.global("subcult:alias." .. name)
end

-- Replace an existing binding.
function sub.rebind(keys, description, action, options)
  hl.unbind(keys)
  sub.bind(keys, description, action, options)
end
