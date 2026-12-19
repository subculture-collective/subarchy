#!/usr/bin/env bash
# Run the real camera panel with a stub `subcult camera watch`: no camera
# opens before one is chosen, its controls show and change, a refused change
# snaps back, denial and unplugging are explained, a second camera can be
# chosen, reset works, and the helper ends with the panel. Real cameras are
# the owner's check.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
for tool in quickshell python3; do
  if ! command -v "$tool" >/dev/null; then
    [[ -z ${CI:-} ]] || { echo "camera-panel-test: $tool missing" >&2; exit 1; }
    echo "camera-panel-test: $tool missing, skipped"
    exit 0
  fi
done
artifacts=""
if [[ -n ${1:-} ]]; then mkdir -p -- "$1"; artifacts=$(realpath "$1"); fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
shell="$work/shell"
mkdir -p "$shell/widgets/camera" "$shell/widgets/battery" "$shell/Commons" "$shell/Ui" "$work/run" "$work/bin"
chmod 700 "$work/run"
: >"$work/started"
: >"$work/requests"
cp "$root/shell/widgets/camera/"{Panel.qml,Model.js} "$shell/widgets/camera/"
cp "$root/shell/widgets/battery/Choice.qml" "$shell/widgets/battery/"
cp "$root/shell/Ui/PanelBase.qml" "$shell/Ui/"
printf 'module qs.Commons\nsingleton Theme 1.0 Theme.qml\nsingleton Style 1.0 Style.qml\n' >"$shell/Commons/qmldir"
printf 'module qs.Ui\nPanelBase 1.0 PanelBase.qml\n' >"$shell/Ui/qmldir"
cat >"$shell/Commons/Theme.qml" <<'QML'
pragma Singleton
import QtQuick
QtObject {
 property color base: "#100b19"; property color surface: "#1f1830"
 property color text: "#a78bfa"; property color subtext: "#9a92a8"
 property color accent: "#8b5cf6"; property color selection: "#3b2470"
 property color warning: "#ffb000"
}
QML
cat >"$shell/Commons/Style.qml" <<'QML'
pragma Singleton
import QtQuick
QtObject { property string uiFontFamily: "DejaVu Sans"; property int fontSize: 14 }
QML
cat >"$work/bin/subcult" <<'PY'
#!/usr/bin/python3
import json
import os
from pathlib import Path
import sys

work = Path(os.environ["CAMERA_PANEL_TEST"])
with (work / "started").open("a") as stream:
    stream.write(str(os.getpid()) + "\n")

cameras = [{"path": f"/dev/video{n}", "name": name} for n, name in ((0, "Integrated Camera"), (2, "Desk Webcam"), (4, "Desk Webcam"))]

def emit(event, **doc):
    print(json.dumps({"event": event, **doc}), flush=True)

def control(id, name, type, value, default, min=0, max=1, inactive=False, **more):
    return {"id": id, "name": name, "type": type, "min": min, "max": max, "step": 1,
            "default": default, "value": value, "inactive": inactive, **more}

controls = [
    control(1, "Brightness", "integer", 12, 0, -64, 64),
    control(2, "White Balance, Automatic", "boolean", 1, 1),
    control(3, "White Balance Temperature", "integer", 4600, 4600, 2800, 6500, True),
    control(4, "Power Line Frequency", "menu", 2, 1, 0, 2,
            menu=[{"value": 0, "name": "Disabled"}, {"value": 1, "name": "50 Hz"}, {"value": 2, "name": "60 Hz"}]),
]
path = ""

def show():
    controls[2]["inactive"] = controls[1]["value"] == 1
    emit("controls", path=path, controls=controls)

if sys.argv[1:] != ["camera", "watch"]:
    raise SystemExit(2)
emit("cameras", cameras=cameras)
for request in sys.stdin:
    with (work / "requests").open("a") as stream:
        stream.write(request)
    words = request.split()
    if words == ["open", "/dev/video0"]:
        path = words[1]
        show()
    elif words == ["open", "/dev/video2"]:
        emit("closed", path=words[1], message="Access to the camera was denied.")
    elif words == ["open", "/dev/video4"]:
        # Opens, then is unplugged.
        emit("controls", path=words[1], controls=controls[:1])
        emit("closed", path=words[1], message="The camera was disconnected.")
        emit("cameras", cameras=cameras[:2])
    elif words == ["set", "1", "64"]:
        emit("error", path=path, message="The camera refused the change.")
    elif words[0] == "set":
        next(c for c in controls if c["id"] == int(words[1]))["value"] = int(words[2])
        show()
    elif words == ["reset"]:
        for c in controls:
            c["value"] = c["default"]
        show()
PY
chmod +x "$work/bin/subcult"
cp "$root/tools/test/camera-panel.qml" "$shell/shell.qml"
export CAMERA_PANEL_TEST="$work" PATH="$work/bin:$PATH"
export QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software XDG_RUNTIME_DIR="$work/run"
status=0
quickshell --no-duplicate -p "$shell" >"$work/log" 2>&1 || status=$?
if [[ -n $artifacts ]]; then
  cp "$work/log" "$artifacts/panel-test.log"
  for png in "$work"/*.png; do [[ ! -f $png ]] || cp "$png" "$artifacts/"; done
fi
if ((status)) || ! grep -q 'PASS: camera panel' "$work/log"; then cat "$work/log"; exit 1; fi
if grep -Eq 'ReferenceError|TypeError|Unable to assign|Cannot assign|Failed to load configuration' "$work/log"; then cat "$work/log"; exit 1; fi
[[ $(head -1 "$work/requests") == "open /dev/video0" ]] || { echo "camera-panel-test: something was asked before a camera was chosen" >&2; exit 1; }
[[ $(wc -l <"$work/started") -eq 1 ]] || { echo "camera-panel-test: the helper did not run once" >&2; exit 1; }
echo 'camera-panel-test: PASS (explicit choice, controls, refused change, denial, unplugging, two cameras, reset, helper ends with the panel)'
