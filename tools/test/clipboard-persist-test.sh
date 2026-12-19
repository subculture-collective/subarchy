#!/usr/bin/env bash
# The history watcher and the selection keeper (subcult clipboard watch and
# persist) together in a headless sway: a copy outlives its source, a
# password manager's does not and never reaches the history, and clearing
# leaves nothing. Needs sway, wl-clipboard, wl-clip-persist and go.
# Usage: tools/test/clipboard-persist-test.sh
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "clipboard-persist: $*" >&2; exit 1; }
for tool in sway wl-copy wl-paste wl-clip-persist go; do
  if ! command -v "$tool" >/dev/null; then
    [[ -n ${CI:-} ]] && fail "$tool not installed"
    echo "clipboard-persist: $tool not installed, skipped"
    exit 0
  fi
done

work=$(mktemp -d)
pids=()
cleanup() {
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
  wait 2>/dev/null || true
  rm -rf -- "$work"
}
trap cleanup EXIT

CGO_ENABLED=0 go build -o "$work/subcult-clipboard" "$root/cmd/subcult-clipboard"
export XDG_RUNTIME_DIR=$work/run XDG_STATE_HOME=$work/state
mkdir -m 700 "$XDG_RUNTIME_DIR"
: >"$work/sway.conf"
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman sway -c "$work/sway.conf" >"$work/sway.log" 2>&1 &
pids+=($!)
socket=
for _ in $(seq 100); do
  socket=$(find "$XDG_RUNTIME_DIR" -name 'wayland-*' -type s | head -1)
  [[ -n $socket ]] && break
  sleep 0.1
done
[[ -n $socket ]] || fail "sway did not start"
export WAYLAND_DISPLAY=${socket##*/}

"$work/subcult-clipboard" watch >"$work/watch.log" 2>&1 &
pids+=($!)
"$work/subcult-clipboard" persist >"$work/persist.log" 2>&1 &
pids+=($!)
sleep 1

# A source that stays until closed, as an application's window does.
open_source() {
  wl-copy --foreground "$@" <&0 &
  source=$!
  pids+=("$source")
  sleep 0.7
}
close_source() {
  kill "$source" 2>/dev/null || true
  sleep 0.7
}
pasted() { timeout 2 wl-paste --no-newline "$@" 2>/dev/null || true; }
history_has() { grep -qF "$1" "$XDG_STATE_HOME/subcult/clipboard/history.json" 2>/dev/null; }

open_source "kept text"
close_source
[[ $(pasted) == "kept text" ]] || fail "text did not outlive its source"
history_has "kept text" || fail "the history missed the text"

printf '\x89PNG\r\n\x1a\nimage' >"$work/in.png"
open_source --type image/png <"$work/in.png"
close_source
pasted --type image/png >"$work/out.png"
# The CI shell image has no cmp.
[[ $(sha256sum <"$work/in.png") == "$(sha256sum <"$work/out.png")" ]] || fail "the image did not outlive its source"

# Retention is independent of the history: emptying the history's folder
# under it changes nothing.
open_source "no history needed"
rm -rf -- "${XDG_STATE_HOME:?}"
close_source
[[ $(pasted) == "no history needed" ]] || fail "retention needs the history"

open_source --sensitive "hunter2"
[[ $(pasted) == "hunter2" ]] || fail "the secret was not offered"
close_source
[[ -z $(pasted) ]] || fail "a secret outlived its source"
history_has "hunter2" && fail "a secret reached the history"

open_source "to be cleared"
close_source
"$work/subcult-clipboard" clear >/dev/null || fail "clear failed"
sleep 0.7
[[ -z $(pasted) ]] || fail "subcult clipboard clear left the selection"
history_has "to be cleared" && fail "clear left the history"

open_source "cleared by an application"
close_source
wl-copy --clear
sleep 0.7
[[ -z $(pasted) ]] || fail "another client's clear was undone"

# One re-offer per copy, then quiet: the watcher and the keeper do not loop.
wl-paste --watch sh -c "cat >/dev/null; echo event >>'$work/events'" &
pids+=($!)
sleep 0.7
: >"$work/events"
open_source "once"
close_source
sleep 1
events=$(wc -l <"$work/events")
((events <= 2)) || fail "$events selection events for one copy"

# The journal is on disk: neither service logs what was copied.
grep -qF -e "kept text" -e "hunter2" "$work/watch.log" "$work/persist.log" && fail "a copy was logged"

echo "clipboard-persist: ok"
