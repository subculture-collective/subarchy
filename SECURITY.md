# Security policy

## Report a security problem privately

Do not open a public issue for a security problem. Use GitHub's private
vulnerability reporting instead:

1. Open the repository's
   [Security tab](https://github.com/subculture-collective/subarchy/security).
2. Choose **Report a vulnerability**
   ([direct link](https://github.com/subculture-collective/subarchy/security/advisories/new)).
3. Describe the problem: what is affected, how to reproduce it, and what
   an attacker gains. Say which build you saw it on (`subcult --version`,
   the channel from `subcult channel`, or the ISO file name).

Only you and the maintainers see the report. There is no security email
address.

## What is in scope

- Code and configuration in this repository: the installer, the
  `subcult` commands, the desktop shell, the lock screen, the live ISO
  profile, the shipped defaults and migrations, and the packaging.
- The signed package registry (stable and edge channels) and the release
  images built from this repository, including their signatures and
  checksums.
- The workflows that build and publish those packages and images.

Out of scope: problems in Arch Linux packages or third-party apps that
Subarchy installs unchanged. Report those to their upstream projects.
Behaviour that is documented and kept on purpose is not a vulnerability
on its own; for example, the live ISO logs root in without a password on
tty1 and on the serial console for 0.0.0
([ADR 0063](docs/decisions/0063-security-hardening.md)).

## What to expect

Subarchy is built for its owner first. The source is public and there is
no support promise: no guaranteed response time. The owner looks at this
again once the first release has run a month without a serious fault. While
the version is 0.x there is also no compatibility promise between versions
([ADR 0066](docs/decisions/0066-versioning.md)). When a fix is needed,
it ships as a patch release. Bugs that are not security problems
go to [GitHub issues](https://github.com/subculture-collective/subarchy/issues).
