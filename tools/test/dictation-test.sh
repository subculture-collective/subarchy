#!/usr/bin/env bash
# `subcult dictation toggle` (#353), with stand-ins for systemctl, voxtype,
# notify-send and sleep: with no model downloaded it notifies how to get one
# and starts nothing; with one, a stopped service is started and dictation
# toggled once the daemon reports idle; a running service is only toggled; a
# daemon that never reports idle gets a notice and no toggle.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "dictation-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin" "$work/data"
export CT="$work" PATH="$work/bin:$PATH" HOME="$work/home" XDG_DATA_HOME="$work/data" XDG_CONFIG_HOME="$work/home/.config"

# State: $CT/active exists when the service runs; $CT/idle when voxtype
# status reports idle. Every call is logged to $CT/log.
cat >"$work/bin/systemctl" <<'STUB'
#!/bin/bash
echo "systemctl $*" >>"$CT/log"
case $* in
"--user is-active --quiet voxtype.service") [[ -e $CT/active ]] ;;
"--user start voxtype.service") touch "$CT/active"; [[ -e $CT/never-idle ]] || touch "$CT/idle" ;;
*) exit 2 ;;
esac
STUB
cat >"$work/bin/voxtype" <<'STUB'
#!/bin/bash
echo "voxtype $*" >>"$CT/log"
case $* in
status) [[ -e $CT/idle ]] && echo idle || echo stopped ;;
"record toggle") ;;
*) exit 2 ;;
esac
STUB
cat >"$work/bin/notify-send" <<'STUB'
#!/bin/bash
echo "notify-send $*" >>"$CT/log"
STUB
printf '#!/bin/bash\n' >"$work/bin/sleep"
chmod +x "$work"/bin/*
export PATH="$work/bin:$root/bin:$PATH"

reset() { rm -f "$work"/{log,active,idle,never-idle}; : >"$work/log"; }

# No model folder: a notice that names the command, nothing started.
reset
subcult-dictation-toggle
grep -q '^notify-send .*voxtype setup model' "$work/log" || fail "no model: no notice: $(cat "$work/log")"
grep -q 'start\|record' "$work/log" && fail "no model: started something: $(cat "$work/log")"

# A folder holding only the cache marker is still no model.
mkdir -p "$work/data/voxtype/models"
: >"$work/data/voxtype/models/CACHEDIR.TAG"
reset
subcult-dictation-toggle
grep -q '^notify-send .*voxtype setup model' "$work/log" || fail "cache marker counted as a model"
grep -q 'record' "$work/log" && fail "cache marker: toggled"

# A model, service stopped: start it, wait for idle, toggle once.
: >"$work/data/voxtype/models/ggml-base.en.bin"
reset
subcult-dictation-toggle
grep -qx 'systemctl --user start voxtype.service' "$work/log" || fail "service not started: $(cat "$work/log")"
[[ $(grep -c '^voxtype record toggle$' "$work/log") == 1 ]] || fail "not toggled once: $(cat "$work/log")"
grep -q '^notify-send .*did not start\|^notify-send .*needs a speech model' "$work/log" && fail "a failure notice although it worked"
# The toggle comes after the start.
[[ $(grep -n 'start voxtype' "$work/log" | cut -d: -f1) -lt $(grep -n 'record toggle' "$work/log" | cut -d: -f1) ]] || fail "toggled before start"

# A model, service running: only the toggle.
reset
touch "$work/active"
subcult-dictation-toggle
grep -q 'start voxtype' "$work/log" && fail "started a running service"
[[ $(grep -c '^voxtype record toggle$' "$work/log") == 1 ]] || fail "running: not toggled once"

# A running service needs no local model (its config may use a remote
# engine): toggle, no model notice.
rm "$work/data/voxtype/models/ggml-base.en.bin"
reset
touch "$work/active"
subcult-dictation-toggle
grep -q 'speech model' "$work/log" && fail "running service: asked for a model"
[[ $(grep -c '^voxtype record toggle$' "$work/log") == 1 ]] || fail "running service without a model: not toggled"

# No model, but the config selects remote transcription: start and toggle.
mkdir -p "$work/home/.config/voxtype"
printf '[whisper]\nmode = "remote"\n' >"$work/home/.config/voxtype/config.toml"
reset
subcult-dictation-toggle
grep -qx 'systemctl --user start voxtype.service' "$work/log" || fail "remote mode: service not started: $(cat "$work/log")"
[[ $(grep -c '^voxtype record toggle$' "$work/log") == 1 ]] || fail "remote mode: not toggled"
rm "$work/home/.config/voxtype/config.toml"
: >"$work/data/voxtype/models/ggml-base.en.bin"

# The daemon never reports idle: a notice, a failure, no toggle.
reset
touch "$work/never-idle"
if subcult-dictation-toggle; then fail "a daemon that never came up succeeded"; fi
grep -q '^notify-send .*did not start' "$work/log" || fail "no start-failure notice: $(cat "$work/log")"
grep -q 'record toggle' "$work/log" && fail "toggled a daemon that never came up"

echo "dictation-test: ok"
