#!/usr/bin/env bash
# The real display panel drawn by Quickshell; only `subcult` is a stand-in.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
for tool in quickshell python3; do
  if ! command -v "$tool" >/dev/null; then
    [[ -z ${CI:-} ]] || { echo "display-panel-test: $tool missing" >&2; exit 1; }
    echo "display-panel-test: $tool missing, skipped"
    exit 0
  fi
done
artifacts=""
if [[ -n ${1:-} ]]; then mkdir -p -- "$1"; artifacts=$(realpath "$1"); fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
shell="$work/shell"
mkdir -p "$shell/widgets/battery" "$shell/Commons" "$work/run" "$work/bin"
chmod 700 "$work/run"
cp -r "$root/shell/widgets/display" "$shell/widgets/"
cp "$root/shell/widgets/battery/Choice.qml" "$shell/widgets/battery/"
mkdir "$shell/Ui"
cp "$root/shell/Ui/PanelBase.qml" "$shell/Ui/"
printf 'module qs.Ui\nPanelBase 1.0 PanelBase.qml\n' >"$shell/Ui/qmldir"
printf 'module qs.Commons\nsingleton Theme 1.0 Theme.qml\nsingleton Style 1.0 Style.qml\n' >"$shell/Commons/qmldir"
cat >"$shell/Commons/Theme.qml" <<'QML'
pragma Singleton
import QtQuick
QtObject {
 property color base: "#100b19"; property color surface: "#1f1830"
 property color text: "#a78bfa"; property color subtext: "#9a92a8"
 property color muted: "#786c8b"; property color accent: "#8b5cf6"
 property color selection: "#3b2470"; property color error: "#d52032"
 property color warning: "#ffb000"; property color mantle: "#191226"
 property color border: "#8f4bc8"
}
QML
cat >"$shell/Commons/Style.qml" <<'QML'
pragma Singleton
import QtQuick
QtObject {
 property string uiFontFamily: "DejaVu Sans"; property string fontFamily: "IosevkaTerm Nerd Font Mono"
 property int fontSize: 11; property int iconSize: 14; property int padding: 6
 property int barHeight: 26; property int spacing: 8
}
QML
# Two identical panels, one rotated and left of the origin, and a laptop
# panel with a fractional scale. The preview notes what it was sent.
cat >"$work/bin/subcult" <<'STUB'
#!/usr/bin/env bash
case "$2" in
  layout)
    cat <<'JSON'
{"name":"","identity":["ONN 100002487","ONN 100002487","Samsung 0x414D"],"monitors":[{"description":"Samsung 0x414D","connector":"eDP-1","mode":"3456x2160@60.001","position":"0x0","scale":1.6,"transform":0,"disabled":false,"workspaces":null},{"description":"ONN 100002487","connector":"DP-3","mode":"1920x1080@60","position":"2160x0","scale":1,"transform":0,"disabled":false,"workspaces":null},{"description":"ONN 100002487","connector":"DP-4","mode":"1920x1080@60","position":"-1080x-200","scale":1,"transform":3,"disabled":false,"workspaces":null}]}
JSON
    ;;
  preview)
    IFS= read -r line; printf '%s\n' "$line" >>"$DISPLAY_PANEL_TEST/sent"
    echo "previewing 15"
    IFS= read -r line || line=gone
    printf '%s\n' "$line" >>"$DISPLAY_PANEL_TEST/answers"
    if [[ $line == keep ]]; then echo "kept arranged-1"; else echo "reverted cancelled"; fi
    ;;
esac
STUB
chmod +x "$work/bin/subcult"
cp "$root/tools/test/display-panel.qml" "$shell/shell.qml"
export DISPLAY_PANEL_TEST="$work" HOME="$work" PATH="$work/bin:$PATH"
export QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software XDG_RUNTIME_DIR="$work/run"
status=0
timeout 60 quickshell --no-duplicate -p "$shell" >"$work/log" 2>&1 || status=$?
if [[ -n $artifacts ]]; then
  cp "$work/log" "$artifacts/panel-test.log"
  for png in "$work"/*.png; do [[ ! -f $png ]] || cp "$png" "$artifacts/"; done
fi
if ((status)) || ! grep -q 'PASS: display panel' "$work/log"; then cat "$work/log"; exit 1; fi
if grep -Eq 'ReferenceError|TypeError|Unable to assign|Cannot assign|Failed to load configuration' "$work/log"; then cat "$work/log"; exit 1; fi
# The last preview was open when the panel went away: the detached command
# sees the end of its input.
for _ in $(seq 50); do [[ $(wc -l <"$work/answers") -lt 3 ]] || break; sleep 0.1; done
python3 - "$work" <<'CHECK'
import json, pathlib, sys
work = pathlib.Path(sys.argv[1])
sent = [json.loads(line) for line in (work / "sent").read_text().splitlines()]
where = [[m["position"] for m in p["monitors"]] for p in sent]
assert where[0] == ["0x0", "0x-1080", "-1080x-200"], where
assert all(p["monitors"][0]["scale"] == 1.6 and p["monitors"][2]["transform"] == 3 for p in sent), sent
assert where[1][1:] == ["2160x0", "4080x-200"], where
answers = (work / "answers").read_text().split()
assert answers == ["cancel", "keep", "gone"], answers
CHECK
echo 'display-panel-test: PASS (drag, arrow keys, preview, keep, revert, panel closed during a preview)'
