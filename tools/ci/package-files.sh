#!/usr/bin/env bash
# Print the package files the main build of COMMIT published to edge, one
# file name per line: what every PKGBUILD at that commit makes, with the core
# at that commit's main version (release = its commit count, not a tag's
# `.1`). Read from the commit's own tree with its own set-core-version.sh,
# the way its build job made them. promote.yml runs it, without any token,
# before promote-stable.py copies those files to stable (#350).
#
# Run as root in the disposable Arch CI container; makepkg runs as builder.
# Usage: package-files.sh COMMIT
set -euo pipefail

commit=${1:?usage: package-files.sh COMMIT}
root=$(git rev-parse --show-toplevel)
src=$root/build/package-files
rm -rf -- "$src"
git -C "$root" worktree prune
git -C "$root" worktree add -q --detach "$src" "$commit" >&2
git config --global --add safe.directory "$src"
# A main build, whatever ref this job runs on.
(cd "$src" && env -u GITHUB_REF tools/ci/set-core-version.sh >&2)

# makepkg refuses root and needs to write in each recipe's directory.
id builder >/dev/null 2>&1 || useradd -m builder
chown -R builder: "$src"
count=0
for dir in "$src"/packaging/*/ "$src"/packaging/aur/*/; do
  [[ -f $dir/PKGBUILD ]] || continue
  list=$(cd "$dir" && runuser -u builder -- makepkg --packagelist)
  [[ -n $list ]] || { echo "package-files: empty package list for $dir" >&2; exit 1; }
  while IFS= read -r path; do
    echo "${path##*/}"
    count=$((count + 1))
  done <<<"$list"
done
((count)) || { echo "package-files: no package files at $commit" >&2; exit 1; }
