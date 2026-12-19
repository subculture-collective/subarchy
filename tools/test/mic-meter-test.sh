#!/usr/bin/env bash
# The recording's microphone level, on a real PipeWire with a virtual
# microphone and the shell in a headless sway: the monitor stream exists
# only while a recording takes the microphone, follows the default source,
# reads its level and goes when the recording ends or the source goes. Needs
# sway, quickshell, pipewire with pipewire-audio, wireplumber and python3.
# Usage: tools/test/mic-meter-test.sh
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "mic-meter: $*" >&2; tail -n 20 "${work:-/nonexistent}/shell.log" 2>/dev/null | cut -c1-300 >&2; exit 1; }
for tool in sway quickshell pipewire wireplumber pw-cat pw-dump pw-loopback dbus-run-session python3; do
  if ! command -v "$tool" >/dev/null; then
    [[ -n ${CI:-} ]] && fail "$tool not installed"
    echo "mic-meter: $tool not installed, skipped"
    exit 0
  fi
done
# The session bus wireplumber wants.
[[ -n ${MIC_METER_BUS:-} ]] || MIC_METER_BUS=1 exec dbus-run-session -- "$0" "$@"

work=$(mktemp -d)
pids=()
cleanup() {
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
  wait 2>/dev/null || true
  rm -rf -- "$work"
}
trap cleanup EXIT
export XDG_RUNTIME_DIR=$work/run HOME=$work/home XDG_CONFIG_HOME=$work/home/.config XDG_STATE_HOME=$work/home/.local/state
mkdir -p "$HOME"
mkdir -m 700 "$XDG_RUNTIME_DIR"

pipewire >"$work/pipewire.log" 2>&1 &
pids+=($!)
sleep 1
wireplumber >"$work/wireplumber.log" 2>&1 &
pids+=($!)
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

# A microphone fed by whatever is played into "testmic-in".
pw-loopback --capture-props='media.class=Audio/Sink node.name=testmic-in' \
  --playback-props='media.class=Audio/Source node.name=testmic node.description="Test microphone"' >"$work/loopback.log" 2>&1 &
mic=$!
pids+=("$mic")

SUBCULT_PATH=$root quickshell -p "$root/shell" >"$work/shell.log" 2>&1 &
pids+=($!)
ipc() { quickshell ipc -p "$root/shell" call subcult.screencasts "$@" 2>/dev/null; }
get() { ipc state | python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
# Monitor streams PipeWire holds now.
streams() { pw-dump | grep -c '"application.name": "Quickshell Peak Detect"' || true; }
await() { # command expected what
  local got=
  for _ in $(seq 50); do
    got=$($1 2>/dev/null) || true
    [[ $got == "$2" ]] && return 0
    sleep 0.2
  done
  fail "$3 (got '$got', want '$2')"
}
source_name() { get source; }
heard() { python3 -c 'import sys; print("yes" if float(sys.argv[1]) > 0.3 else "no")' "$(get level)"; }

for _ in $(seq 50); do ipc state >/dev/null && break; sleep 0.2; done
await streams 0 "a monitor ran before any recording"

ipc setRecording true
sleep 1
[[ $(streams) == 0 ]] || fail "a silent recording metered the microphone"
ipc setMicrophone true
await source_name testmic "the meter is not on the default source"
await streams 1 "no monitor while recording with the microphone"

python3 - "$work/tone.wav" <<'PY'
import math, struct, sys, wave
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
    w.writeframes(b"".join(struct.pack("<h", int(20000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(48000 * 20)))
PY
pw-cat --playback --target testmic-in "$work/tone.wav" >"$work/play.log" 2>&1 &
play=$!
pids+=("$play")
await heard yes "a tone in the microphone did not move the level"
kill "$play"

ipc setRecording false
await streams 0 "the monitor outlived the recording"
[[ $(get microphone) == False ]] || fail "the microphone stayed set after the recording"

ipc setRecording true
ipc setMicrophone true
await streams 1 "no monitor on the next recording"
kill "$mic"
await streams 0 "the monitor outlived its source"
await source_name "" "the meter still names a source that is gone"

# The bar's indicators drew the meter without a QML error.
grep -E "widgets/indicators|Screencasts\.qml" "$work/shell.log" && fail "the meter logged a QML error"

# Nothing is kept: the only files are the ones this test made.
[[ -z $(find "$work/home" -type f \( -iname '*.wav' -o -iname '*.raw' -o -iname '*.ogg' \)) ]] || fail "audio was written"

echo "mic-meter: ok"
