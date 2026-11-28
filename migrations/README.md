# migrations

Upgrade migrations, run once per user by `subcult update migrate` (and by `subcult update`), in timestamp order: name them `<unix-time>.sh`. Each runs with `bash -euo pipefail`; a failure leaves it pending. Omarchy names them by Unix timestamp and has 218 in 4.5.0. The series started on 2026-11-11 with the first installed user; a new install marks every migration shipped so far as done.

A migration that installs a package is for installs from before an install list named it. CI checks that the lists or the `subarchy` package's `depends=` name every package a shipped file calls; see [install lists](../install/README.md#install-lists).
