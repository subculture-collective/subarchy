#!/usr/bin/env bash
# `subcult setup toolchain` in an isolated HOME with a pinned project,
# against stand-ins for mise, sudo and pacman: it previews before it
# installs, keeps the project's pins, changes nothing when cancelled or run
# again, writes no global config and installs mise only through pacman.
# PATH holds only the stand-ins and the few tools the script needs.
# shellcheck disable=SC2016 # the stand-ins' bodies expand when they run
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "toolchain-setup-test: $*" >&2; exit 1; }
[[ $EUID -ne 0 ]] || { echo "toolchain-setup-test: the command refuses root, skipped"; exit 0; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin" "$work/sys" "$work/mise" "$work/home/project"
for tool in bash awk cat grep readlink ln; do
  ln -s "$(command -v "$tool")" "$work/sys/$tool"
done
export TC="$work" HOME="$work/home"

stub() { # name, body, directory (bin by default): each call is logged
  printf '#!/usr/bin/env bash\necho "%s $*" >>"$TC/calls"\n%s\n' "$1" "$2" >"$work/${3:-bin}/$1"
  chmod +x "$work/${3:-bin}/$1"
}
stub sudo '"$@"'
stub pacman '[[ ! -e $TC/pacman-declined ]] || exit 1; ln -s "$TC/mise/mise" "$TC/bin/mise"'
# Pins come from .tool-versions. Like mise 2026.12, a command whose stdin is
# a terminal would trust the config; the previews must not be one of those,
# so any preview that inherits stdin is recorded.
stub mise 'preview() { [[ $(readlink /proc/$$/fd/0) == /dev/null ]] || echo "$*" >>"$TC/inherited-stdin"; }
have() { grep -qx "$1" "$TC/installed"; }
case "$1 ${2:-}" in
  "ls --no-global") preview "$@"
    [[ ! -e $TC/untrusted ]] || { echo "mise ERROR Config files are not trusted." >&2; exit 1; }
    [[ -f .tool-versions ]] || exit 0
    while read -r n v; do [[ $n == \#* || ( -n ${3:-} && $n != "$3" ) ]] || echo "$n  $v  .tool-versions"; done <.tool-versions ;;
  "install --dry-run-code") preview "$@"; shift 2; for n; do have "$n" || exit 1; done ;;
  "install --dry-run") preview "$@"; shift 2; for n; do have "$n" || echo "$n would install"; done ;;
  "use --dry-run") preview "$@"; shift 2; for s; do echo "$s would install"; done; echo "would update .tool-versions" ;;
  "install "*) shift; printf "%s\n" "$@" >>"$TC/installed" ;;
  "use "*) shift; for s; do echo "${s%@*} ${s##*@}" >>.tool-versions; echo "${s%@*}" >>"$TC/installed"; done ;;
  *) exit 2 ;;
esac' mise

project=$HOME/project
pins=$'# keep me\npython 3.12\njq 1.7.1'
fresh() {
  rm -rf "$work/calls" "$work/inherited-stdin" "$work/untrusted" "$project"
  mkdir -p "$project"
  : >"$work/calls"
  : >"$work/installed"
  ln -sfn "$work/mise/mise" "$work/bin/mise"
  printf '%s\n' "$pins" >"$project/.tool-versions"
}
# answers on stdin, then arguments
run() { local in=$1; shift; (cd "$project" && printf '%s' "$in" | PATH="$work/bin:$work/sys" "$root/bin/subcult-setup-toolchain" "$@") >"$work/out" 2>&1; }
called() { grep -q -- "$1" "$work/calls"; }
installed_something() { grep -E '^mise (install|use) ' "$work/calls" | grep -qv -- '--dry-run'; }
unchanged() { [[ $(<"$project/.tool-versions") == "$pins" ]] || fail "$1: the pins changed: $(<"$project/.tool-versions")"; }

# Cancelled, by answering no or by closing stdin: the preview, then nothing.
for answer in $'n\n' $'\n' ''; do
  fresh
  run "$answer" && fail "a cancelled setup reported success"
  grep -q 'python would install' "$work/out" || fail "no preview: $(<"$work/out")"
  grep -q 'jq would install' "$work/out" || fail "a pinned tool is missing from the preview: $(<"$work/out")"
  grep -q 'nothing changed' "$work/out" || fail "the cancellation is not reported: $(<"$work/out")"
  installed_something && fail "installed after '$answer': $(<"$work/calls")"
  unchanged cancel
done

# Confirmed: the pinned tools are installed by name (never everything, which
# would pull in the global tools) and the pins stay as they were.
fresh
run $'y\n' || fail "setup failed: $(<"$work/out")"
called '^mise install python jq$' || fail "the pinned tools were not installed by name: $(<"$work/calls")"
unchanged install
[[ ! -e $work/inherited-stdin ]] || fail "a preview could trust the config: $(<"$work/inherited-stdin")"

# Again: nothing to do, no question, nothing installed.
: >"$work/calls"
run '' || fail "a second setup failed: $(<"$work/out")"
grep -q 'Nothing to do' "$work/out" || fail "a second setup does not say so: $(<"$work/out")"
installed_something && fail "a second setup installed again: $(<"$work/calls")"

# A new tool is added; a request for a pinned one keeps the pin.
: >"$work/calls"
run $'y\n' node@24 python@3.13 || fail "adding a tool failed: $(<"$work/out")"
grep -q 'python is already pinned' "$work/out" || fail "the kept pin is not reported: $(<"$work/out")"
called '^mise use node@24$' || fail "only the new tool should be written: $(<"$work/calls")"
[[ $(<"$project/.tool-versions") == "$pins"$'\nnode 24' ]] || fail "pins after adding: $(<"$project/.tool-versions")"
: >"$work/calls"
run '' node@24 || fail "adding the same tool again failed: $(<"$work/out")"
installed_something && fail "the same tool was added twice: $(<"$work/calls")"

# A folder with no pins asks what it needs; an empty answer stops.
fresh
rm "$project/.tool-versions"
run $'\n' || fail "stopping at the question failed: $(<"$work/out")"
installed_something && fail "installed with nothing named"
[[ ! -e $project/.tool-versions ]] || fail "a config was written with nothing named"
run $'go@1.27\ny\n' || fail "naming a tool failed: $(<"$work/out")"
[[ $(<"$project/.tool-versions") == 'go 1.27' ]] || fail "the named tool was not pinned: $(<"$project/.tool-versions")"

# A config mise will not read: stop and say why.
fresh
: >"$work/untrusted"
run $'y\n' && fail "went on with an untrusted config"
grep -q 'mise trust' "$work/out" || fail "no way forward given: $(<"$work/out")"
installed_something && fail "installed from an untrusted config"

# Options are refused, so none reaches mise (--global would leave the project),
# and so is the home folder, where mise writes the global config.
fresh
run $'y\n' --global node && fail "an option was accepted"
called '^mise' && fail "mise ran for a refused option"
(cd "$HOME" && PATH="$work/bin:$work/sys" "$root/bin/subcult-setup-toolchain" node@24 </dev/null) >"$work/out" 2>&1 &&
  fail "ran in the home folder"
grep -q 'home folder' "$work/out" || fail "no reason given: $(<"$work/out")"
called '^mise' && fail "mise ran in the home folder"

# No mise: pacman asks; declining changes nothing, accepting carries on.
fresh
rm "$work/bin/mise"
: >"$work/pacman-declined"
run $'y\n' && fail "went on without mise"
called '^pacman -S --needed mise$' || fail "mise was not offered through pacman: $(<"$work/calls")"
grep -q 'nothing changed' "$work/out" || fail "the decline is not reported: $(<"$work/out")"
unchanged "without mise"
rm "$work/pacman-declined"
run $'y\n' || fail "setup after installing mise failed: $(<"$work/out")"
called '^mise install' || fail "did not carry on after installing mise: $(<"$work/calls")"

# Nothing outside the project was written.
[[ -z $(find "$HOME" -mindepth 1 -maxdepth 1 ! -name project) ]] || fail "wrote outside the project: $(ls -A "$HOME")"

echo "toolchain-setup-test: PASS"
