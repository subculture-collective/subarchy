---
title: "Release procedure"
type: guide
status: draft
created: 2026-11-28
updated: 2026-12-21
tags: [guide, release, security]
aliases: [Release files, Tag-time release steps]
---

# Release procedure

What the owner does at tag time to turn the retained, qualified ISO builds
into the release files, sign them and publish them. Written 2026-11-28 for
issue #351, from the owner's #259 decision of that day: a2 (object storage),
b1 (rename the retained bytes), c1 (sign `SHA256SUMS`), d1 (the owner signs
by hand on the Mac workstation, after #263).

**Nothing here has been run on a real release.** The script is tested on
fake images only (`tools/test/prepare-release-test.sh`). The release key's
public half is `packaging/release-key/subarchy-release.asc` (added
2026-12-01, #263), fingerprint `A5B3 6401 CB08 2011 5C02 DA44 CE72 0056 3E13 ADA0`.
Nothing has been signed with it yet.

The account, the bucket's credentials and the signing key's private half
are the owner's. They never go in the repository, an issue or a pull
request. This note names variables and placeholders only.

## What is published where

| File | Where | Why there |
|---|---|---|
| `subarchy-0.0.0-x86_64.iso` (full) | Object storage | About 6.4 GiB, over GitHub's 2 GiB per-file limit (#259 a2) |
| `subarchy-0.0.0-net-x86_64.iso` (net) | The GitHub release | About 1.55 GiB, under the limit; the main download ([[0025-package-repository\|ADR 0025]], 2026-11-20) |
| `SHA256SUMS` | Object storage and the GitHub release | The checksums a downloader compares |
| `SHA256SUMS.asc` | Object storage and the GitHub release | Detached, ASCII-armoured signature of `SHA256SUMS` |
| `subarchy-release.asc` | The GitHub release (and the repository and the site) | The public key that checks `SHA256SUMS.asc` (#259 d1) |

The GitHub release carries the net image, `SHA256SUMS`, `SHA256SUMS.asc`
and the public key; object storage carries the full image with
`SHA256SUMS` and its signature beside it.

## Steps

1. **Before the tag.** #263 is done: the owner has confirmed the second
   copy of the signing key and its revocation certificate
   ([[key-rotation#A0. Before the first signed release (all untested)|key rotation A0]]).
   The public key and its fingerprint went into the repository on
   2026-12-01 (`packaging/release-key/subarchy-release.asc`, [[key-rotation]]).
2. **Pick the images.** A tag run keeps no images: `iso.yml` uploads the
   ISOs only on a manual (`workflow_dispatch`) run, and keeps them for 2
   days. So start `iso.yml` by hand on the release commit, download both
   images and their `.sha256` files from that run within the 2 days, and
   record the run's number in the release notes. They are the bytes its
   install tests passed. If the full image's artifact upload fails (it hit
   Cloudflare's 524 before the runners moved to the LAN path on 2026-12-07,
   #287; not retried since), the full image can instead come from a
   `tools/ci/build-iso.sh full` run on the development host at the release commit, but
   only one whose `tools/ci/install-test.sh full` passed on those bytes.
3. **Prepare the files** on any machine that holds the images. This copies,
   checks and writes; it signs nothing and uses no network:

   ```sh
   tools/release/prepare-release.sh --out release-0.0.0 \
     --key packaging/release-key/subarchy-release.asc \
     0.0.0 FULL.iso NET.iso
   ```

   - The copies are named `subarchy-0.0.0-x86_64.iso` (full) and
     `subarchy-0.0.0-net-x86_64.iso` (net). The originals stay where they are.
   - Each copy's SHA-256 is compared with the first field of the build's
     `FULL.iso.sha256` or `NET.iso.sha256`. On a mismatch the copy is
     removed and the script stops.
   - It refuses to run if any of the four release names already exist in
     the output directory, and writes nothing in that case.
   - `SHA256SUMS` has two lines in `sha256sum` format
     (`<hash>␣␣<name>`) and is checked with `sha256sum --check --strict`
     before the script ends.
   - Without `--key` the printed command has `<RELEASE-KEY-FINGERPRINT>`
     in it; fill it from [[key-rotation]].
4. **Sign on the Mac workstation.** Copy `SHA256SUMS` (the ISOs need not travel) and run
   the command the script printed:

   ```sh
   gpg --armor --detach-sign --local-user A5B36401CB0820115C02DA44CE7200563E13ADA0 \
     --output SHA256SUMS.asc SHA256SUMS
   gpg --verify SHA256SUMS.asc SHA256SUMS
   ```

   Copy `SHA256SUMS.asc` back to the release directory.
5. **Promote the release commit to stable** before anything is published:
   the net image installs from stable, and the snapshot timer is paused
   until the tag, so nothing else moves it. Start `promote.yml` with
   `commit=v0.0.0` ([[package-publishing#Promotion to stable]]) and check
   that stable's database lists core `0.0.0-<count of the release commit>`.
   Stable then serves main's build of that commit; the tag's own build
   (`.1`) stays unpublished (#364).
6. **Upload the full image to object storage** (next section).
7. **Create the GitHub release** for tag `v0.0.0` and attach
   `subarchy-0.0.0-net-x86_64.iso`, `SHA256SUMS`, `SHA256SUMS.asc` and
   `subarchy-release.asc`. Put the key fingerprint, the ISO sizes and the
   download addresses in the release notes ([[release-notes-0.0.0]]).
8. **Check from outside.** On a machine that has only the public key, download
   the files by their public URLs and run:

   ```sh
   gpg --import subarchy-release.asc
   gpg --verify SHA256SUMS.asc SHA256SUMS
   sha256sum --check --strict SHA256SUMS
   ```

## Where the public key is published

All three carry the same file, and the fingerprint is in the release notes
so a downloader can compare them.

| Place | What goes there |
|---|---|
| The repository | `subarchy-release.asc` and the fingerprint in [[key-rotation]], through a pull request. This is the copy a changed site or bucket cannot silently alter. |
| The site | The same `.asc` file and the fingerprint on the download page. |
| The GitHub release | The `.asc` file beside `SHA256SUMS` and `SHA256SUMS.asc`, with the fingerprint in the notes. |

A revocation or rotation follows [[key-rotation#A1. Planned rotation (untested)|A1 and A2]] and is published in all three places.

## Object storage upload

The #259 decision is object storage (a2), or the homelab host (a1) only if
the download host stays outside Cloudflare's proxy. The owner holds the
account. The provider is not chosen here, so the commands use the S3 API and
any S3-compatible tool; adapt them to the provider's own client.

Fill these in; keep the values outside the repository (the shell, a password
manager or the provider's credential file):

| Placeholder | Meaning |
|---|---|
| `<BUCKET>` | Bucket name, for example one named for the project |
| `<ENDPOINT>` | The provider's S3 endpoint URL |
| `<PUBLIC-BASE>` | The public address that serves the bucket, for example `https://<download-host>` |
| `<PROFILE>` | The CLI profile that holds the owner's access key and secret |

Public URL form, one object per file, with no `latest` alias until one is
decided:

```text
<PUBLIC-BASE>/0.0.0/subarchy-0.0.0-x86_64.iso
<PUBLIC-BASE>/0.0.0/SHA256SUMS
<PUBLIC-BASE>/0.0.0/SHA256SUMS.asc
```

Upload, from the release directory after signing (AWS CLI shown; `rclone` or
`s3cmd` do the same):

```sh
cd release-0.0.0
aws --profile <PROFILE> --endpoint-url <ENDPOINT> s3 cp \
  subarchy-0.0.0-x86_64.iso s3://<BUCKET>/0.0.0/
aws --profile <PROFILE> --endpoint-url <ENDPOINT> s3 cp \
  SHA256SUMS s3://<BUCKET>/0.0.0/
aws --profile <PROFILE> --endpoint-url <ENDPOINT> s3 cp \
  SHA256SUMS.asc s3://<BUCKET>/0.0.0/
```

The bucket must serve these objects publicly for reading and for nothing
else: no public listing, no public write. Do not overwrite an object after
release; a corrected image is a new version directory.

Then run step 8 against the public URLs. If the host sits behind a proxy
that rewrites content, the hash check in step 8 catches it.

## What was checked

Only the script, on fake images in a temporary directory:
`tools/test/prepare-release-test.sh` (part of `make smoke`) covers the
rename, the hash check against the build's `.sha256`, a refused mismatch, a
refused existing target, refused swapped or repeated images, the `SHA256SUMS` format read by `sha256sum -c`, and
the fingerprint read from a throwaway public key. The upload commands, the
bucket and the signature were not run.

Related: [[key-rotation|Key rotation and revocation]] · [[0025-package-repository|Package repository and signing]] · [[release-notes-0.0.0|Release notes 0.0.0]] · [[package-publishing|Package publishing]] · [[pending-decisions|Pending decisions]]
