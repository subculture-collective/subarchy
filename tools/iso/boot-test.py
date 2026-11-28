#!/usr/bin/env python3
"""Boot a Subarchy ISO in QEMU (UEFI, headless) and check it from the serial console.

Passes when the live system boots to a root shell, /etc/os-release says
Subarchy, systemd reports a running system (degraded only by units on the
allowlist in vmlib.py), and the boot's messages go to the screen rather
than only the serial port.

Usage: tools/iso/boot-test.py path/to/subarchy.iso [--timeout 300] [--log FILE]

The serial log goes to build/iso-boot.log unless --log names another file.
On a timeout the screen is saved to build/vm/boot-test-timeout.png.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from vmlib import OVMF_CODE, kernel_release, OVMF_VARS, Serial, qemu_command, screendump, system_state_ok

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("iso", type=Path)
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--log", type=Path)
    ap.add_argument(
        "--kernel",
        help="the linux-zen package version the image must boot (default: read from "
        "subarchy-<image>.kernel beside the ISO, which tools/iso/build.sh writes)",
    )
    args = ap.parse_args()

    # The snapshot's linux-zen, which is also the install set's: a live
    # system built from another repository state boots another kernel.
    version = args.kernel
    if version is None:
        m = re.match(r"(subarchy-[a-z]+)-", args.iso.name)
        kernel_file = args.iso.with_name(f"{m[1]}.kernel") if m else None
        if not kernel_file or not kernel_file.exists():
            print(
                f"boot-test: no expected kernel: pass --kernel or put {kernel_file or 'subarchy-<image>.kernel'} beside the ISO",
                file=sys.stderr,
            )
            return 2
        version = kernel_file.read_text()
    try:
        expected_kernel = kernel_release(version)
    except ValueError as e:
        print(f"boot-test: {e}", file=sys.stderr)
        return 2

    for f in (args.iso, OVMF_CODE, OVMF_VARS):
        if not f.exists():
            print(f"boot-test: missing {f}", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory() as tmp:
        vars_copy = Path(tmp) / "OVMF_VARS.fd"
        shutil.copy(OVMF_VARS, vars_copy)
        # Outside the temporary directory, so the log the failure message
        # names is still there afterwards.
        log_path = args.log or ROOT / "build" / "iso-boot.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        qmp = Path(tmp) / "qmp.sock"
        cmd = qemu_command(vars_copy, "-qmp", f"unix:{qmp},server=on,wait=off", "-cdrom", str(args.iso), "-boot", "d")
        started = time.monotonic()
        with open(log_path, "wb") as log, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        ) as proc:
            serial = Serial(proc, log)
            try:
                # The screen is the boot's /dev/console, so systemd's
                # greeting and status lines go there, not to the serial
                # port. The serial console has the kernel's errors and its
                # own root login.
                serial.expect(re.compile(rb"automatic login"), args.timeout)
                serial.claim_prompt(60)
                print(f"boot-test: root shell after {time.monotonic() - started:.0f}s")
                osr = serial.run("cat /etc/os-release")
                state = (serial.run("systemctl is-system-running --wait", timeout=120).strip().splitlines() or [""])[-1]
                kernel = serial.run("uname -r")
                failed = serial.run("systemctl --failed --no-legend --plain | awk '{print $1}'")
                installer = serial.run("subarchy-install --help | head -1")
                # The last console listed is /dev/console.
                consoles = serial.run("cat /sys/class/tty/console/active")
                serial.send("poweroff\n")
            except TimeoutError as e:
                # The screen is /dev/console: a boot stuck before the serial
                # login (an initramfs error or rescue shell) shows only there.
                shot = ROOT / "build" / "vm" / "boot-test-timeout.png"
                try:
                    shot.parent.mkdir(parents=True, exist_ok=True)
                    screendump(qmp, shot)
                    print(f"boot-test: screen at the timeout saved to {shot}", file=sys.stderr)
                except Exception as err:  # noqa: BLE001 - a best-effort capture must not hide the timeout
                    print(f"boot-test: no screenshot at the timeout: {err}", file=sys.stderr)
                proc.kill()
                print(f"boot-test: FAIL, timed out {e}; serial log: {log_path}", file=sys.stderr)
                print(serial.tail(), file=sys.stderr)
                return 1
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()

    checks = {
        "os-release ID=subarchy": "ID=subarchy" in osr,
        "os-release NAME=Subarchy": 'NAME="Subarchy"' in osr,
        f"kernel is the snapshot's linux-zen ({expected_kernel})": kernel.strip() == expected_kernel,
        "system running, or degraded only by allowlisted units": system_state_ok(state, failed),
        "installer on the image": "Subarchy installer" in installer,
        # Boot progress shows on the screen, and the serial console is
        # still a console (its getty is what this test logs in on).
        "boot messages go to the screen (tty0 is /dev/console)": consoles.split()[-1:] == ["tty0"]
        and "ttyS0" in consoles.split(),
    }
    for name, ok in checks.items():
        print(f"boot-test: {'ok  ' if ok else 'FAIL'} {name}")
    if failed.strip():
        print("boot-test: failed units: " + ", ".join(failed.split()))
    print(f"boot-test: kernel {kernel.strip()}, state {state}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
