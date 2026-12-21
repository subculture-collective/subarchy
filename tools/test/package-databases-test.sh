#!/usr/bin/env bash
# The dispatcher that fetches missing package databases (#369), with
# stand-ins for pacman, pacman-conf and systemd-run: nothing happens while
# every database exists or on other events; a missing one starts the unit;
# the fetch adds the missing databases with their signatures and leaves the
# others alone; a failed fetch is retried, then fails and changes nothing.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "package-databases-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export T="$work" PATH="$work/bin:$PATH"
script=$root/default/system/package-databases-dispatcher.sh
sync=$work/db/sync
mkdir -p "$work/bin" "$sync"

cat >"$work/bin/pacman-conf" <<'STUB'
#!/bin/bash
case $1 in
--repo-list) printf 'core\nmultilib\nsubarchy\n' ;;
DBPath) echo "$T/db/" ;;
esac
STUB
cat >"$work/bin/pacman" <<'STUB'
#!/bin/bash
echo "$*" >>"$T/pacman-log"
[[ -e $T/offline ]] && exit 1
[[ $1 == -Sy && $2 == --dbpath && $3 != "$T/db"/ ]] || exit 1
mkdir -p "$3/sync"
for f in core.db multilib.db subarchy.db subarchy.db.sig; do echo new >"$3/sync/$f"; done
STUB
cat >"$work/bin/systemd-run" <<'STUB'
#!/bin/bash
echo "$*" >>"$T/started"
[[ ! -e $T/running ]]
STUB
printf '#!/bin/bash\n' >"$work/bin/sleep"
chmod +x "$work/bin/"*

echo old >"$sync/core.db"
"$script" eth0 down
[[ ! -e $work/started ]] || fail "a connection going down started a fetch"
"$script" eth0 up
grep -q -- "-- $script fetch\$" "$work/started" || fail "a missing database did not start the fetch"
touch "$work/running"
"$script" none connectivity-change || fail "a fetch that already runs is not an error"
[[ ! -e $work/pacman-log ]] || fail "the dispatcher itself ran pacman"

touch "$work/offline"
! "$script" fetch 2>/dev/null || fail "a failed fetch passed"
(($(wc -l <"$work/pacman-log") == 3)) || fail "a failed fetch was not tried three times"
[[ $(ls -A "$work/db") == sync && $(ls "$sync") == core.db ]] || fail "a failed fetch left files behind"

rm "$work/offline"
"$script" fetch >/dev/null
[[ $(<"$sync/core.db") == old ]] || fail "a database that exists was replaced"
[[ $(cd "$sync" && echo *) == "core.db multilib.db subarchy.db subarchy.db.sig" ]] || fail "after a fetch: $(ls "$sync")"
[[ $(ls -A "$work/db") == sync ]] || fail "the fetch left its folder behind"

rm "$work/started" "$work/pacman-log"
"$script" eth0 up
"$script" fetch
[[ ! -e $work/started && ! -e $work/pacman-log ]] || fail "something ran with every database in place"
echo "package-databases-test: ok"
