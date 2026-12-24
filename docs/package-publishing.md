---
title: "Package publishing"
type: guide
status: active
created: 2026-11-08
updated: 2026-12-24
tags: [guide, ci, packages]
---

# Package publishing

`.gitea/workflows/packages.yml` builds the core, keyring and pinned packages
under `packaging/` in a disposable Arch container on `subarchy-kvm`. Builds
run as an unprivileged user. The build container and each PKGBUILD's build
dependencies follow the staged Arch snapshot in `default/pacman/snapshot`;
source checksums remain enforced. The build has no publishing
credential. Artifacts expire after three days.

Pull requests are on GitHub, where `.github/workflows/mirror-ci.yml`
builds and checks only the core package. The keyring, pinned and AUR
rebuilds run here on Gitea `main` ([[0051-hosting-ci|ADR 0051]]). Only a
push to `main` enables the separate publishing job, which uploads artifacts
from that same run to `edge`. Stable receives a build only later, by
promotion, once that build has passed its ISO build and install test
([[#Promotion to stable]]). Until 2026-11-28 (#350) every main run published
to both channels. The registry serves each channel at:

```text
https://git.subcult.tv/api/packages/subculture-collective/arch/{channel}
```

The uploader also refuses any event/ref other than a push to
`refs/heads/main`. It sends credentials in an HTTP header. Availability
checks use a unique query string so a cached pre-upload 404 cannot hide the
new file from pacman.

## Versions and retries

The core keeps its semantic `pkgver` (starting at `0.0.0`, ADR 0066). CI
sets its `pkgrel` to the full checkout's Git commit count, so each main
commit has an ordered package version. Local builds keep the checked-in
release number. The build uses a full history checkout.

`tools/ci/set-core-version.sh` sets the release number and the build
identity before `makepkg`, in both the packages and the ISO workflow:

| Build | `pkgrel` | `subcult --version` | `/etc/os-release` |
|---|---|---|---|
| Release, from tag `v0.0.0` | commits`.1`, e.g. `640.1` | `subcult 0.0.0` | `VERSION="0.0.0"`, `BUILD_ID=v0.0.0` |
| Main | commits, e.g. `641` | `subcult 0.0.0+dev.641.g<commit>` | `VERSION="0.0.0+dev.641.g<commit>"`, `BUILD_ID=dev.641.g<commit>` |
| Local `makepkg` | `1` | `subcult 0.0.0+dev` | `VERSION="0.0.0+dev"`, `BUILD_ID=dev` |

`VERSION_ID` is `0.0.0` in all three. A run started by a push of tag
`v<pkgver>` is a release build. The script refuses it when the tag names
another version, names another commit than the checkout, or the tracked
files differ from the tag. The `.1` makes the release a different package
version from the main build of the same commit, which is already published
and immutable, and sorts it between that build and the next main commit.
The build job then reads the version back from the built package
(`tools/ci/check-core-version.sh`).

A tag push runs only the build job. It publishes nothing: the publish job
and `publish-packages.py` accept only a push to `main`, so the tag does not
change what either channel receives. The release package itself is never
published; stable gets main's build of the tagged commit by promotion
([[#Promotion to stable]], #260). The iso workflow's `build-iso.sh` builds the
release core when it runs on the tag, so a release ISO needs the iso workflow
started on the tag.

Not yet tried (2026-11-20, #278): no tag has been pushed. Whether the
GitHub-to-Gitea mirror copies tags, and whether Gitea can start the iso
workflow on a tag ref, are unverified.

Other PKGBUILDs retain their reviewed versions. Bump `pkgver` or `pkgrel`
when changing their content. Published versions are immutable: the uploader
leaves an existing version alone, and the builder can reuse a pinned version
already present on edge. It always rebuilds the core and keyring.
Both read "present" from the channel's signed database, the list pacman
resolves against. A request for a package file by name does not prove it:
the registry answered one for `nvidia-580xx-utils-…` with
`lib32-nvidia-580xx-utils-…`, so the 64-bit package and
`opencl-nvidia-580xx` were skipped as published and never uploaded, and
every publication on `main` failed its verification (found 2026-11-09).
A database lists only one version of each package, the newest, while older
versions stay in the registry. So when the database does not list a version,
both ask the channel for the exact file and count it as present only if the
answer names that file. The request carries a fresh query string because the
CDN keeps a 404 for a file path for four hours (seen 2026-11-20). Without this check, a version uploaded ahead of its
merge hid the previous one from runs for older commits: on 2026-11-16 the
databases listed yay `13.1.0-3` (uploaded 15:34 UTC) and not `13.1.0-2`, so
the run for the commit before rebuilt `13.1.0-2` and its upload failed with
HTTP 409 (job 44220); cliamp `2.4.1-1` failed the same way behind `2.4.1-2`
(job 44184). A 409 still fails the job: the registry refused a file it did
not serve under that name.
Transient DNS, connection, timeout and HTTP 408/429/500/502/503/504 failures
get up to three attempts, with one- and two-second delays. Each interrupted
upload first checks the channel again: a committed version is skipped;
an absent version is retried with a newly opened package stream. Permanent
HTTP failures, including authentication errors and the 100 MB limit below,
fail immediately. If recovery cannot establish the registry state or exhausts
the attempts, the job fails; rerunning it skips files that reached the
registry. No existing package is deleted or replaced.

**Connection resets (#287).** Until 2026-12-07 the runners reached
`git.subcult.tv` through Cloudflare's tunnel, so a drop of the main server's WAN or
its egress broke a running transfer; the main server's host note records such drops
on 2026-12-07 that failed running CI jobs. Since then the runners resolve
`git.subcult.tv` to `192.0.2.200` and reach Caddy over the LAN. From
2026-11-28 to 2026-12-21, none of the 59 publish, ISO and promotion job logs
Gitea still keeps shows a retry or a reset, and Caddy logged no failed
package request from a runner. On 2026-12-21, 20 downloads in a row of the
377 MB `nvidia-580xx-utils` archive from the development host (10 in a job container, 10 on
the host) all completed without a retry, at 140 to 290 MB/s. The three
failures in #287 (jobs 44000, 44035 and 44228, all on 2026-11-16) predate
the LAN path; their logs and both hosts' journals for that day have expired,
so their cause is inferred, not shown. The retries above stay.

## Two registry limits

**File names must not contain one another.** Gitea's Arch registry finds a
package file by substring. With only `lib32-nvidia-580xx-utils-580.196.07-1`
present it served that file for `nvidia-580xx-utils-580.196.07-1`; with both
present it answers 404 for the shorter name (observed 2026-11-09, after both
were uploaded). The builder refuses such a pair before it builds
(`publish-packages.py --check-names`). The fix is a different `pkgrel` on
one of them: `nvidia-580xx-utils` carries `-2` against the lib32 package's
`-3` (the independent licence-file correction first used `-2`, colliding
again; corrected 2026-11-16). The unreachable `nvidia-580xx-utils` and `opencl-nvidia-580xx`
`580.196.07-1` versions stay in the registry; the databases list `-2`.

`tools/ci/check-package-names.sh` reads every recipe's real output through
`makepkg --packagelist`, including split packages. Both GitHub pull-request
package checks and the Gitea main build run it before building, so a
collision cannot pass the PR gate and fail only during publication.

**The public route refuses uploads over 100 MB.** Cloudflare in front of
`git.subcult.tv` answers HTTP 413, and `nvidia-580xx-utils` is about
360 MB, `proton-pass-bin` (145 MB) and `claude-code` (154 MB); each new
version of them needs the upload below before its PKGBUILD changes. The uploader stops with a message naming the file, and it
uploads in name order, so until such a file is in the registry the files
after it, the core included, are not published either. Until CI has a
route for such files, build that PKGBUILD in a clean Arch container
(`packaging/aur/build.sh` does) and upload the file to `edge` through an SSH
forward to Gitea's origin on the main server, so the token does not cross the network
in clear text. Do not upload it to `stable` ahead of time: stable would list
it at once, before any build with it passed the install test. When a
promotion reaches a commit with that version, it stops before uploading
anything and names the file; then download edge's copy (and check it against
its `.sig`) and upload that same file to `stable` the same way, and start
the promotion again:

```bash
ip=$(ssh main-server "docker inspect gitea --format '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}'" | awk '{print $1}')
ssh -f -N -L 127.0.0.1:43833:"$ip":3000 main-server
# PUT the file to http://127.0.0.1:43833/api/packages/subculture-collective/arch/edge
# (or /stable, at promotion) with "Authorization: token …" and "Host: git.subcult.tv".
ssh -O cancel -L 127.0.0.1:43833:"$ip":3000 main-server
```

The next run on `main` then finds the version in the registry, skips it and
uploads the rest. Downloads are not limited.

Between the upload and the merge of the PKGBUILD change, main cannot build
its image. The older file is still served, but the database lists only the
new version, and the ISO build asks for each pin's exact version, so it
stops with `target not found` (seen 2026-12-24, after claude-code 2.1.357
and proton-pass-bin 1.46.0 went up ahead of their pull requests). Open the
pull request as soon as the file is up, and do not rerun an earlier
commit's image job meanwhile: it fails the same way.

## Signing and client verification

The registry signs each uploaded package and its database using the
registry key from [[0025-package-repository|ADR 0025]]:

```text
CCE8B0F3BCDD601D909773E4466AA6E8241453D2
```

The owner's release-image key is separate and never enters this workflow.
Replacing or revoking either key, and how installed systems get a new
keyring, is in [[key-rotation|Key rotation and revocation]] (a draft, not
yet tested).
See [Gitea's Arch registry documentation](https://docs.gitea.com/usage/packages/arch/)
for its upload and client interface.

After publishing, a fresh job container installs the built keyring,
populates pacman's trust store, and synchronizes the edge database
with `SigLevel = Required`. It downloads every declared package through
pacman, then installs `subarchy` with its dependencies. Database and package
signature failures fail this job. A promotion checks stable the same way
([[#Promotion to stable]]).

On installed systems, `subcult channel set stable` or `edge` registers
`[subarchy]` with `SigLevel = Required` if the section is missing. Its server
comes from `/etc/pacman.d/subcult-repo`. Existing custom Subarchy sections
are left intact; those must include that file and require signatures.

The ISO's local unsigned bootstrap repository is separate. CI registry
verification does not qualify a physical installation or an offline ISO.

## Promotion to stable

Decided on #260 (2026-11-28: a3 and b1), built in #350. Stable receives an
edge build only through `.gitea/workflows/promote.yml`, which runs
`tools/ci/promote-stable.py`. It promotes the newest main commit that meets
all three conditions:

1. The `iso-net` job of that commit's main push run of `packages.yml`
   passed. That job builds the network-install ISO from the commit and
   installs it in a VM with the commit's own packages.
2. The same run's `publish` job finished at least six days ago, so the
   build has been on edge that long.
3. Its core is newer than the core stable lists. The core's `pkgrel` is the
   commit count, so this compares commits.

The first two come from Gitea's Actions run and job records, read through
the API with the job's own token (`permissions: actions: read`). A token
that can write to the repository can set a commit status, but not a job's
result, so these records are the evidence. A commit skipped in a merge
burst has no run (see [[ci-runner#One runner, one slot]]) and never
qualifies.

Six days rather than a week: the snapshot timer fires each Monday with up
to an hour of random delay, and the build that landed with last week's
advance was published some hours after last week's timer fired. With a
seven-day limit it would often fall short, and stable would get each new
snapshot date two weeks late instead of one. Every promoted build has been
on edge for at least six days.

**What it copies.** The commit's package set: every file its PKGBUILDs
make, with the core at that commit's main version.
`tools/ci/package-files.sh` lists them by running that commit's own
`set-core-version.sh` and `makepkg --packagelist`, in a step that has no
token. For each file the promotion downloads edge's copy and its detached
signature and checks the signature against the registry key in
`packaging/subarchy-keyring`. It then uploads to stable what stable does
not have, the core last. The registry signs stable's copy on upload; the
bytes are edge's. Afterwards stable's database must list every file at that
version with the SHA-256 of edge's copy, and a last step downloads each one
from stable through pacman with `SigLevel = Required`, as a stable system
would.

**When it refuses.** It stops before the first upload if a file is missing
on edge, a signature does not verify, edge's or stable's database gives
another SHA-256 for the same version, stable lists a newer version of a
package, or stable lacks a file over 100 MB ([[#Two registry limits]]).
Stable's files cannot be replaced or removed, so everything is checked
first: a stop halfway would leave stable with part of a set. One exception:
`makepkg --packagelist` names a debug package for every recipe that allows
one, but makepkg builds it only from debug symbols, so the keyring and the
script packages never had one. A debug package that edge does not have is
left out. If an upload fails, stable's core and snapshot date stay on the
previous build, because the core goes last. Running the promotion again is
safe: it skips files stable already has once their hash matches, and
uploads the rest. A run that finds nothing to promote changes nothing and
passes.

**When it runs.** The weekly snapshot run (below) starts it on Gitea first,
before it tries a new date, so it also runs in a week with no new date or a
failed test. The snapshot timer is paused until the first tag
([[ci-runner#Weekly snapshot timer]]), so until then nothing reaches stable
unless the owner starts a promotion.

**By hand.** To promote a given tag or commit now, for example the first
release, start `promote` from the repository's Actions page on Gitea with
the tag or commit in `commit`, or run:

```bash
tea api --login subcult-agent -i -d '{"ref":"main","inputs":{"commit":"v0.0.0"}}' \
  /repos/subculture-collective/subarchy/actions/workflows/promote.yml/dispatches
```

`-i` prints the status line, `HTTP/2.0 204 No Content` on success; without
it `tea api` prints nothing and exits 0 even on an error. The six days do
not apply to a named commit, but its `iso-net` job must have passed, it must
be on main, and stable must not have a newer build. Naming the build stable
already has checks it again and finishes a promotion that stopped. With an
empty `commit` the run picks a build as the weekly one does. Start it on
`main`; the job refuses any other ref.

A tag's own build (`pkgrel` ending in `.1`) is never published, so the
first release puts main's build of the tagged commit on stable: core
`0.0.0-<count>`, whose `subcult --version` reads
`0.0.0+dev.<count>.g<commit>`. The net image installs from stable, so
promote the tagged commit before the release images are published.

**What installed systems see.** Both channels held the same files when main
stopped publishing to stable, so nothing changes for installed systems until
the first promotion. Between promotions stable's database does not change:
a stable system keeps the last promoted set, `subcult update` and the daily
check find nothing new from Subarchy, and the Arch snapshot date stays the
one that set's core ships. Each promotion moves all of it together. Edge
systems get every main commit, as before. A system switched from edge to
stable keeps its newer packages until stable passes them, and pacman warns
that they are newer meanwhile.

**Not yet run** (2026-11-28): no promotion has run on Gitea, and no main run
has published to edge alone. Untested there: whether the job token with
`actions: read` may list Actions runs on this instance, and the start from
the snapshot timer. `package-files.sh` was run in a local `archlinux`
container against commit `1f59510`; that run found the debug package
behaviour above.

## Advancing the stable snapshot

The stable channel takes Arch packages from one day of the Arch Linux
Archive, the date in `default/pacman/snapshot` ([[0026-update-model|ADR 0026]]).
Every Monday around 06:00 UTC, the user timer `subarchy-snapshot.timer` on
the development host runs `tools/ci/advance-snapshot.sh`. The script first starts the
week's promotion on Gitea ([[#Promotion to stable]]) through a `tea` login
(`subcult-agent`) that may start workflows; if that fails it says so in the
log and goes on. Then it tries yesterday's
date: in a privileged Arch container with KVM, capped at four CPUs and 8 GB
inside `batch.slice`, it builds the ISO against that day and runs the
guided offline VM install test. This is the same pair of scripts the iso
workflow runs.

- If it passes, the script pushes `chore/snapshot-YYYY-MM-DD` to GitHub and
  opens a pull request. That pull request merges itself once the required
  checks pass. The next main build then publishes packages built against
  the new day to edge, and stable receives them with the next week's
  promotion. So stable's Arch packages are 8 days old just after a
  promotion and 15 days old just before the next.
- If it fails, the script opens an issue titled "Stable snapshot … failed
  the install test" with the end of the log, or comments on the open one,
  and the snapshot stays where it was. The full log is
  `~/.cache/subarchy-snapshot/last-run.log` on the development host.

The units live in `tools/ci/systemd/`. The service refreshes its own clone
of main before each run, so changes to the script take effect on the next
run. To install or remove them:

```bash
cp tools/ci/systemd/subarchy-snapshot.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now subarchy-snapshot.timer
# remove: systemctl --user disable --now subarchy-snapshot.timer, then delete both files
```

To try a given day without pushing or starting anything, run
`SUBARCHY_SNAPSHOT_DATE=2026/11/11 SUBARCHY_SNAPSHOT_DRY=1 tools/ci/advance-snapshot.sh`.
The edge channel needs none of this: it follows Arch's mirrors directly.

## Advancing early for a security fix

A fix that Arch ships today reaches stable only with the next snapshot
advance and the promotion after it, one to two weeks later. Every Tuesday
`.github/workflows/security-advisories.yml` runs
`tools/ci/security-advisories.py`: it reads the
[Arch security tracker](https://security.archlinux.org/) and the pinned
snapshot's core, extra and multilib databases, and lists each advisory
group whose fix is newer than the snapshot's version of a package a new
install has (the install lists and their dependencies). It keeps the list
in one issue, "Security fixes missing from the stable snapshot", and closes
it when nothing is missing (#291). `--dry-run --snapshot YYYY/MM/DD` checks
any archive date without writing the issue.

**When to advance early:** when that issue lists a High or Critical row.
Medium, Low and Unknown rows wait for the weekly advance. A version older
than the tracker's affected version is not listed, so a much older snapshot
may lack fixes this check cannot see.

**How:** through the same tested path as the weekly run, on the development host. Starting
the service runs `tools/ci/advance-snapshot.sh` for yesterday's date (the
weekly timer may stay off):

```bash
systemctl --user start subarchy-snapshot.service
journalctl --user -fu subarchy-snapshot.service   # ends with the pull request or an issue
```

Its pull request merges itself. When the main run of that merge has passed
its `iso-net` job, promote that commit at once instead of waiting six days.
The workflow wants the full commit hash; a short one fails before it copies
anything:

```bash
tea api --login subcult-agent -X POST \
  /repos/subculture-collective/subarchy/actions/workflows/promote.yml/dispatches \
  -d '{"ref":"main","inputs":{"commit":"<full commit hash>"}}'
```

Then check that stable lists the new core, and that the next run of the
check closes the issue. This is how the snapshot moved to 2026/12/20 on
2026-12-21.

## Credential custody and rotation

Gitea 28.3.0's package access check does not grant writes to Actions job
identities. The native repository secret `SUBARCHY_PACKAGE_TOKEN` therefore
holds a dedicated token for `subcult-agent`, named
`subarchy-packages-20261108`, scoped only to `write:package`. This Gitea
scope covers package registries accessible to that identity; it cannot be
restricted to one package name. It grants no repository or admin API scope.
Only the main publishing step and the promotion's copy step receive it. The
promotion reads Actions runs with the job's own token instead
(`GITEA_TOKEN`, `actions: read`), in a step without the package token.

Created 2026-11-08; rotate by 2027-02-06. Create a new package-only token,
feed it to `tea actions secrets create --login subcult-agent --stdin
SUBARCHY_PACKAGE_TOKEN` through private standard input, and run a main
publication. Check its signed client verification before revoking the old
token by name in the agent account's application settings. Preserve other
device/service credentials. If the replacement fails, correct it or issue
another package-only replacement and verify publication before cleanup.
Never put either token in a URL, command argument, issue or Git file.

The date does not depend on memory: `.github/workflows/rotation-reminder.yml`
opens an issue from 2027-01-06 (added 2026-11-20; its scheduled run is
untested until it is on `main`). After a rotation, change the dates in this
section and `DUE` and `REMIND_FROM` in that workflow in one pull request.
See [[key-rotation#Package token reminder|the reminder's limits]].

Related: [[0025-package-repository|Package repository and signing]] · [[key-rotation|Key rotation and revocation]] · [[ci-runner|KVM CI runner]] · [[0066-versioning|Versioning]]
