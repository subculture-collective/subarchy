#!/usr/bin/env python3
"""Install Subarchy into a QEMU disk from the live ISO, then boot it and check it.

1. Boots the ISO with an empty virtio disk, shares this checkout (read-only)
   and a persistent package cache over 9p, and runs install/subarchy-install
   from the checkout, so installer changes need no ISO rebuild.
2. Boots the disk alone, types three wrong LUKS passphrases and then the
   right one on the serial console, logs in as the new user and checks the
   result.

The disk, its OVMF variables and the test credentials stay in build/vm/.
They are throwaway test values for a VM, not secrets.

With --guided the image's own subarchy-setup answers instead. --offline
installs from the full image with the guest's network off; --net installs
from the network-install image (#329) online, with Arch packages from the
snapshot archive and Subarchy's own from this checkout's build/repo, so
the installed system is this commit's and not what the registry holds.
--guided alone, with neither flag, installs from the full image online
(#337): the installer must use the snapshot archive, not the image's
repository, and the installed system must report no "local is newer"
warnings for Arch's packages against the stable channel.

Usage: tools/iso/install-test.py ISO [--skip-install] [--timeout-install 2400]
       [--guided [--offline | --net]]
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from measure import quietest_minute, session_processes, thread_wakeups
from vmlib import ANSI, OVMF_CODE, OVMF_VARS, Serial, colours_in, distinct_colours, has_colour, install_list_packages, load_notice_matrix, notice_commands, notice_failures, notice_paths, qemu_command, screendump, send_keys, system_state_ok, type_text

ROOT = Path(__file__).resolve().parents[2]
VM = ROOT / "build" / "vm"
CACHE = ROOT / "build" / "pkgcache"
IDLE_BUDGET = ROOT / "tools" / "iso" / "idle-budget.json"
NOTICE_MATRIX = ROOT / "packaging" / "notice-matrix.tsv"
USER = "tester"
PASSWORD = "subarchy-test"
PASSPHRASE = "subarchy-disk-test"
WRONG_PASSPHRASE = "not-the-disk-passphrase"
_SOCKETS: Path | None = None
# The notice matrix rows, and the packages a new system installs (install/packages).
NOTICE_ROWS = load_notice_matrix(NOTICE_MATRIX.read_text())
NOTICE_EXPECTED = install_list_packages(ROOT) & {row["package"] for row in NOTICE_ROWS}


def socket_path(name: str) -> Path:
    """A Unix socket path under the 108-byte limit: build/vm can sit too deep
    for one, so sockets go to a short runtime directory, removed at exit."""
    global _SOCKETS
    if _SOCKETS is None:
        _SOCKETS = Path(tempfile.mkdtemp(prefix="subarchy-vm-", dir=os.environ.get("XDG_RUNTIME_DIR")))
        atexit.register(shutil.rmtree, _SOCKETS, True)
    return _SOCKETS / name


def budget_ok(key: str, value: int, slack: int = 0) -> bool:
    """A measurement against its budget in tools/iso/idle-budget.json (ADR 0054).

    A key that is null in the budget file passes (the first run; the value
    is in build/vm/budgets.json, see record_budgets); otherwise the check
    fails above the larger of budget × 1.2 and budget + slack.
    """
    if value < 0:
        return False
    budget = json.loads(IDLE_BUDGET.read_text()).get(key)
    if budget is None:
        print(f"install-test: no budget for {key} yet; measured {value}, record it in {IDLE_BUDGET}")
        return True
    return value <= max(budget * 1.2, budget + slack)


def record_budgets(measured: dict[str, int]) -> None:
    """Write this run's budgeted measurements to build/vm/budgets.json,
    budgeted or not, so a budget can be set or raised from the file.
    A failed measurement (negative) is left out."""
    kept = {key: value for key, value in measured.items() if value >= 0}
    (VM / "budgets.json").write_text(json.dumps(kept) + "\n")


def idle_ok(switches: int) -> bool:
    """The shell's idle wake-ups per minute (ADR 0054), with three of slack.

    Counted on the shell's main thread, where its timers and event sources
    run. Every frame also wakes the render thread and, in a VM, llvmpipe's
    worker threads, so the total over all threads is reported but not
    budgeted (a probe on 2026-11-07 saw 10 main-thread wake-ups and 48-58
    in all for a quiet minute).
    """
    return budget_ok("shell_main_thread_wakeups_per_minute", switches, 3)


def write_config() -> None:
    VM.mkdir(parents=True, exist_ok=True)
    # This run's measurements only (record_budgets).
    (VM / "budgets.json").unlink(missing_ok=True)
    (VM / "user-password").write_text(PASSWORD + "\n")
    (VM / "luks-passphrase").write_text(PASSPHRASE + "\n")
    (VM / "install.conf").write_text(
        "# Written by tools/iso/install-test.py\n"
        "DISK=/dev/vda\n"
        "HOSTNAME=subarchy-vm\n"
        f"USERNAME={USER}\n"
        "USER_PASSWORD_FILE=/run/src/build/vm/user-password\n"
        "LUKS_PASSPHRASE_FILE=/run/src/build/vm/luks-passphrase\n"
        "TIMEZONE=America/Chicago\n"
        "SUBARCHY_REPO=file:///run/src/build/repo\n"
        "PACKAGE_CACHE=/run/pkgcache\n"
        "KERNEL_CMDLINE_EXTRA=console=tty0 console=ttyS0,115200\n"
    )


def start(cmd: list[str], log_path: Path):
    log = open(log_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc, Serial(proc, log), log


def timeout_screen(qmp: Path, name: str) -> None:
    """Save the screen when a phase times out. Boot messages go to the
    screen, not the serial port (tty0 is /dev/console), so a VM stuck before
    its login prompt leaves the serial log empty; the screenshot shows where."""
    try:
        screendump(qmp, VM / name)
        print(f"install-test: screen at the timeout saved to build/vm/{name}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - a best-effort capture must not hide the timeout
        print(f"install-test: no screenshot at the timeout: {e}", file=sys.stderr)


def stop(proc: subprocess.Popen, log) -> None:
    try:
        proc.wait(timeout=90)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    log.close()


def console_text(serial: Serial, vt: int) -> str:
    """The text on a virtual console, with runs of spaces squeezed."""
    return serial.run(f"tr -s ' ' </dev/vcs{vt}; echo")


def console_rows(serial: Serial, vt: int) -> list[str]:
    """The virtual console's rows as they are, leading spaces kept.

    /dev/vcs holds one byte a cell, and the logo's glyph bytes can pair up
    as UTF-8, so fold has to count bytes.
    """
    return serial.run(f"LC_ALL=C fold -w \"$(stty -F /dev/tty{vt} size | cut -d' ' -f2)\" /dev/vcs{vt}; echo").splitlines()


def column_of(rows: list[str], text: str) -> int:
    """The column a row containing text starts its text at, or -1."""
    for row in rows:
        if text in row:
            return len(row) - len(row.lstrip(" "))
    return -1


def wait_console(serial: Serial, vt: int, text: str, timeout: float, unless: str | None = None) -> str:
    """Wait for text on the console; return early if unless shows instead."""
    deadline = time.monotonic() + timeout
    while True:
        shown = console_text(serial, vt)
        if text in shown or (unless and unless in shown):
            return shown
        if time.monotonic() > deadline:
            raise TimeoutError(f"waiting for {text!r} on tty{vt}; it shows: {shown[-600:]!r}")
        time.sleep(1)


# The installer's network page, shown only with no link up and a Wi-Fi
# device to offer (cmd/subarchy-setup/network.go).
NETWORK_PAGE = "Let's get you online."


def guided(serial: Serial, qmp: Path, timeout: float, net: bool = False) -> str:
    """Install through subarchy-setup's full screens, as a user would: keys
    go to the virtual console through QMP, and what it shows is read back
    from /dev/vcs over the serial shell."""
    # The image starts the installer by itself on the first console.
    autostart = "Press Return to start the install" in wait_console(serial, 1, "Press Return", 60)
    print(f"install-test: {'ok  ' if autostart else 'FAIL'} the installer starts by itself on the first console")
    # It sizes the console font from the screen: 1280 pixels wide gets the
    # 12-pixel Terminus, 106 columns, not the kernel's 8-pixel font (160).
    size = serial.run("stty -F /dev/tty1 size; cat /sys/class/graphics/fb0/virtual_size").split()
    font = len(size) == 3 and size[2].startswith("1280,") and size[1] == "106"
    print(f"install-test: {'ok  ' if font else 'FAIL'} installer font fits the screen ({' '.join(size)})")
    # The test's own run is on tty2, because it needs options the
    # autostarted one does not have (a serial console on the installed
    # system, the shared package cache).
    serial.run(
        "TERM=linux openvt -c 2 -s -f -- subarchy-setup"
        " --cmdline-extra 'console=tty0 console=ttyS0,115200' --package-cache /run/pkgcache"
        + (" --repo file:///run/src/build/repo" if net else "")
    )
    steps = [
        ("Press Return to start the install", ["ret"]),
        ("Language", ["ret"]),  # English (US) is first
        ("Keyboard layout", ["ret"]),  # English (US) is selected
        # Three letters put America/Chicago first: typed text matches
        # canonical zone names as a substring, not fuzzily.
        ("Time zone", "chi"),
        ("America/Chicago", ["ret"]),
        ("User name>", USER + "\n"),
        ("Password>", PASSWORD + "\n"),
        ("Confirm>", PASSWORD + "\n"),
        ("Computer name>", "-vm\n"),  # after the default, "subarchy"
        ("unlock the disk too", ["n"]),
        ("Disk passphrase>", PASSPHRASE + "\n"),
        ("Confirm>", PASSPHRASE + "\n"),
        ("Install disk", ["ret"]),
        ("Install here", ["ret"]),
        ("Does this look right", ["ret"]),
        ("Erase /dev/vda and install Subarchy?", ["y"]),
    ]
    headings, zone_note = True, False
    for shown, keys in steps:
        screen = wait_console(serial, 2, shown, 60, unless=NETWORK_PAGE if shown == "Time zone" else None)
        if shown == "Time zone":
            # The VM has a wired link (or, offline, no network device at
            # all), so the keyboard is followed by the time zone.
            skipped = NETWORK_PAGE not in screen
            print(f"install-test: {'ok  ' if skipped else 'FAIL'} the network page is skipped without Wi-Fi to offer")
            if not skipped:
                raise TimeoutError("the network page showed in a VM with no Wi-Fi")
            # English (US) has no zone of its own, so a guess can only come
            # from the network, and only when the VM is online and the
            # geo-IP services answer; which one appeared is logged.
            if "Guessed from where your network is." in screen:
                guess = "from the network"
            elif "Guessed from the language" in screen:
                guess = ""
            else:
                guess = "none (offline or no answer)"
            print(f"install-test: {'ok  ' if guess else 'FAIL'} time zone guess: {guess or 'from the language, which English (US) has none of'}")
            zone_note = bool(guess)
        time.sleep(0.5)
        # The time zone and the computer name are machine questions.
        if shown in ("Time zone", "Computer name>") and "Let's set up your machine." not in screen:
            headings = False
        if shown == "Does this look right":
            # The question starts in the summary's column, not one right of it.
            rows = console_rows(serial, 2)
            left, question = column_of(rows, "Here is what you chose."), column_of(rows, "Does this look right?")
            aligned = left >= 0 and left == question
            print(f"install-test: {'ok  ' if aligned else 'FAIL'} the summary's question lines up with its heading ({left}, {question})")
            headings = headings and aligned
        if shown in ("Press Return to start the install", "Install disk"):
            screendump(qmp, VM / f"installer-{'greeter' if shown.startswith('Press') else 'disk'}.png")
        if isinstance(keys, str):
            type_text(qmp, keys)
        else:
            send_keys(qmp, *keys)
    # The install view replaces the raw output: a bar, a percentage and
    # the package count.
    print(f"install-test: {'ok  ' if headings else 'FAIL'} time zone and computer name are under the machine heading")
    deadline = time.monotonic() + timeout
    screen, view, log_window, hooks, zero = "", False, False, False, False
    while time.monotonic() < deadline:
        screen = console_text(serial, 2)
        if "Installed Subarchy in" in screen or "installation stopped" in screen:
            break
        # After the last package, pacman's hooks are counted, not "N of N";
        # before the first, pacman's step is named, not "0 of N".
        hooks = hooks or bool(re.search(r"Setting up packages \(\d+ of \d+\)", screen))
        zero = zero or bool(re.search(r"Installing packages \(0 of \d+\)", screen))
        if not view and re.search(r"Installing packages \(\d+ of \d+\)", screen) and "%" in screen and "Tip: " in screen:
            view = True
            screendump(qmp, VM / "installer.png")
            # L switches the log window on.
            send_keys(qmp, "l")
            try:
                wait_console(serial, 2, "Press L to hide the log", 20)
                log_window = True
                screendump(qmp, VM / "installer-log.png")
            except TimeoutError:
                pass
        time.sleep(3)
    print(f"install-test: {'ok  ' if view else 'FAIL'} install view shows a percentage, the package count and a tip")
    print(f"install-test: {'ok  ' if log_window else 'FAIL'} L shows the log window in the install view")
    print(f"install-test: {'ok  ' if hooks and not zero else 'FAIL'} install view counts pacman's hooks and never shows 0 packages")
    screendump(qmp, VM / "installer-end.png")
    zone = "TIMEZONE=America/Chicago" in serial.run("cat /run/subarchy-setup/install.conf")
    print(f"install-test: {'ok  ' if zone else 'FAIL'} typing chi picked America/Chicago")
    done = "Installed Subarchy in" in screen and view and log_window and autostart and font and headings and hooks and not zero and zone and zone_note
    if "Installed Subarchy in" in screen:
        send_keys(qmp, "n")  # no reboot: the test powers the VM off
    log = serial.run("cat /var/log/subarchy-install.log", timeout=60)
    return log + "\n" + screen + ("\nEXIT=0" if done else "\nEXIT=1")


def archive_url(snapshot: str) -> str:
    """The Server line the installer writes for Arch's repositories at a snapshot date."""
    return f"https://archive.archlinux.org/repos/{snapshot}/$repo/os/$arch"


def online_full_ok(log: str, pacman_conf: str, snapshot: str) -> bool:
    """A guided online install from the full image (#337): the installer did not fall
    back to the image's repository, and pacman's [core] and [extra] both read the archive
    at the snapshot date, not the rolling mirrorlist."""
    if "no mirror reachable" in log or not re.fullmatch(r"\d{4}/\d{2}/\d{2}", snapshot):
        return False
    servers: dict[str, list[str]] = {}
    section = ""
    for line in pacman_conf.splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line.strip("[]")
        elif line.startswith("Server") and "=" in line:
            servers.setdefault(section, []).append(line.split("=", 1)[1].strip())
    return servers.get("core") == [archive_url(snapshot)] and servers.get("extra") == [archive_url(snapshot)]


def no_local_newer(out: str) -> bool:
    """`pacman -Sup` against a fresh sync of the stable channel on a new install:
    pacman did not warn that an installed Arch package is newer than the
    channel's database, and neither the sync nor the plan failed. Subarchy's
    own packages are this commit's, which stable receives only after this
    test passed on main and the build sat on edge (#350), so a warning
    against the subarchy repository is expected and does not count."""
    newer = [line for line in out.splitlines() if "is newer than" in line and " is newer than subarchy (" not in line]
    return not newer and not re.search(r"(?m)^error:", out)


def install(iso: Path, disk: Path, vars_file: Path, timeout: float, guided_setup: bool = False, offline: bool = False,
            net: bool = False) -> bool:
    disk.unlink(missing_ok=True)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(disk), "24G"], check=True)
    shutil.copy(OVMF_VARS, vars_file)
    CACHE.mkdir(parents=True, exist_ok=True)
    # pacman downloads as the guest's unprivileged alpm user; the 9p share
    # passes host modes through, so the cache must be writable to everyone.
    CACHE.chmod(0o777)
    # Local packages are rebuilt without a version bump; a cached copy with
    # the same name would fail pacman's checksum check.
    for pkg in (ROOT / "build" / "repo").glob("*.pkg.tar.zst"):
        (CACHE / pkg.name).unlink(missing_ok=True)
    qmp = socket_path("install-qmp.sock")
    cmd = qemu_command(
        vars_file,
        "-qmp", f"unix:{qmp},server=on,wait=off",
        "-cdrom", str(iso), "-boot", "d",
        "-drive", f"file={disk},if=virtio,format=qcow2,discard=unmap",
        "-virtfs", f"local,path={ROOT},mount_tag=src,security_model=none,readonly=on",
        "-virtfs", f"local,path={CACHE},mount_tag=pkgcache,security_model=none",
        network=not offline,
    )
    started = time.monotonic()
    proc, serial, log = start(cmd, VM / "install-serial.log")
    try:
        serial.expect(re.compile(rb"automatic login"), 300)
        serial.claim_prompt(60)
        print(f"install-test: live shell after {time.monotonic() - started:.0f}s")
        opts = "trans=virtio,version=9p2000.L,msize=262144"
        serial.run(
            f"mkdir -p /run/src /run/pkgcache && mount -t 9p -o {opts},ro src /run/src"
            f" && mount -t 9p -o {opts} pkgcache /run/pkgcache && echo MOUNTED"
        )
        # Bounded: with no network device the live medium's startup never
        # settles (its network-online units wait their full timeouts), and
        # the installer does not need it to.
        serial.run("timeout 90 systemctl is-system-running --wait >/dev/null; pacman-key --init >/dev/null 2>&1; true", timeout=180)
        # A boot entry as an earlier install would have left it: named Limine,
        # for a partition the installer is about to wipe. The installer must
        # remove it and keep its own.
        stale = serial.run(
            "sgdisk --zap-all /dev/vda >/dev/null 2>&1; sgdisk -n1:0:+64M -t1:ef00 /dev/vda >/dev/null && partprobe /dev/vda; sleep 1;"
            " efibootmgr --quiet -c -d /dev/vda -p 1 -L Limine -l '\\EFI\\limine\\limine_x64.efi' && echo STALE_MADE;"
            " efibootmgr -v | grep -ci '^Boot[0-9A-F]*\\*\\? *limine'", timeout=60)
        print(f"install-test: {'ok  ' if 'STALE_MADE' in stale else 'FAIL'} a leftover Limine boot entry was planted before the install")
        if net:
            # The network-install image carries no repository (#329).
            bare = "NO_IMAGE_REPO" in serial.run("test -e /opt/subarchy/repo || echo NO_IMAGE_REPO")
            print(f"install-test: {'ok  ' if bare else 'FAIL'} the network-install image carries no package repository")
            if not bare:
                return False
        if guided_setup:
            # The image's own subarchy-setup, installer and repository.
            out = guided(serial, qmp, timeout, net)
        else:
            out = serial.run(
                "/run/src/install/subarchy-install --config /run/src/build/vm/install.conf --yes; echo EXIT=$?",
                timeout=timeout,
            )
        ok = "subarchy-install: done" in out and "EXIT=0" in out
        if guided_setup:
            ok = ok and "Installed Subarchy in " in out
        if offline:
            # With no network the installer must say so and still finish from
            # the image's repository (ADR 0049).
            offline_ok = "no mirror reachable" in out
            print(f"install-test: {'ok  ' if offline_ok else 'FAIL'} installer ran from the image's repository with no network")
            ok = ok and offline_ok
        if net:
            # Online, from the snapshot archive, with no repository to fall back on.
            net_ok = "installing from the network" in out and "no mirror reachable" not in out
            print(f"install-test: {'ok  ' if net_ok else 'FAIL'} installer ran from the network on the network-install image")
            ok = ok and net_ok
        if guided_setup and not offline and not net:
            # The full image with a network: the archive at the snapshot date, which
            # the stable channel then follows, not the rolling mirrors (#337).
            snapshot = (serial.run("cat /usr/share/subcult/default/pacman/snapshot").strip().splitlines() or [""])[-1]
            conf = serial.run("cat /tmp/subarchy-pacman.conf")
            online_ok = online_full_ok(out, conf, snapshot)
            print(f"install-test: {'ok  ' if online_ok else 'FAIL'} installer used the archive at the snapshot {snapshot}, not the image's repository")
            ok = ok and online_ok
        print(f"install-test: installer {'finished' if ok else 'FAILED'} after {time.monotonic() - started:.0f}s")
        if not ok:
            print("\n".join(out.splitlines()[-40:]), file=sys.stderr)
        serial.send("poweroff\n")
        return ok
    except TimeoutError as e:
        timeout_screen(qmp, "install-timeout.png")
        proc.kill()
        print(f"install-test: FAIL during install, timed out {e}", file=sys.stderr)
        print(serial.tail(), file=sys.stderr)
        return False
    finally:
        stop(proc, log)


MARKER = "FF00FF"


def lock_crash(serial: Serial, qmp: Path, lock_status: str) -> dict:
    """Kill the lock program while locked and record what the session shows.

    `shown` maps each capture to whether the marker terminal is visible:
    before the lock (it must be), while locked, right after the kill, once
    the replacement runs, and after the unlock (visible again).
    """
    unit = "subcult-lock.service"
    main_pid = f"systemctl --user show -p MainPID --value {unit}"
    shown: dict[str, bool] = {}

    def capture(name: str) -> None:
        png = VM / f"lock-{name}.png"
        screendump(qmp, png)
        shown[name] = has_colour(png, MARKER)

    serial.run(
        f"hyprctl -i 0 dispatch 'hl.dsp.exec_cmd(\"kitty -o background=#{MARKER} -o background_opacity=1\")' >/dev/null;"
        " for i in $(seq 20); do [ $(hyprctl -i 0 clients | grep -c '^Window ') -ge 1 ] && break; sleep 1; done; sleep 2",
        timeout=60)
    capture("before")
    first = serial.run(f"systemctl --user start {unit}; sleep 4; {lock_status}; {main_pid}", timeout=60)
    capture("locked")
    serial.run(f"systemctl --user kill --signal=SIGKILL {unit}")
    capture("killed")
    second = serial.run(
        f"for i in $(seq 20); do p=$({main_pid}); [ \"$p\" != 0 ] && {lock_status} >/dev/null 2>&1 && break; sleep 1; done;"
        f" sleep 3; {lock_status}; {main_pid}; systemctl --user show -p NRestarts --value {unit}", timeout=90)
    capture("replaced")
    end = serial.run(
        f"W=$(ls /run/user/$(id -u) | grep -m1 '^wayland-[0-9]'); WAYLAND_DISPLAY=$W wtype -s 200 -k Return; sleep 2;"
        f" WAYLAND_DISPLAY=$W wtype -s 200 '{PASSWORD}' -k Return; sleep 5; systemctl --user is-active {unit}", timeout=60)
    capture("unlocked")
    serial.run("hyprctl -i 0 dispatch 'hl.dsp.window.close()' >/dev/null; sleep 1")
    return {"first": first, "second": second, "end": end, "shown": shown}


def lock_shutdown(serial: Serial, qmp: Path, proc: subprocess.Popen, lock_status: str, poweroff: str) -> dict:
    """Shut the machine down while the session is locked and watch the
    display until it is off: the desktop behind the lock must never show.

    A marker terminal is on screen behind the lock. Frames are captured as
    fast as QMP gives them from the poweroff until QEMU exits; any that
    shows the marker colour is kept as lock-shutdown-<n>.png.
    """
    serial.run(
        f"hyprctl -i 0 dispatch 'hl.dsp.exec_cmd(\"kitty -o background=#{MARKER} -o background_opacity=1\")' >/dev/null;"
        " for i in $(seq 20); do [ $(hyprctl -i 0 clients | grep -c '^Window ') -ge 1 ] && break; sleep 1; done; sleep 2",
        timeout=60)
    locked = serial.run(f"systemctl --user start subcult-lock.service; sleep 4; {lock_status}", timeout=60)
    png = VM / "lock-shutdown-locked.png"
    screendump(qmp, png)
    hidden_before = not has_colour(png, MARKER)
    serial.send(poweroff + "\n")
    frames, exposed = 0, []
    deadline = time.monotonic() + 120
    while proc.poll() is None and time.monotonic() < deadline:
        frame = VM / "lock-shutdown-frame.png"
        try:
            screendump(qmp, frame, timeout=5)
        except Exception:
            break  # QEMU is going away
        frames += 1
        if has_colour(frame, MARKER):
            keep = VM / f"lock-shutdown-{len(exposed)}.png"
            shutil.copy(frame, keep)
            exposed.append(frames)
    return {"locked": locked, "hidden_before": hidden_before, "frames": frames, "exposed": exposed}


MANTLE, BASE, DRACULA_MANTLE = "0B0812", "100B19", "20222D"
# Colours an app shows when it ignores Pult: Breeze Dark's view and
# window (Dolphin); adw-gtk3-dark's and Adwaita-dark's window, and light
# Adwaita's, which GTK 3 falls back to when the theme is missing (GTK 3).
UNTHEMED = {"dolphin": ("141618", "202326"), "gtk": ("222226", "353535", "F6F5F4")}
PROFILE_APPLY = "pult apply -yes -profile /usr/share/subcult/default/theme/subarchy.toml >/dev/null 2>&1"


def app_colours(serial: Serial, qmp: Path) -> dict:
    """Dolphin and a GTK 3 window after `pult apply` (ADR 0037, issue #77).

    Dolphin is preinstalled (install/packages/desktop.txt); `pacman -Q`
    confirms it. The default profile is applied again so Pult sees it.
    Each app is shown full screen on an empty workspace and captured;
    `themed` says whether the capture has the palette's colour
    and none of the colours the app shows unthemed. The GTK window is
    checked under the profile. Dolphin is checked under Dracula, since
    the packaged scheme already has the profile's colours; the profile
    is applied again afterwards. `state` is what the guest reports: exit codes,
    the GTK import line, whether adw-gtk3-dark is installed, whether Pult
    has a `kde` entry and wrote the scheme, and the GTK theme setting.
    """
    state = serial.run(
        "pacman -Q dolphin >/dev/null 2>&1; echo DOLPHIN=$?;"
        f" {PROFILE_APPLY}; echo APPLY=$?;"
        " echo GTK=$(grep -c '^@import url(\"pult.css\");$' ~/.config/gtk-3.0/gtk.css 2>/dev/null);"
        " echo ADW=$(test -d /usr/share/themes/adw-gtk3-dark/gtk-3.0 && echo 1);"
        " echo KDE_ENTRY=$(pult list 2>/dev/null | grep -c '^kde ');"
        " gsettings get org.gnome.desktop.interface gtk-theme", timeout=900)
    gtk = "/tmp/subarchy-gtk.py"
    serial.run(
        "printf '%s\\n' 'import gi' 'gi.require_version(\"Gtk\", \"3.0\")' 'from gi.repository import Gtk'"
        " 'w = Gtk.Window(title=\"subarchy-gtk\")' 'w.add(Gtk.Entry(text=\"SUBCULT\"))'"
        f" 'w.connect(\"destroy\", Gtk.main_quit)' 'w.show_all()' 'Gtk.main()' >{gtk}")
    windows, themed = {}, {}

    def show(name: str, command: str, colour: str, unthemed: tuple) -> None:
        windows[name] = serial.run(
            f"hyprctl -i 0 dispatch {shlex.quote(workspace_dispatch(9))} >/dev/null;"
            f" hyprctl -i 0 dispatch 'hl.dsp.exec_cmd(\"{command}\")' >/dev/null;"
            " for i in $(seq 30); do [ \"$(hyprctl -i 0 activeworkspace | grep -o 'windows: [0-9]*')\" != 'windows: 0' ] && break; sleep 1; done;"
            " sleep 3; hyprctl -i 0 dispatch 'hl.dsp.window.fullscreen({ mode = \"fullscreen\" })' >/dev/null; sleep 2;"
            " hyprctl -i 0 activewindow | grep -E '^\\s*(class|fullscreen):'", timeout=90)
        png = VM / f"app-{name}.png"
        screendump(qmp, png)
        themed[name] = has_colour(png, colour) and not any(has_colour(png, c) for c in unthemed)
        serial.run("hyprctl -i 0 dispatch 'hl.dsp.window.close()' >/dev/null; sleep 2;"
                   f" hyprctl -i 0 dispatch {shlex.quote(workspace_dispatch(1))} >/dev/null")

    show("gtk", f"python3 {gtk}", BASE, UNTHEMED["gtk"])
    # Dracula's base in the user's scheme; Dolphin must show Dracula's
    # mantle and not the packaged scheme's.
    # Serial.run drops the trailing newline; keep each output on its own line.
    state += "\n" + serial.run(
        "pult apply -yes dracula >/dev/null 2>&1; echo DRACULA=$?;"
        " echo KDE=$(grep -c '^BackgroundNormal=40,42,54$' ~/.local/share/color-schemes/Pult.colors 2>/dev/null)",
        timeout=300)
    show("dolphin", "dolphin", DRACULA_MANTLE, UNTHEMED["dolphin"] + (MANTLE,))
    state += "\n" + serial.run(f"{PROFILE_APPLY}; echo RESTORE=$?", timeout=300)
    return {"state": state, "windows": windows, "themed": themed}


def app_colours_ok(result: dict) -> bool:
    """Pult applied and wrote the GTK import, adw-gtk3-dark is installed
    and set, and both apps showed full screen in the palette's colours.
    Pult also wrote the KDE scheme for Dracula and the profile went back on."""
    state = set(result["state"].split())
    want = {"DOLPHIN=0", "APPLY=0", "GTK=1", "ADW=1", "'adw-gtk3-dark'",
            "KDE_ENTRY=1", "DRACULA=0", "KDE=1", "RESTORE=0"}
    windows = result["windows"]
    return (
        want <= state
        and "org.kde.dolphin" in windows.get("dolphin", "")
        and set(windows) == {"dolphin", "gtk"}
        and all(re.search(r"fullscreen: 2$", w, re.M) for w in windows.values())
        and result["themed"] == {"dolphin": True, "gtk": True}
    )


def lock_crash_ok(result: dict) -> bool:
    """A different process holds a secure lock after the kill, the desktop
    showed only before the lock and after the unlock, and the unit ended."""
    try:
        first_status, first_pid = result["first"].strip().splitlines()[-2:]
        second_status, second_pid, restarts = result["second"].strip().splitlines()[-3:]
        first, second = json.loads(first_status), json.loads(second_status)
        restarted = int(restarts) >= 1
    except ValueError:
        return False
    return (
        first.get("locked") is True and first.get("secure") is True
        and second.get("locked") is True and second.get("secure") is True
        and first_pid.isdigit() and second_pid.isdigit() and second_pid not in ("0", first_pid)
        and restarted
        and result["shown"] == {"before": True, "locked": False, "killed": False, "replaced": False, "unlocked": True}
        and result["end"].strip().splitlines()[-1:] == ["inactive"]
    )


def greeter_session_ok(output: str) -> bool:
    """No desktop process or update window for sddm, and neither its session
    target nor a subcult timer is up (or it has no user manager at all)."""
    fields = dict(line.split("=", 1) for line in output.strip().splitlines() if "=" in line)
    return (
        fields.get("PROCS") == "0" and fields.get("UPDATE") == "0"
        and (fields.get("MANAGER") != "active"
             or (fields.get("TARGET", "").split() == ["inactive", "inactive"] and fields.get("TIMERS") == "0"))
    )


def screensaver_ok(output: str) -> bool:
    """The render unit is Type=exec and found the shipped art matches."""
    fields = output.split()
    return len(fields) == 2 and fields[0] == "exec" and fields[1].isdigit() and int(fields[1]) > 0


def widget_hidden(status: str, widget: str) -> bool:
    """The shell status (its last JSON line) has widget loaded on some
    output and shown on none: a hardware widget with its hardware absent."""
    try:
        doc = json.loads(status.strip().splitlines()[-1])
        loaded, shown = doc["loaded"], doc["shown"]
        return any(widget in ids for ids in loaded.values()) and not any(widget in ids for ids in shown.values())
    except (IndexError, ValueError, KeyError, TypeError, AttributeError):
        return False


def full_bar_ok(status: str, layout: Path = ROOT / "default" / "shell" / "bar.json") -> bool:
    """Some output's bar loaded every widget of the shipped full layout.

    The machine layer may add widgets but not remove them, so the loaded
    ids are a superset of the default layout's left, center and right.
    """
    try:
        sections = json.loads(layout.read_text())["layout"]
        want = {i for s in ("left", "center", "right") for i in sections[s]}
        loaded = json.loads(status.strip().splitlines()[-1])["loaded"]
        return bool(want) and any(want <= set(ids) for ids in loaded.values())
    except (IndexError, ValueError, KeyError, TypeError, AttributeError):
        return False


def bar_layers_ok(output: str) -> bool:
    """One bar layer per monitor: the layer count, then the monitor count."""
    fields = output.split()
    return len(fields) == 2 and all(f.isdigit() for f in fields) and fields[0] == fields[1] != "0"


def workspace_dispatch(workspace: int) -> str:
    """The Lua expression the bar's workspace click sends, built from
    shell/Commons/HyprDispatch.js so the test follows the shell."""
    js = (ROOT / "shell" / "Commons" / "HyprDispatch.js").read_text()
    m = re.search(r"function workspace\(id\) \{\s*return '([^']*)' \+ Number\(id\) \+ '([^']*)'", js)
    if m is None:
        raise ValueError("HyprDispatch.js workspace() changed shape; update workspace_dispatch")
    return m.group(1) + str(int(workspace)) + m.group(2)


def wait_for(serial: Serial, command: str, seconds: int = 60) -> str:
    """Poll a shell condition in the guest for up to `seconds`."""
    return serial.run(
        f"for i in $(seq {seconds}); do {command} && break; sleep 1; done", timeout=seconds + 30
    )


def boot(disk: Path, vars_file: Path, online_full: bool = False) -> bool:
    qmp = socket_path("qmp.sock")
    cmd = qemu_command(
        vars_file, "-drive", f"file={disk},if=virtio,format=qcow2",
        "-qmp", f"unix:{qmp},server=on,wait=off",
    )
    started = time.monotonic()
    proc, serial, log = start(cmd, VM / "boot-serial.log")
    try:
        serial.expect(re.compile(rb"assphrase for"), 180)
        print(f"install-test: LUKS prompt after {time.monotonic() - started:.0f}s")
        time.sleep(2)
        screendump(qmp, VM / "luks.png")  # Plymouth draws the prompt (ADR 0013)
        # Three wrong passphrases, then the right one. With tries=0 the
        # prompt keeps asking; systemd-cryptsetup's default of three would
        # end in the initrd's emergency shell, which the locked root
        # account cannot open. Each wait covers the key check (about 2 s).
        for _ in range(3):
            serial.send(WRONG_PASSPHRASE + "\n")
            time.sleep(10)
        screendump(qmp, VM / "luks-retry.png")  # the prompt after a failed passphrase
        serial.send(PASSPHRASE + "\n")
        unlocked = serial.expect(re.compile(rb"login: |emergency mode"), 180)
        unlock_retry = unlocked.endswith(b"login: ") and b"account is locked" not in unlocked
        if not unlock_retry:
            # Emergency mode: sulogin waits for Enter, then the plain
            # console asks for the passphrase again. The right passphrase
            # sent above may have been that Enter, if sulogin was already
            # waiting; when no prompt follows, press Enter now. This only
            # gets the boot to the remaining checks; the unlock check fails.
            try:
                serial.expect(re.compile(rb"Press Enter"), 60)
            except TimeoutError:
                pass
            try:
                serial.expect(re.compile(rb"assphrase for"), 20)
            except TimeoutError:
                serial.send("\n")
                serial.expect(re.compile(rb"assphrase for"), 120)
            serial.send(PASSPHRASE + "\n")
            serial.expect(re.compile(rb"login: "), 180)
        print(f"install-test: login prompt after {time.monotonic() - started:.0f}s")
        serial.send(USER + "\n")
        serial.expect(re.compile(rb"Password: "), 30)
        serial.send(PASSWORD + "\n")
        serial.claim_prompt(60)
        sudo = f"echo {PASSWORD} | sudo -S -p ''"
        results = {
            "osr": serial.run("cat /etc/os-release"),
            "kernel": serial.run("uname -r"),
            "root": serial.run("findmnt -no FSTYPE,OPTIONS /"),
            "crypt": serial.run("lsblk -lno TYPE,NAME"),
            "mounts": serial.run("findmnt -lno TARGET,OPTIONS -t btrfs"),
            "zram": serial.run("swapon --show=NAME --noheadings"),
            "snapper": serial.run(f"{sudo} snapper -c root list-configs"),
            "nm": serial.run("systemctl is-enabled NetworkManager"),
            "shell": serial.run("getent passwd " + USER),
            # The user's interactive zsh, as a terminal would start it.
            "shell_setup": serial.run(
                "TERM=xterm-256color zsh -ic"
                " 'alias ls; alias cd; type n | head -1; echo starship=$STARSHIP_CONFIG; [[ -e ~/.config/starship.toml ]] && echo own-prompt; echo atuin=${+functions[_atuin_search]}"
                " zoxide=${+functions[__zoxide_z]} prompt=${+functions[_starship]}; echo SETUP_DONE' 2>&1"
            ),
            "uki": serial.run(f"{sudo} ls /boot/EFI/Linux"),
            "subvols": serial.run(f"{sudo} btrfs subvolume list /"),
            # System services and hardening (ADR 0013, 0018-0021, 0063).
            "ufw": serial.run(f"{sudo} ufw status verbose"),
            "lsm": serial.run("cat /sys/kernel/security/lsm; echo; cat /sys/module/apparmor/parameters/enabled"),
            "sysctl": serial.run("sysctl -n kernel.kptr_restrict kernel.dmesg_restrict net.ipv4.tcp_syncookies"),
            # Firmware boot entries named Limine or Subarchy: how many, how
            # many name a partition that does not exist, and how many are
            # labelled Subarchy (#197).
            "boot_entries": serial.run(
                "n=0; d=0; for g in $(efibootmgr -v | grep -iE '^Boot[0-9A-F]{4}\\*? +(limine|subarchy)' | grep -oiE 'GPT,[0-9a-f-]+' | cut -d, -f2);"
                " do n=$((n+1)); lsblk -rno PARTUUID | grep -qix \"$g\" || d=$((d+1)); done;"
                " s=$(efibootmgr | grep -cE '^Boot[0-9A-F]{4}\\*? +Subarchy\\b'); echo \"entries=$n dangling=$d subarchy=$s\";"
                f" {sudo} grep -c 'removed the boot entry' /var/log/subarchy-install.log"
            ),
            # Docker (ADR 0055): on demand, not for the user without sudo,
            # and its published ports behind ufw.
            "docker": serial.run(
                "systemctl is-enabled docker.socket; systemctl is-enabled docker.service; systemctl is-active docker.service;"
                f" id -nG | tr ' ' '\\n' | grep -cx docker; docker info >/dev/null 2>&1 && echo USER_CAN || echo USER_CANNOT;"
                f" {sudo} docker info --format '{{{{.ServerVersion}}}}' >/dev/null 2>&1 && echo SUDO_CAN || echo SUDO_CANNOT;"
                f" systemctl is-active docker.service; {sudo} grep -c 'BEGIN UFW AND DOCKER' /etc/ufw/after.rules;"
                " docker compose version >/dev/null 2>&1 && echo COMPOSE; docker buildx version >/dev/null 2>&1 && echo BUILDX",
                timeout=120,
            ),
            # Tailscale (ADR 0058): the daemon runs, nobody is signed in.
            "tailscale": serial.run(
                "systemctl is-enabled tailscaled; systemctl is-active tailscaled;"
                " tailscale status 2>&1 | grep -ci 'logged out'; tailscale version | head -1"
            ),
            # No account is tailscaled's operator (ADR 0058, ADR 0062): the
            # user cannot change tailscaled directly (signed out, `down` would
            # change nothing anyway), and the panel goes through the root
            # helper its polkit action names, without a password in the
            # active session only. Taildrop arrives through a system unit
            # for the installed user, which waits while signed out and is
            # wanted by tailscaled, so it starts whenever tailscaled does.
            "tailscale_helper": serial.run(
                f"{sudo} tailscale debug prefs | grep -cE '\"OperatorUser\": \"[^\"]+\"';"
                " tailscale down >/dev/null 2>&1 && echo USER_CONTROLS || echo USER_DENIED;"
                " pkaction --verbose --action-id tv.subcult.tailscale | grep -E 'implicit (any|active)|exec.path' | tr -s ' ';"
                " test -x /usr/lib/subcult/tailscale-helper && echo HELPER;"
                f" test -L /etc/systemd/system/tailscaled.service.wants/subcult-taildrop@{USER}.service && echo WANTED;"
                f" systemctl is-enabled subcult-taildrop@{USER}.service; systemctl is-active subcult-taildrop@{USER}.service"
            ),
            # lazydocker through polkit (ADR 0055): the action names the
            # root side and keeps the password a while; the launcher entry
            # starts `subcult docker tui`.
            "docker_tui": serial.run(
                "pkaction --verbose --action-id tv.subcult.docker.tui | grep -E 'implicit active|exec.path' | tr -s ' ';"
                " test -x /usr/lib/subcult/lazydocker-root && echo ROOT_SIDE;"
                " grep -c '^Exec=subcult-docker-tui$' /usr/share/applications/subcult-lazydocker.desktop"
            ),
            # One command from each group of install/packages/cli.txt.
            "cli_tools": serial.run(
                "for c in curl rsync 7z bat eza rg fzf zoxide jq yq tldr starship atuin btop yazi lazygit lazydocker tmux"
                " fastfetch gh gt tea delta yt-dlp ffmpeg magick dust duf claude codex opencode cliamp ttfx; do"
                " command -v $c >/dev/null || echo missing:$c; done; tea --version >/dev/null 2>&1 || echo missing:tea-runs; echo CLI_DONE"
            ),
            # The apps rebuilt in Subarchy's repository, linecast for the
            # weather widget, Proton VPN and the app list's repository apps,
            # from install/packages/desktop.txt. /usr/bin/voxtype is made by
            # the package's install script, so it also shows that script ran.
            "desktop_apps": serial.run(
                "for c in voxtype localsend linecast proton-mail proton-pass pass-cli protonvpn-app protonvpn"
                " proton-authenticator proton-drive dolphin ark chromium signal-desktop halloy obsidian bw"
                " system-config-printer qalculate-qt okular swayimg grim slurp satty gpu-screen-recorder vlc obs"
                " kdenlive gimp inkscape glaxnimate qbittorrent; do command -v $c >/dev/null || echo missing:$c; done; echo APPS_DONE"
            ),
            "power_key": serial.run("busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager HandlePowerKey;"
                                    " busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager HandlePowerKeyLongPress"),
            # DNS trust (ADR 0020), self-contained: first the connection as
            # first boot left it (never switched, so untrusted by the
            # NetworkManager dispatcher), then untrusted
            # (global Quad9 only), trusted with QEMU's resolver as the
            # user's server (its link is the default route and answers),
            # and back to untrusted, which the later checks run under.
            "dns": serial.run(DNS_STEPS.format(sudo=sudo), timeout=240),
            "services": serial.run("systemctl is-active avahi-daemon power-profiles-daemon; systemctl is-enabled bluetooth"),
            # Exercise the CLI even without a battery: the auto-profile
            # service otherwise exits before importing its Python bindings.
            "power_cli": serial.run("powerprofilesctl --help >/dev/null; echo POWER_CLI_EXIT=$?"),
            "cmdline": serial.run("cat /proc/cmdline"),
            # The three wrong passphrases typed at the prompt, and no
            # emergency shell in this boot.
            "unlock": serial.run(f"{sudo} journalctl -b -o cat | grep -c 'Failed to activate with specified passphrase';"
                                 f" {sudo} journalctl -b -o cat | grep -c 'Emergency Shell'"),
            # Boot images built by the install: one UKI per kernel, none of
            # mkinitcpio's preset images (nothing boots them).
            "boot_images": serial.run(
                f"for k in linux-zen linux-lts; do {sudo} grep -c \"Building UKI for $k (\" /var/log/subarchy-install.log; done;"
                f" {sudo} grep -c 'Building image from preset' /var/log/subarchy-install.log; {sudo} ls /boot | grep -c '^initramfs-'"
            ),
            # GPU modes (ADR 0006): a VM has no hybrid graphics, so the uwsm
            # hook must stay silent and the session start in its default.
            "gpu": serial.run("test -r /usr/share/uwsm/env-hyprland.d/50-subarchy-gpu && echo HOOK;"
                              " subcult-gpu-env | wc -l; subcult gpu mode"),
            # Hardware detection (ADR 0005): the host's CPU, emulated devices.
            "hw": serial.run("pacman -Qq | grep -E '^(linux-firmware.*|intel-ucode|amd-ucode|thermald)$'; subcult hw info"),
            "update_timer": serial.run(
                "systemctl --user list-timers --all --no-legend | grep -c subcult-update-check;"
                " systemctl --user start subcult-update-check.service; cat ~/.local/state/subcult/update-count",
                timeout=120,
            ),
            # The check retries a failed fetch and logs each attempt (#343).
            "update_retries": serial.run(
                "systemctl --user show -p Result --value subcult-update-check; journalctl --user -b -u subcult-update-check -o cat | grep 'update check:';"
                " test -e ~/.local/state/subcult/update-stale && echo STALE; true"
            ),
            "power_auto": serial.run("systemctl show -p Result --value subcult-power-auto; journalctl -b -u subcult-power-auto -o cat"),
            "plymouth": serial.run(f"{sudo} journalctl -b -o cat | grep -c 'Show Plymouth Boot Screen'"),
            # The splash theme (ADR 0013): selected, and its files installed.
            "plymouth_theme": serial.run("plymouth-set-default-theme; ls /usr/share/plymouth/themes/subarchy | sort | tr '\\n' ' '; echo"),
            # Channels (ADR 0026): a new install is on stable; edge includes
            # Arch's mirrorlist; back to stable warns about newer packages.
            # Before the channel step below, which moves to edge and back. Only
            # after an online install from the full image (#337).
            # `pacman -Qu` never prints that warning (it logs at debug level);
            # only an upgrade plan does. Sync a throwaway database against the
            # stable channel, so the system's own databases stay as they are.
            # Let pacman's alpm download user traverse the temporary directory.
            "newer": serial.run(
                f"d=$(mktemp -d) && chmod 711 \"$d\" && ln -s /var/lib/pacman/local \"$d/\""
                f" && {sudo} pacman -Sy --dbpath \"$d\" --logfile /dev/null >/dev/null"
                f" && {sudo} pacman -Sup --dbpath \"$d\" --logfile /dev/null 2>&1"
                " || echo 'error: sync or upgrade plan failed'",
                timeout=180,
            ) if online_full else "",
            "channel": serial.run(
                "subcult channel; echo ---; sudo subcult channel set edge; subcult channel; echo ---;"
                " grep -c 'Include = /etc/pacman.d/mirrorlist' /etc/pacman.d/subcult-mirrorlist; echo ---;"
                " sudo subcult channel set stable; echo ---; grep -c archive.archlinux.org /etc/pacman.d/subcult-mirrorlist;"
                " grep -c subcult-mirrorlist /etc/pacman.conf; grep -A1 -x '\\[multilib\\]' /etc/pacman.conf",
                timeout=60,
            ),
            # The repository key is trusted (ADR 0025, subarchy-keyring).
            "keyring": serial.run(f"{sudo} pacman-key --list-keys CCE8B0F3BCDD601D909773E4466AA6E8241453D2 2>&1 | grep -c 'Arch Registry'"),
            # The installer drops the image's unsigned [subarchy] database, so
            # pacman does not refuse it before the first signed sync.
            "pacman_db": serial.run("pacman -Q pacman 2>&1 >/dev/null | grep -c signature"),
            # Packages install without a manual `pacman -Sy` (#369): the
            # first network connection fetches the databases the installer
            # could not leave.
            "pacman_ready": serial.run(
                "for i in $(seq 60); do LC_ALL=C pacman -Sp fprintd >/tmp/plan 2>&1 && break; sleep 2; done;"
                " tail -5 /tmp/plan; ls /var/lib/pacman/sync;"
                " grep -q '/fprintd-' /tmp/plan && ! grep -q 'does not exist' /tmp/plan && echo READY;"
                f" {sudo} journalctl -b -u subcult-package-databases -o cat | tail -5",
                timeout=180,
            ),
            # Hardware fixes (ADR 0050): the VM gets the ones every x86 machine
            # gets; their files are in place; the regulatory domain follows the zone
            # and wireless-regdb's database is there to apply it.
            "fixes": serial.run("subcult hw fixes; echo ---; cat /etc/modprobe.d/hid_apple.conf; echo ---; grep '^WIRELESS_REGDOM=' /etc/conf.d/wireless-regdom; test -s /usr/lib/firmware/regulatory.db && echo regdb-ok"),
            # The system screens take the user's palette (ADR 0037): SDDM's
            # theme.conf, Limine's colours, a recoloured splash (one initramfs
            # rebuild), Chromium's colour policy (written though Chromium is not
            # installed, over the packaged default); again: nothing.
            # The first run is the privileged half with pkexec's PATH, which
            # has no /usr/local/bin: the rebuild must still reach every UKI.
            "theme_system": serial.run(
                "mkdir -p ~/.config/subcult/theme && printf '%s' '{\"schema\": 1, \"appearance\": \"dark\", \"colors\": {\"base\": \"#1a1b26\", \"text\": \"#c0caf5\", \"mauve\": \"#bb9af7\", \"surface0\": \"#24283b\"}}' > ~/.config/subcult/theme/palette.json;"
                f" {sudo} touch /tmp/theme-stamp; sleep 1;"
                f" {sudo} env PATH=/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/subcult-theme system-apply"
                " --colors base=#1a1b26,mauve=#bb9af7,surface0=#24283b,text=#c0caf5 --appearance dark; echo SYSTEM_APPLY_EXIT=$?;"
                f" {sudo} cp /boot/limine.conf /tmp/limine-after-theme.conf; echo ---;"
                f" subcult theme apply-system --elevate sudo; {sudo} diff -u /tmp/limine-after-theme.conf /boot/limine.conf; echo ---;"
                f" {sudo} find /boot/EFI/Linux -name '*.efi' -newer /tmp/theme-stamp | wc -l;"
                f" {sudo} find /boot/EFI/Linux -name '*.efi' ! -newer /tmp/theme-stamp | wc -l; echo ---;"
                f" grep -c '^base=#1a1b26' /usr/share/sddm/themes/subarchy/theme.conf; {sudo} grep -c '^interface_branding_colour: bb9af7' /boot/limine.conf;"
                # The default screens (ADR 0052): SUBARCHY at boot, SUBCULT at login.
                f" {sudo} grep -c '^interface_branding: SUBARCHY$' /boot/limine.conf;"
                " grep -c '^logo=/usr/share/subcult/screens/subcult/login.png$' /usr/share/sddm/themes/subarchy/theme.conf;"
                " plymouth-set-default-theme; grep -c 'SetBackgroundTopColor(0.102, 0.106, 0.149)' /usr/share/plymouth/themes/subarchy-user/subarchy-user.script",
                timeout=600,
            ),
            # subcult update: snapshot, pacman -Syu, migrations, report.
            "update": serial.run(
                # Authenticate with this disposable VM's password, then share
                # its sudo timestamp. Never use this password on a real host.
                "sudo -k; sudo -n /usr/bin/subcult-update privileged services >/dev/null 2>&1; echo UNAUTH_STEP_EXIT=$?;"
                " setsid --wait subcult update --yes </dev/null; echo UNAUTH_UPDATE_EXIT=$?;"
                f" {sudo} true && subcult update --yes </dev/null; echo UPDATE_EXIT=$?"
                f" && {sudo} snapper -c root list --columns description",
                timeout=900,
            ),
            # A snapshot must show up as a boot entry (limine-snapper-sync).
            "snapshot": serial.run(
                f"{sudo} rm -f /etc/subarchy-after-snapshot && {sudo} snapper -c root create -d install-test >/dev/null && sleep 5"
                f" && {sudo} limine-snapper-sync >/dev/null 2>&1; {sudo} cat /boot/limine.conf",
                timeout=120,
            ),
            # Marker made after every snapshot: a restore must remove it.
            "marker": serial.run(f"{sudo} touch /etc/subarchy-after-snapshot && echo MARKED"),
            "state": serial.run("systemctl is-system-running --wait", timeout=120),
            "failed": serial.run("systemctl --failed --no-legend --plain | awk '{print $1}'"),
        }
        # The theme probe deliberately writes a different palette. Reset it
        # before the greeter and bar checks assert the shipped colours.
        results["theme_reset"] = serial.run(
            "cp /usr/share/subcult/default/theme/palette.json ~/.config/subcult/theme/palette.json"
            " && subcult theme apply-system --elevate sudo && echo THEME_RESET", timeout=600)
        # Desktop (ADR 0029-0032): the SDDM greeter, then a test-only
        # autologin into the uwsm/Hyprland session.
        results["greeter"] = wait_for(serial, "pgrep -a sddm-greeter", 60)
        time.sleep(3)
        screendump(qmp, VM / "greeter.png")
        results["greeter_colours"] = distinct_colours(VM / "greeter.png")
        results["greeter_palette"] = colours_in(VM / "greeter.png", 800)
        results["sddm_log"] = serial.run("journalctl -b -o cat | grep -i 'qml' | grep -ci 'error\\|is not a type\\|cannot assign\\|Could not load' ; true")
        # The installer named the account and session as SDDM's last, so the
        # greeter's user field is filled and its sign-in starts subarchy.desktop
        # before the first sign-in.
        results["greeter_user"] = serial.run(f"{sudo} cat /var/lib/sddm/state.conf")
        # Nothing of the desktop runs for the greeter's sddm user: no bar,
        # idle or clipboard service, no graphical-session.target, no update
        # check or calendar timer, no Hyprland update or donation window. The
        # bar once came up about 15 s in.
        time.sleep(20)
        results["greeter_session"] = serial.run(
            "echo PROCS=$(pgrep -u sddm -fc 'quickshell|hypridle|wl-paste|subcult-');"
            " echo UPDATE=$(pgrep -fc 'hyprland-(update|donate)-screen');"
            " echo MANAGER=$(systemctl is-active user@$(id -u sddm).service);"
            f" echo TARGET=$({sudo} -u sddm XDG_RUNTIME_DIR=/run/user/$(id -u sddm)"
            " systemctl --user is-active graphical-session.target hyprland-session.target | tr '\\n' ' ');"
            f" echo TIMERS=$({sudo} -u sddm XDG_RUNTIME_DIR=/run/user/$(id -u sddm)"
            " systemctl --user list-timers --no-legend 'subcult-*' | wc -l)")
        # Failed passwords (ADR 0063): 10 tries, a 2-minute lock.
        results["faillock"] = serial.run("grep -E '^(deny|unlock_time) ' /etc/security/faillock.conf")
        serial.run(
            f"echo {PASSWORD} | sudo -S -p '' -v && sudo mkdir -p /etc/sddm.conf.d"
            f" && printf '[Autologin]\\nUser={USER}\\nSession=subarchy.desktop\\n'"
            f" | sudo tee /etc/sddm.conf.d/zz-install-test.conf >/dev/null && sudo systemctl restart sddm"
        )
        results["hyprland"] = wait_for(serial, f"pgrep -u {USER} -x Hyprland", 90)
        results["hypr_opts"] = wait_for(
            serial,
            "hyprctl -i 0 getoption general:gaps_out 2>/dev/null | grep -q gap "
            "&& hyprctl -i 0 getoption general:gaps_out && hyprctl -i 0 binds | grep 'description: Terminal'",
            60,
        )
        # What Super+K lists (ADR 0056): every default key with a description.
        results["keymap"] = serial.run("hyprctl -i 0 binds | sed -n 's/^\\s*description: //p' | sort -u")
        results["uwsm"] = serial.run("systemctl --user list-units --plain --no-legend 'wayland-wm@*'")
        # The session turns off upstream's update news and donation request,
        # and neither window runs (the greeter's were counted above).
        results["hypr_news"] = serial.run(
            "hyprctl -i 0 getoption ecosystem:no_update_news; hyprctl -i 0 getoption ecosystem:no_donation_nag;"
            " echo UPDATE=$(pgrep -fc 'hyprland-(update|donate)-screen')")
        # The desktop shell (shell and look design, Task 16).
        results["shell_active"] = wait_for(
            serial, "systemctl --user is-active subcult-shell.service | grep -qx active && echo ACTIVE", 90)
        time.sleep(8)
        # The screensaver render does not hold back the session target (and
        # the bar), and skips the default palette the package rendered.
        results["screensaver_unit"] = serial.run(
            "systemctl --user show -p Type --value subcult-screensaver.service;"
            " journalctl --user -b -u subcult-screensaver.service -o cat | grep -c 'shipped art'")
        # The serial login has no WAYLAND_DISPLAY; the shell runs on the session's.
        shell_ipc = "quickshell ipc --any-display -p /usr/share/subcult/shell call subcult.shell status"
        results["shell_status"] = serial.run(shell_ipc)
        results["layers"] = serial.run(
            "hyprctl -i 0 layers | grep -c 'namespace: subcult-bar'; hyprctl -i 0 monitors | grep -c '^Monitor '")
        # Exercise the generated commands twice from each state. Merely
        # accepting dispatch is insufficient: an unknown Lua field toggles.
        dpms_probe = r"""
import json, os, pathlib, subprocess, time
config = pathlib.Path('/run/user', str(os.getuid()), 'subcult/hypridle.conf').read_text()
assert 'inhibit_sleep = 3' in config, config
commands = dict(line.strip().split(' = ', 1) for line in config.splitlines()
                if ' = ' in line and 'dpms(' in line)
# hypridle hands the line to a shell, and the wake hook holds two commands.
on, off = (['sh', '-c', commands[key].replace('hyprctl ', 'hyprctl -i 0 ', 1)]
           for key in ('after_sleep_cmd', 'on-timeout'))
try:
    for expected, command in ((True, on), (False, off), (True, on)):
        for _ in range(2):
            subprocess.run(command, check=True, capture_output=True)
            time.sleep(0.3)
            monitors = json.loads(subprocess.check_output(['hyprctl', '-i', '0', '-j', 'monitors']))
            assert monitors and all(m['dpmsStatus'] == expected for m in monitors), monitors
    print('DPMS_IDEMPOTENT')
finally:
    subprocess.run(on, check=True, capture_output=True)
"""
        results["idle_service"] = serial.run(
            "systemctl --user is-active subcult-idle.service; grep -c 'timeout = 420' /run/user/$(id -u)/subcult/hypridle.conf; "
            + "python3 -c " + shlex.quote(dpms_probe), timeout=60)
        # The lock (ADR 0036): its own unit locks the session; the shell dying
        # leaves it locked; the password typed into it unlocks and the
        # program exits; the shell comes back on its own.
        lock_status = "quickshell ipc --any-display -p /usr/share/subcult/lock call subcult.lock status"
        results["lock"] = serial.run(
            f"systemctl --user start subcult-lock.service; sleep 4; {lock_status}; echo ---;"
            f" systemctl --user kill --signal=SIGKILL subcult-shell.service; sleep 4; {lock_status}; echo ---;"
            f" W=$(ls /run/user/$(id -u) | grep -m1 '^wayland-[0-9]'); WAYLAND_DISPLAY=$W wtype -s 200 -k Return; sleep 2; {lock_status}; echo ---;"
            f" WAYLAND_DISPLAY=$W wtype -s 200 '{PASSWORD}' -k Return; sleep 5;"
            " systemctl --user is-active subcult-lock.service; systemctl --user is-active subcult-shell.service",
            timeout=120)
        results["fonts"] = serial.run(
            "for r in monospace sans-serif serif; do fc-match -f '%{family[0]}\\n' $r; done")
        results["gtk"] = serial.run(
            "gsettings get org.gnome.desktop.interface icon-theme; gsettings get org.gnome.desktop.interface cursor-theme")
        results["discord"] = serial.run(
            "test -f /usr/share/applications/discord.desktop"
            " && test -f /usr/share/chromium/extensions/cbghhgpcnddeihccjmnadmkaejncjndb.json && echo WEBAPP_OK")

        # Pult applied the default theme for the new user (ADR 0037).
        results["pult"] = serial.run("pult doctor 2>&1; echo PULT_RC=$?", timeout=60)
        # Its Subarchy targets (issue #76): the shell and lock palette and the
        # Hyprland colour file are Pult's own files from the install on.
        results["pult_targets"] = serial.run(
            "pult list | grep -c '^subarchy-.*owned'; head -1 ~/.config/subcult/theme/hyprland.lua")

        # Neovim's first launch needs no network (ADR 0045): run it in a
        # network namespace as the user, with the config from /etc/skel.
        results["nvim"] = serial.run(
            f"{sudo} unshare -n runuser -u $(id -un) -- nvim --headless '+lua print(require(\"lazy\").stats().count)'"
            " '+lua print(\"SCHEME=\" .. tostring(vim.g.colors_name) .. \" LAYER=\" .. tostring(vim.g.subarchy_layer))' +qa 2>&1; echo NVIM_RC=$?", timeout=120)
        # Licence notices (#283): each installed package in the matrix owns its
        # notice files at the listed paths. A bounded list, not a filesystem walk.
        results["notices"] = "\n".join(serial.run(c, timeout=60) for c in notice_commands(NOTICE_ROWS, NOTICE_EXPECTED))
        # The bar and the idle sample come first, before any window is open.
        screendump(qmp, VM / "bar.png")
        results["bar_colours"] = colours_in(VM / "bar.png", 26)
        # Idle cost over a quiet minute: voluntary context switches of the
        # shell's main thread (budgeted) and of all its threads (reported).
        pid = serial.run("pgrep -u $(id -u) -f 'quickshell -n -p /usr/share/subcult/shell' | head -1").strip()
        main = "awk '/^voluntary_ctxt_switches/ {print $2}' /proc/%s/status" % pid
        threads = ("for t in /proc/%s/task/*; do echo \"${t##*/}"
                   " $(awk '/^voluntary_ctxt_switches/ {print $2}' $t/status 2>/dev/null)\"; done" % pid)

        minutes = []

        def idle_minute():
            if not pid.isdigit():
                return None
            before, before_all = serial.run(main).strip(), serial.run(threads)
            time.sleep(60)
            after, after_all = serial.run(main).strip(), serial.run(threads)
            total = thread_wakeups(before_all, after_all)
            if not (before.isdigit() and after.isdigit()) or total is None:
                return None
            minutes.append(int(after) - int(before))
            return int(after) - int(before), total
        results["idle"], results["idle_all"] = quietest_minute(idle_minute)
        results["idle_minutes"] = minutes
        # Idle resident memory of the whole session (every process of the
        # user: compositor, shell, portals, agents) in KiB, taken after the
        # quiet minutes, and the installed package count (ADR 0054 budgets).
        # The per-process list says what makes up the sum (issue #289).
        mem = serial.run("ps -u $(id -u) -o rss= | awk '{s += $1} END {print s + 0}'").strip()
        results["mem"] = int(mem) if mem.isdigit() else -1
        results["mem_processes"] = serial.run("ps -u $(id -u) -o rss=,comm=")
        # Printing (ADR 0022): CUPS is not running until something asks for a
        # printer; then it finds an IPP printer through Avahi and prints to
        # it. The printer is CUPS's own test printer, in the guest, and the
        # job goes straight to it without saving it first (CUPS 2.4.21 on).
        # The test printer is reached as localhost: the guest's own .local
        # name also has Tailscale's link-local address, which ippeveprinter
        # cannot listen on.
        results["cups_idle"] = serial.run("systemctl is-enabled cups.socket; systemctl is-active cups.socket cups.service")
        results["printing"] = serial.run(
            "mkdir -p /tmp/print; echo hello >/tmp/print.txt;"
            " (ippeveprinter -n localhost -f application/pdf,image/urf -d /tmp/print -k 'Subarchy Test' >/tmp/print.log 2>&1 &);"
            " for i in $(seq 15); do lpstat -e | grep -x Subarchy_Test && break; sleep 1; done;"
            " lp -d Subarchy_Test /tmp/print.txt;"
            " for i in $(seq 40); do grep -q '^%PDF' /tmp/print/*.pdf 2>/dev/null && echo PRINTED && break; sleep 1; done; tail -n 2 /tmp/print.log;"
            " ss -Hlnt 'sport = :631' | awk '{print \"LISTEN\", $4}'; pkill -x ippeveprinter", timeout=120)
        # The offline manual (ADR 0067, #277): installed, its links work from
        # disk, and without a graphical session `subcult help manual` prints
        # its address.
        results["manual"] = serial.run(
            "env -u WAYLAND_DISPLAY -u DISPLAY subcult help manual;"
            " m=/usr/share/doc/subarchy/manual; test -s $m/docs/commands/index.html && echo MANUAL_PAGES;"
            " grep -l 'href=\"/[^/]' -r $m | wc -l; ls /usr/share/applications/subarchy-manual.desktop")
        # The agent skill (ADR 0047, #324): Claude Code's link in the user's
        # home and Codex's system copy both reach the packaged SKILL.md.
        results["skill"] = serial.run(
            "head -2 ~/.claude/skills/subarchy/SKILL.md | tail -1; head -2 /etc/codex/skills/subarchy/SKILL.md | tail -1")
        pkgs = serial.run("pacman -Qq | wc -l").strip()
        results["packages"] = int(pkgs) if pkgs.isdigit() else -1
        # A catalog theme recolours the bar through Pult alone (issue #76);
        # the default profile then puts Subarchy's own colours back.
        results["pult_theme"] = serial.run("pult apply -yes dracula >/dev/null 2>&1; echo PULT_APPLY=$?", timeout=120)
        time.sleep(3)
        screendump(qmp, VM / "bar-dracula.png")
        results["dracula_colours"] = colours_in(VM / "bar-dracula.png", 26)
        results["pult_restore"] = serial.run(
            "pult apply -yes -profile /usr/share/subcult/default/theme/subarchy.toml >/dev/null 2>&1; echo PULT_RESTORE=$?;"
            " grep -ci '\"base\": \"#100b19\"' ~/.config/subcult/theme/palette.json", timeout=120)
        # Qt/KDE and GTK apps in Pult's colours (issue #77).
        results["app_colours"] = app_colours(serial, qmp)
        # The shell's Hyprland dispatches on a Lua config: the workspace click
        # expression, taken from shell/Commons/HyprDispatch.js.
        results["dispatch"] = serial.run(
            f"hyprctl -i 0 dispatch {shlex.quote(workspace_dispatch(3))} >/dev/null; sleep 1;"
            " hyprctl -i 0 activeworkspace -j | grep -o '\"id\": [0-9]*' | head -1;"
            f" hyprctl -i 0 dispatch {shlex.quote(workspace_dispatch(1))} >/dev/null; sleep 1")
        # Alt-Tab between two terminals. First through the global shortcuts
        # real keys take, next then commit at once as a quick tap sends them:
        # from the second (focused) terminal it must land on exactly the first
        # (the session may hold other windows) and leave no switcher open.
        # Then over IPC, back to the other one (the second, unless the first
        # switch failed). Both are closed afterwards. Each switch starts once
        # the shell's focus history has the focused window first (its IPC
        # state), and the result is polled: under host load the shell can lag
        # Hyprland by seconds. Windows are compared by address, as a terminal's
        # title changes once its shell prints a prompt. Each switch has 30
        # seconds for all its waits, which keeps the command inside its timeout.
        glob = "hyprctl -i 0 dispatch 'hl.dsp.global(\"subcult:altswitch-%s\")' >/dev/null"
        alt = "quickshell ipc --any-display -p /usr/share/subcult/shell call subcult.altswitch"
        # cur: the focused window's address in $f, empty when none is focused.
        # seen ADDRESS: until the shell's history has it first, its state in $s.
        # focus ADDRESS: until Hyprland has it focused, the focused one in $f.
        # Both try at least once and give up at $end.
        waits = (
            " cur() { f=$(hyprctl -i 0 activewindow | head -1);"
            " case \"$f\" in 'Window '*) f=${f#Window }; f=${f%% *};; *) f=;; esac; };"
            " seen() { while :; do s=$(" + alt + " state);"
            " case \"$s\" in *\"$1\"*) return;; esac; [ $SECONDS -ge $end ] && return; sleep 0.25; done; };"
            " focus() { while :; do cur; [ \"$f\" = \"$1\" ] && return; [ $SECONDS -ge $end ] && return; sleep 0.25; done; };")
        results["altswitch"] = serial.run(
            waits + " hyprctl -i 0 dispatch 'hl.dsp.exec_cmd(\"kitty\")' >/dev/null;"
            " for i in $(seq 20); do [ $(hyprctl -i 0 clients | grep -c '^Window ') -ge 1 ] && break; sleep 1; done;"
            " sleep 1; cur; w1=$f;"
            " hyprctl -i 0 dispatch 'hl.dsp.exec_cmd(\"kitty\")' >/dev/null;"
            " for i in $(seq 20); do [ $(hyprctl -i 0 clients | grep -c '^Window ') -ge 2 ] && break; sleep 1; done;"
            " sleep 1; cur; w2=$f; n=$(hyprctl -i 0 clients | grep -c '^Window ');"
            f" end=$((SECONDS+30)); seen \"$w2\"; s2=$s; {glob % 'next'}; {glob % 'commit'}; focus \"$w1\"; g=$f;"
            " while :; do o=$(hyprctl -i 0 layers | grep -c 'namespace: subcult-altswitch'); [ \"$o\" = 0 ] || [ $SECONDS -ge $end ] && break; sleep 0.25; done;"
            f" end=$((SECONDS+30)); seen \"$g\"; s1=$s; [ \"$g\" = \"$w1\" ] && t=$w2 || t=$w1; {alt} next; {alt} commit; focus \"$t\"; v=$f;"
            " echo \"N=$n\"; echo \"W1=$w1\"; echo \"W2=$w2\"; echo \"S2=$s2\"; echo \"G=$g\"; echo \"O=$o\"; echo \"S1=$s1\"; echo \"V=$v\";"
            " if [ \"$n\" -ge 2 ] && [ -n \"$w1\" ] && [ -n \"$w2\" ] && [ \"$w1\" != \"$w2\" ]; then"
            "   [ \"$g\" = \"$w1\" ] && [ \"$o\" = 0 ] && echo SWITCHED_GLOBAL;"
            "   [ \"$v\" = \"$t\" ] && echo SWITCHED_IPC;"
            " fi;"
            " for i in 1 2; do hyprctl -i 0 dispatch 'hl.dsp.window.close()' >/dev/null; sleep 1; done", timeout=180)
        # On battery: UPower replaced by python-dbusmock's template with
        # OnBattery set, then the shell restarted (it reads UPower at start;
        # a live hand-over between UPower owners is not tested). Then the real
        # UPower again: the restarted shell must be back on AC.
        results["battery"] = serial.run(
            f"{sudo} pacman -S --noconfirm --needed python-dbusmock >/dev/null 2>&1"
            f" && {sudo} systemctl stop upower.service"
            f" && ({sudo} python3 -m dbusmock --system --template upower -p '{{\"OnBattery\": true}}'"
            " >/tmp/upower-mock.log 2>&1 &) && sleep 3"
            " && busctl get-property org.freedesktop.UPower /org/freedesktop/UPower org.freedesktop.UPower OnBattery"
            " && systemctl --user restart subcult-shell.service && sleep 8"
            f" && {shell_ipc}", timeout=300)
        # A battery lock must use still art even when motion is forced on.
        results["lock_battery"] = serial.run(
            "mkdir -p ~/.config/subcult; echo '{\"mode\":\"on\"}' >~/.config/subcult/motion.json;"
            f" systemctl --user start subcult-lock.service; sleep 4; {lock_status};"
            f" W=$(ls /run/user/$(id -u) | grep -m1 '^wayland-[0-9]'); WAYLAND_DISPLAY=$W wtype -s 200 '{PASSWORD}' -k Return; sleep 3;"
            " echo '{\"mode\":\"auto\"}' >~/.config/subcult/motion.json", timeout=60)
        # Keep-awake: a logind idle inhibitor that a shell restart keeps.
        shell_call = "quickshell ipc --any-display -p /usr/share/subcult/shell call subcult.shell"
        inhibited = "systemd-inhibit --list --no-legend 2>/dev/null | grep -c SUBCULT"
        results["keep_awake"] = serial.run(
            f"{shell_call} keepAwake true; sleep 1; {inhibited};"
            f" systemctl --user restart subcult-shell.service; sleep 8; {inhibited};"
            f" {shell_call} keepAwake false; sleep 1; {inhibited}", timeout=120)
        results["ac_again"] = serial.run(
            f"{sudo} pkill -f '[d]busmock --system --template upower'; {sudo} systemctl start upower.service"
            f" && sleep 2 && systemctl --user restart subcult-shell.service && sleep 8 && {shell_ipc}")
        # After the restarts above, so their QML errors are read too; -b
        # covers every start in the boot. The start count is the positive
        # control: an empty error list only means something when the query
        # sees all five starts (the session, the automatic restart after the
        # lock test's SIGKILL, then battery, keep-awake and back on AC).
        results["shell_starts"] = serial.run(
            "journalctl --user -b -u subcult-shell.service -o cat --no-pager | grep -c '^Started '")
        results["shell_errors"] = serial.run(
            "journalctl --user -b -u subcult-shell.service --no-pager"
            " | grep -vE 'Failed to (connect|create) pipewire context|MESA|ZINK'"
            " | grep -E 'ERROR|TypeError|ReferenceError|is not a type|Cannot assign' | head -5")
        time.sleep(3)
        screendump(qmp, VM / "session.png")
        results["session_colours"] = distinct_colours(VM / "session.png")
        # The lock program dying (ADR 0070), apart from the shell dying
        # earlier: the unit starts a replacement, which takes over the lock
        # the compositor kept, and the password still unlocks. A terminal in
        # a colour nothing else draws stands for the desktop: it must not
        # show in any capture between the lock and the unlock. Last, because
        # a refused replacement leaves the session locked for good.
        results["lock_crash"] = lock_crash(serial, qmp, lock_status)
        serial.run(f"{sudo} rm -f /etc/sddm.conf.d/zz-install-test.conf")
        # Last, because it ends the boot: shut down with the session locked.
        results["lock_shutdown"] = lock_shutdown(serial, qmp, proc, lock_status, f"{sudo} poweroff")
        print(f"install-test: locked shutdown: {results['lock_shutdown']['frames']} frames captured,"
              f" desktop visible in frames {results['lock_shutdown']['exposed'] or 'none'}")
    except TimeoutError as e:
        timeout_screen(qmp, "boot-timeout.png")
        proc.kill()
        print(f"install-test: FAIL during boot, timed out {e}", file=sys.stderr)
        print(serial.tail(), file=sys.stderr)
        return False
    finally:
        stop(proc, log)

    r = results
    record_budgets({"shell_main_thread_wakeups_per_minute": r["idle"], "session_rss_kb": r["mem"], "packages": r["packages"]})
    state = r["state"].strip().splitlines()[-1] if r["state"].strip() else ""
    checks = {
        "os-release ID=subarchy": "ID=subarchy" in r["osr"],
        "kernel is linux-zen": "zen" in r["kernel"],
        "root is btrfs subvolume @": r["root"].startswith("btrfs") and "subvol=/@" in r["root"],
        "root is on LUKS (crypt)": any(line.startswith("crypt") for line in r["crypt"].splitlines()),
        "@home, @log, @pkg mounted": all(f"subvol=/{sv}" in r["mounts"] for sv in ("@home", "@log", "@pkg")),
        "zstd compression": "compress=zstd:3" in r["mounts"],
        "zram swap": "zram" in r["zram"],
        "snapper root config": "root" in r["snapper"],
        "NetworkManager enabled": r["nm"].strip().endswith("enabled"),
        "login shell is zsh": r["shell"].strip().endswith("/usr/bin/zsh"),
        "interactive zsh has the aliases, starship, atuin and zoxide": "SETUP_DONE" in r["shell_setup"]
        and "eza -lh" in r["shell_setup"] and "cd=zd" in r["shell_setup"].replace("'", "") and "n is a" in r["shell_setup"]
        # Subarchy's prompt, unless the user already has one (Pult writes
        # ~/.config/starship.toml with the theme).
        and ("starship=/usr/share/subcult/default/shell/starship.toml" in r["shell_setup"] or "own-prompt" in r["shell_setup"])
        and "atuin=1 zoxide=1 prompt=1" in r["shell_setup"],
        "both UKIs present": "subarchy_linux-zen.efi" in r["uki"] and "subarchy_linux-lts.efi" in r["uki"],
        "each kernel built once, as its UKI; no initramfs images on the ESP": r["boot_images"].split() == ["1", "1", "0", "0"],
        "disk unlock asks again without limit (rd.luks.options has tries=0)":
            re.search(r"\brd\.luks\.options=\S*\btries=0\b", r["cmdline"]) is not None,
        "three wrong passphrases ask again, then the right one boots, with no emergency mode": unlock_retry
        and r["unlock"].split() == ["3", "0"],
        "snapshot boot entry": "rootflags=subvol=/@/.snapshots/" in r["snapshot"],
        "no self-referencing EFI entry": "/EFI/BOOT/BOOTX64.EFI" not in r["snapshot"],
        "subcult update authenticates before privileged work": "UNAUTH_STEP_EXIT=1" in r["update"]
        and "UNAUTH_UPDATE_EXIT=1" in r["update"],
        "subcult update reuses authorized sudo": "\nUPDATE_EXIT=0" in r["update"] and "eboot needed" in r["update"],
        "hardware fixes applied (hid_apple fnmode, regulatory domain US and its database)": "hid-apple-fkeys" in r["fixes"]
        and "options hid_apple fnmode=2" in r["fixes"] and 'WIRELESS_REGDOM="US"' in r["fixes"] and "regdb-ok" in r["fixes"],
        "new install on the stable channel, switches to edge and back": channel_ok(r["channel"]),
        "repository key trusted (subarchy-keyring)": r["keyring"].strip().splitlines()[-1:] == ["1"],
        "packages install without a manual sync": "READY" in r["pacman_ready"].splitlines(),
        "no unsigned repository database left behind": r["pacman_db"].strip().splitlines()[-1:] == ["0"],
        "daily update check timer and count": r["update_timer"].splitlines()[0:1] == ["1"]
        and r["update_timer"].strip().splitlines()[-1].isdigit(),
        "power profile service (no battery: unchanged)": r["power_auto"].splitlines()[0:1] == ["success"]
        and "no system battery" in r["power_auto"],
        "powerprofilesctl Python bindings available without a battery": "POWER_CLI_EXIT=0" in r["power_cli"],
        "update took a snapshot": "subcult update" in r["update"].split("UPDATE_EXIT")[-1],
        "marker created after the snapshots": "MARKED" in r["marker"],
        "@factory snapshot": any(line.endswith(" path @factory") for line in r["subvols"].splitlines()),
        "system running, or degraded only by allowlisted units": system_state_ok(state, r["failed"]),
        "hardware packages: microcode for the guest's CPU, no firmware in a VM": hw_ok(r["hw"]),
        "GPU hook installed, silent without hybrid graphics": r["gpu"].split()[:2] == ["HOOK", "0"]
        and "chosen:  intel" in r["gpu"],
        "ufw active, incoming denied": "Status: active" in r["ufw"] and "deny (incoming)" in r["ufw"],
        "ufw lets LocalSend in on 53317 tcp and udp": all(
            any(line.split()[:3] == [port, "ALLOW", "IN"] for line in r["ufw"].splitlines())
            for port in ("53317/tcp", "53317/udp")
        ),
        "AppArmor enabled": "apparmor" in r["lsm"] and r["lsm"].strip().endswith("Y"),
        "sysctl hardening": r["sysctl"].split() == ["2", "1", "1"],
        "the installer removed an earlier install's boot entry and kept its own, labelled Subarchy": r["boot_entries"].split()
        == ["entries=1", "dangling=0", "subarchy=1", "1"],
        "docker starts on demand, needs sudo, and is behind ufw": r["docker"].split()
        == ["enabled", "disabled", "inactive", "0", "USER_CANNOT", "SUDO_CAN", "active", "1", "COMPOSE", "BUILDX"],
        "tailscale is installed and running, signed out": r["tailscale"].split()[:3] == ["enabled", "active", "1"],
        "no Tailscale operator; the panel's helper under its polkit action; Taildrop receiver running":
            tailscale_helper_ok(r["tailscale_helper"]),
        "lazydocker reaches Docker through its polkit action": docker_tui_ok(r["docker_tui"]),
        "command-line and terminal apps installed": "CLI_DONE" in r["cli_tools"] and "missing:" not in r["cli_tools"],
        "voxtype, LocalSend, linecast, the Proton apps and the app list's repository apps installed": "APPS_DONE" in r["desktop_apps"]
        and "missing:" not in r["desktop_apps"],
        "power button: a short press is left to the session, a long press powers off": r["power_key"].split()
        == ["s", '"ignore"', "s", '"poweroff"'],
        # The dispatcher made the first-boot connection untrusted, so it has
        # no servers of its own (not QEMU's 10.0.2.3) and Quad9 answers.
        "DNS: a connection never switched is untrusted: no servers of its own, lookups through the global servers":
            dns_never_switched_ok(r["dns"]),
        "DNS: an untrusted connection has no servers of its own and resolves through Quad9 over strict TLS":
            dns_untrusted_ok(r["dns"]),
        "DNS: subcult dns set trusted --dns 10.0.2.3 makes the link the default route with that server, and it answers":
            dns_trusted_ok(r["dns"]),
        "DNS: back to untrusted clears the connection's ~. routing domain": dns_back_ok(r["dns"]),
        "avahi, power-profiles, bluetooth": r["services"].split() == ["active", "active", "enabled"],
        # Graphical splash is not checked: with console=ttyS0 (needed to
        # drive the test) Plymouth falls back to its text mode.
        "Plymouth runs and takes the LUKS prompt": "splash" in r["cmdline"]
        and r["plymouth"].strip().isdigit() and int(r["plymouth"].strip()) > 0,
        "SDDM greeter running": "sddm-greeter" in r["greeter"],
        "greeter drew something": r["greeter_colours"] > 1,
        "greeter shows the theme (ink background, no QML errors)": "100B19" in r["greeter_palette"]
        and r["sddm_log"].strip().splitlines()[-1:] == ["0"],
        "greeter offers the installed account before any sign-in": f"User={USER}" in r["greeter_user"].split(),
        "greeter's first sign-in starts the Subarchy session":
            "Session=/usr/share/wayland-sessions/subarchy.desktop" in r["greeter_user"].split(),
        "greeter runs no desktop: no bar, idle or clipboard, no session target, no update window":
            greeter_session_ok(r["greeter_session"]),
        "faillock: 10 failures lock for 2 minutes": r["faillock"].split() == ["deny", "=", "10", "unlock_time", "=", "120"],
        "no Hyprland update or donation window": len(re.findall(r"^(?:int: 1|bool: true)$", r["hypr_news"], re.M)) == 2
        and "UPDATE=0" in r["hypr_news"].split(),
        "screensaver render does not hold back the session, and skips the shipped colours":
            screensaver_ok(r["screensaver_unit"]),
        "default palette restored after the system-theme probe": "THEME_RESET" in r["theme_reset"],
        "theme apply-system recolours SDDM, Limine and the splash, rebuilding every UKI once (also with pkexec's PATH)": theme_system_ok(r["theme_system"]),
        "Plymouth theme selected with its images": "subarchy" in r["plymouth_theme"].split()
        and all(f in r["plymouth_theme"] for f in ("logo.png", "subarchy.script", "entry.png", "progress-bar.png")),
        "idle service runs generated config and DPMS on/off are idempotent":
            r["idle_service"].strip().splitlines()[0:2] == ["active", "1"] and "DPMS_IDEMPOTENT" in r["idle_service"],
        "lock locks, survives the shell dying, unlocks with the password": lock_ok(r["lock"]),
        "lock comes back after its process is killed, keeps the desktop hidden, then unlocks": lock_crash_ok(r["lock_crash"]),
        "a locked session stays hidden while the machine shuts down": r["lock_shutdown"]["hidden_before"]
        and r["lock_shutdown"]["frames"] >= 5 and not r["lock_shutdown"]["exposed"],
        "Hyprland session started": r["hyprland"].strip() != "",
        "session runs under uwsm": "wayland-wm@" in r["uwsm"],
        "every default key binding is loaded": set(r["keymap"].splitlines()) >= {
            b["description"] for b in json.loads((ROOT / "tools/site/keys.json").read_text())["bindings"]},
        "Subarchy Hyprland defaults loaded (flat look)": "gap data: 0 0 0 0" in r["hypr_opts"]
        and "description: Terminal" in r["hypr_opts"],
        "session drew something": r["session_colours"] > 1,
        "shell service active": "ACTIVE" in r["shell_active"],
        "shell log has no QML errors": r["shell_errors"].strip() == "",
        "shell log read covers all five shell starts": r["shell_starts"].strip().isdigit()
        and int(r["shell_starts"].strip()) >= 5,
        "one bar layer per monitor": bar_layers_ok(r["layers"]),
        "full bar with every widget of the default layout": full_bar_ok(r["shell_status"]),
        "HT3 widget loaded and hidden without headphones": widget_hidden(r["shell_status"], "subcult.ht3"),
        "bar colours (base, line, text)": {"100B19", "1F1830", "A78BFA"} <= r["bar_colours"],
        "font roles": r["fonts"].split("\n")[:3] == ["JetBrainsMono Nerd Font", "JetBrainsMono Nerd Font Propo", "Libertinus Mono"],
        "GTK icons and cursor": "'Papirus-Dark'" in r["gtk"] and "'subcult-cursor'" in r["gtk"],
        "Neovim starts offline with its plugins": "NVIM_RC=0" in r["nvim"] and "Failed" not in r["nvim"],
        "Neovim has the Subarchy layer and the subcult scheme": "LAYER=subarchy-nvim" in r["nvim"] and "SCHEME=subcult" in r["nvim"],
        "licence notices are installed where the notice matrix says": not notice_failures(NOTICE_ROWS, NOTICE_EXPECTED, r["notices"]),
        "Discord web app and Vencord Web installed": "WEBAPP_OK" in r["discord"],

        "pult doctor passes with subcult-minimal applied": "PULT_RC=0" in r["pult"] and "subcult-minimal" in r["pult"],
        "pult owns the shell palette and the Hyprland colours": r["pult_targets"].split()[:1] == ["2"] and "Generated by Pult" in r["pult_targets"],
        "a catalog theme recolours the bar through pult, and the profile restores it": "PULT_APPLY=0" in r["pult_theme"]
            and "282A36" in r["dracula_colours"] and r["pult_restore"].split() == ["PULT_RESTORE=0", "1"],
        "Dolphin and a GTK 3 app show Pult's colours (app-dolphin.png, app-gtk.png)": app_colours_ok(r["app_colours"]),
        "lock uses still art on battery even with motion on": '\"playing\":0' in r["lock_battery"] and '\"motion\":false' in r["lock_battery"] and '\"screensaver\":true' in r["lock_battery"],
        "shell sees battery power": '"onBattery":true' in r["battery"],
        "shell back on AC with the real UPower": '"onBattery":false' in r["ac_again"],
        "keep-awake inhibits idle, survives a shell restart, releases": r["keep_awake"].split() == ["1", "1", "0"],
        "workspace dispatch (Lua expression)": '"id": 3' in r["dispatch"],
        "Alt-Tab switches to the previous window (global shortcuts)": "SWITCHED_GLOBAL" in r["altswitch"].splitlines(),
        "Alt-Tab switches back (IPC)": "SWITCHED_IPC" in r["altswitch"].splitlines(),
        "shell idle within budget": idle_ok(r["idle"]),
        "CUPS waits on its socket": r["cups_idle"].split() == ["enabled", "active", "inactive"],
        "the agent skill is linked for Claude Code and Codex": r["skill"].split().count("subarchy") == 2,
        "the offline manual is installed and opens from subcult help": {
            "file:///usr/share/doc/subarchy/manual/docs/index.html", "MANUAL_PAGES", "0",
            "/usr/share/applications/subarchy-manual.desktop"} <= {line.strip() for line in r["manual"].splitlines()},
        "a network printer is found and prints": "PRINTED" in r["printing"].splitlines(),
        "CUPS listens on this machine only": set(re.findall(r"^LISTEN (\S+)", r["printing"], re.M)) == {"127.0.0.1:631", "[::1]:631"},
        "no printer applet without a printer": bool(r["mem_processes"].strip()) and "applet.py" not in r["mem_processes"],
        "session idle memory within budget": budget_ok("session_rss_kb", r["mem"], 20480),
        "package count within budget": budget_ok("packages", r["packages"], 5),
    }
    for name, ok in checks.items():
        print(f"install-test: {'ok  ' if ok else 'FAIL'} {name}")
    for problem in notice_failures(NOTICE_ROWS, NOTICE_EXPECTED, r["notices"]):
        print(f"install-test: notice readback: {problem} (packaging/notice-matrix.tsv)")
    checked = sorted(row["package"] for row in NOTICE_ROWS if row["package"] in NOTICE_EXPECTED and notice_paths(row))
    gaps = sorted(row["package"] for row in NOTICE_ROWS if row["package"] in NOTICE_EXPECTED and not notice_paths(row))
    print(f"install-test: notice readback: {len(checked)} installed packages checked at their matrix paths ({', '.join(checked)});"
          f" recorded notice gaps, not checked: {', '.join(gaps) or 'none'}")
    if not {"SWITCHED_GLOBAL", "SWITCHED_IPC"} <= set(r["altswitch"].splitlines()):
        print("install-test: Alt-Tab:\n" + r["altswitch"].strip())
    print(f"install-test: update check attempts: {update_check_attempts(r['update_retries'])}")
    if not checks["daily update check timer and count"]:
        print("install-test: update check:\n" + r["update_timer"].strip() + "\n" + r["update_retries"].strip())
    if not app_colours_ok(r["app_colours"]):
        a = r["app_colours"]
        print(f"install-test: app colours: {a['state'].split()} themed {a['themed']}\n{a['windows']}")
    if r["shell_errors"].strip():
        print("install-test: shell errors:\n" + r["shell_errors"].strip())
    print(f"install-test: shell idle: {r['idle']} main-thread wake-ups in the quietest 60 s sampled, {r['idle_all']} over all threads (budget file {IDLE_BUDGET})")
    print(f"install-test: shell idle minutes sampled (main thread): {' '.join(map(str, r['idle_minutes'])) or 'none'}")
    print(f"install-test: session idle memory: {r['mem']} KiB resident; packages installed: {r['packages']}")
    (VM / "session-processes.txt").write_text(r["mem_processes"])
    print("install-test: printing: " + " | ".join(r["printing"].splitlines()[-8:]))
    print("install-test: largest session processes (KiB resident, name; all in "
          f"{VM / 'session-processes.txt'}):\n" + "\n".join(f"  {kib:>8} {name}" for kib, name in session_processes(r["mem_processes"])))
    print(f"install-test: screenshots {VM / 'greeter.png'}, {VM / 'session.png'}, {VM / 'bar.png'}"
          f" ({r['greeter_colours']} and {r['session_colours']} colours)")
    if r["failed"].strip():
        print("install-test: failed units: " + ", ".join(r["failed"].split()))
    print(f"install-test: kernel {r['kernel'].strip()}, state {state}")
    if online_full:
        newer = no_local_newer(r["newer"])
        print(f"install-test: {'ok  ' if newer else 'FAIL'} an upgrade plan on the stable channel reports no \"local is newer\" warning for Arch's packages")
        if not newer:
            print("install-test: pacman -Sup:\n" + r["newer"].strip())
        checks["no local-is-newer warnings after first boot"] = newer
    return all(checks.values())


DOWN, ENTER = "\x1b[B", "\r"


class Recovery(NamedTuple):
    secure: bool
    snapshot: str
    before: dict[str, str]


def kernel_releases(serial: Serial) -> dict[str, str]:
    out = serial.run('for f in /usr/lib/modules/*/pkgbase; do echo "$(cat "$f") $(basename "$(dirname "$f")")"; done')
    versions = dict(re.findall(r"^(linux-zen|linux-lts) (\S+)$", out, re.M))
    if versions.keys() != {"linux-zen", "linux-lts"}:
        raise ValueError("missing Zen or LTS modules")
    return versions


def check_kernel(serial: Serial, route: str, kernel: str, release: str, secure: bool, snapshot: str = "") -> None:
    """Check the running kernel, a real module's vermagic, root and firmware together."""
    out = serial.run(
        'k=$(uname -r); d=/usr/lib/modules/$k; echo "$k"; cat "$d/pkgbase";'
        ' modinfo -F vermagic "$(find "$d/kernel" -name "*.ko*" -print -quit)" | cut -d" " -f1;'
        f' od -An -tu1 -j4 -N1 {SB_VAR} | tr -d " ";'
        ' tr " " "\\n" </proc/cmdline | grep "^rootflags=subvol=";'
        ' cat /etc/subarchy-recovery-marker'
    )
    subvol = f"/@/.snapshots/{snapshot}/snapshot" if snapshot else "/@"
    marker = "after" if route == "upgraded" else "before"
    expected = [release, kernel, release, str(int(secure)), f"rootflags=subvol={subvol}", marker]
    if out.replace("rootflags=subvol=@", "rootflags=subvol=/@").splitlines() != expected:
        raise ValueError(f"{route}: expected {expected}, got {out.splitlines()}")
    print(f"recovery: {route} {kernel} {release} vermagic={release} SecureBoot={int(secure)} subvol={subvol} marker={marker}")


def overlay(base: Path, firmware: Path, name: str) -> tuple[Path, Path]:
    disk, nvram = VM / f"{name}.qcow2", VM / f"{name}.fd"
    disk.unlink(missing_ok=True)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", str(base), str(disk)], check=True)
    shutil.copyfile(firmware, nvram)
    return disk, nvram


def kernel_recovery(base: Path, firmware: Path, archive: str, secure: bool) -> bool:
    name = "recovery-on" if secure else "recovery-off"
    disk, nvram = overlay(base, firmware, name)
    cmd = qemu_command(nvram, "-drive", f"file={disk},if=virtio,format=qcow2")
    proc, serial, log = start(cmd, VM / f"{name}.log")
    sudo = f"echo {PASSWORD} | sudo -S -p ''"
    try:
        unlock_and_login(serial)
        if secure:
            if "ENROLLED" not in serial.run(f"{sudo} subcult secureboot setup && echo ENROLLED", timeout=600):
                raise ValueError("Secure Boot setup failed")
            serial.send(f"{sudo} reboot\n")
            unlock_and_login(serial)
        before = kernel_releases(serial)
        serial.run(f"{sudo} -v")  # sudo's first-use lecture would precede the snapshot number
        snap = serial.run(
            f"{sudo} sh -c 'echo before >/etc/subarchy-recovery-marker'"
            " && sudo snapper -c root create -p -d kernel-recovery"
        ).strip()
        if not snap.isdigit():
            raise ValueError("snapshot creation failed")
        check_kernel(serial, "original", "linux-zen", before["linux-zen"], secure)
        # Keep the installed channel configuration intact. Require signed packages.
        config = ("[options]\\nArchitecture = auto\\nSigLevel = Required DatabaseOptional\\n"
                  + "".join(f"[{repo}]\\nServer = https://archive.archlinux.org/repos/{archive}/$repo/os/$arch\\n"
                            for repo in ("core", "extra")))
        result = serial.run(
            "sleep 5 && sudo limine-snapper-sync >/dev/null 2>&1"
            " && sudo sh -c 'echo after >/etc/subarchy-recovery-marker; touch /etc/subarchy-after-snapshot'"
            f" && printf '%b' '{config}' >/tmp/recovery.conf"
            " && sudo pacman --config /tmp/recovery.conf -Sy --noconfirm --noprogressbar linux-zen linux-lts"
            " && echo UPGRADED", timeout=1200,
        )
        if "UPGRADED" not in result:
            raise ValueError("kernel transaction failed")
        after = kernel_releases(serial)
        if any(after[k] == before[k] for k in before):
            raise ValueError("choose an archive with two different kernel releases")
        serial.send(f"{sudo} reboot\n")
        unlock_and_login(serial)
        check_kernel(serial, "upgraded", "linux-zen", after["linux-zen"], secure)
        serial.send(f"{sudo} reboot\n")
        limine_select(serial, (DOWN, ENTER))
        unlock_and_login(serial)
        check_kernel(serial, "upgraded", "linux-lts", after["linux-lts"], secure)
        serial.send(f"{sudo} poweroff\n")
    except (TimeoutError, ValueError):
        proc.kill()
        raise
    finally:
        stop(proc, log)
    # Both recovery routes start from the same post-upgrade ESP and NVRAM.
    for kernel in ("linux-zen", "linux-lts"):
        branch = f"{name}-{kernel}"
        copy, variables = overlay(disk, nvram, branch)
        if not boot_snapshot(copy, variables, kernel, Recovery(secure, snap, before)):
            return False
    return True


def limine_select(serial: Serial, keys: tuple[str, ...]) -> None:
    serial.expect(re.compile(rb'starting Boot[0-9A-Fa-f]+ "Subarchy"'), 60)
    time.sleep(1.5)  # let Limine draw its menu
    for key in keys:
        serial.send(key)
        time.sleep(0.3)


def boot_snapshot(disk: Path, vars_file: Path, kernel: str = "linux-zen", recovery: Recovery | None = None) -> bool:
    """Open Snapshots from the default Zen entry, then the newest snapshot."""
    cmd = qemu_command(vars_file, "-drive", f"file={disk},if=virtio,format=qcow2")
    proc, serial, log = start(cmd, VM / f"{disk.stem}-snapshot-serial.log" if recovery else VM / "snapshot-serial.log")
    try:
        entry = (DOWN,) if kernel == "linux-zen" else (DOWN, DOWN)
        limine_select(serial, (DOWN, DOWN, ENTER, DOWN, ENTER, *entry, ENTER))
        unlock_and_login(serial)
        if recovery:
            check_kernel(serial, "snapshot", kernel, recovery.before[kernel], recovery.secure, recovery.snapshot)
        cmdline = serial.run("cat /proc/cmdline")
        root = serial.run("findmnt -no FSTYPE /")
        state = serial.run("systemctl is-system-running --wait", timeout=120).strip()
        # Restore the booted snapshot over @, then boot the default entry
        # (ADR 0011): the marker made after the snapshot must be gone.
        # The tool reads each answer with a fresh buffered reader, so the
        # answers (restore, default backup description) arrive one at a
        # time. It ends with "Reboot now? [Y/n]", and the closed input
        # takes the default: the VM reboots into the default entry.
        serial.buf = b""
        serial.send(
            f"echo {PASSWORD} | sudo -S -p '' -v && (echo r; sleep 5; echo; sleep 5)"
            " | sudo limine-snapper-sync --restore\n"
        )
        restore = ANSI.sub("", serial.expect(re.compile(rb"Restore complete"), 600).decode(errors="replace"))
        unlock_and_login(serial)
        if recovery:
            check_kernel(serial, "restored", "linux-zen", recovery.before["linux-zen"], recovery.secure)
        restored = serial.run(
            "test -e /etc/subarchy-after-snapshot && echo MARKER_PRESENT || echo MARKER_GONE;"
            " findmnt -no OPTIONS / | tr , '\\n' | grep subvol=; systemctl is-system-running --wait",
            timeout=120,
        )
        serial.send(f"echo {PASSWORD} | sudo -S -p '' poweroff\n")
    except (ValueError, TimeoutError) as e:
        proc.kill()
        print(f"install-test: FAIL booting the snapshot, {e}", file=sys.stderr)
        return False
    finally:
        stop(proc, log)
    state = state.splitlines()[-1] if state else ""
    checks = {
        "snapshot booted": "subvol=/@/.snapshots/" in cmdline,
        "snapshot root is a writable overlay": root.strip() == "overlay",
        "snapshot system running or degraded": state in ("running", "degraded"),
        "restore from the snapshot succeeded": "Success: mv" in restore and "Restore complete" in restore,
        "after restore: change since snapshot gone": "MARKER_GONE" in restored,
        "after restore: boots @ and runs": "subvol=/@\n" in restored + "\n"
        and restored.strip().splitlines()[-1] in ("running", "degraded"),
    }
    for name, ok in checks.items():
        print(f"install-test: {'ok  ' if ok else 'FAIL'} {name}")
    return all(checks.values())


SB_VAR = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"


MEASURE_MEMORY = "8192"
MEASURE_SERVICES = "graphical-session.target subcult-shell.service"


def measure_cold_starts(base: Path, firmware: Path, runs: int) -> bool:
    """Run tools/iso/measure.py over `runs` pairs of cold starts of an 8 GiB
    guest (issue #392): one start left idle, then one with the memory load
    and the OOM run. Each record goes to build/vm/measure with the host's
    load, and the guest's time from the poweroff command to QEMU's exit."""
    out = VM / "measure"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    out.chmod(0o777)  # the guest's user writes here; the 9p share passes modes through
    disk, nvram = overlay(base, firmware, "measure")
    sudo = f"echo {PASSWORD} | sudo -S -p ''"
    # O_DIRECT: the host's page cache would make every later start a warm one.
    cmd = qemu_command(
        nvram, "-drive", f"file={disk},if=virtio,format=qcow2,cache=none",
        "-virtfs", f"local,path={ROOT / 'tools' / 'iso'},mount_tag=tools,security_model=none,readonly=on",
        "-virtfs", f"local,path={out},mount_tag=out,security_model=none", memory=MEASURE_MEMORY,
    )
    for number in range(2 * runs + 1):
        name = f"{(number + 1) // 2}-{'idle' if number % 2 else 'pressure'}"
        host_load = os.getloadavg()[0]
        started = time.monotonic()
        proc, serial, log = start(cmd, VM / f"measure-{number}.log")
        try:
            prompt = unlock_and_login(serial) - started
            if number == 0:
                # The first start prepares the disk: no greeter, so the session starts by itself.
                serial.run(
                    f"{sudo} -v && sudo mkdir -p /etc/sddm.conf.d && printf '[Autologin]\nUser={USER}\nSession=subarchy.desktop\n'"
                    " | sudo tee /etc/sddm.conf.d/zz-install-test.conf >/dev/null")
            else:
                state = serial.run("systemctl is-system-running --wait", timeout=180).strip()
                ready = wait_for(serial, f"[ \"$(systemctl --user is-active {MEASURE_SERVICES} | sort -u)\" = active ] && echo READY", 120)
                if "READY" not in ready:
                    raise ValueError(f"{name}: the desktop did not start ({state})")
                serial.run(f"{sudo} sh -c 'mkdir -p /run/tools /run/out; mount -t 9p -o trans=virtio,ro tools /run/tools; mount -t 9p -o trans=virtio out /run/out'")
                flags = "" if number % 2 else "--pressure --oom"
                done = serial.run(f"python3 /run/tools/measure.py --out /run/out/{name}.json {flags}; echo EXIT=$?", timeout=1500)
                if "EXIT=0" not in done:
                    raise ValueError(f"{name}: {done[-1500:]}")
            serial.send(f"{sudo} systemctl poweroff\n")
            asked = time.monotonic()
            proc.wait(timeout=180)
            if number:
                record = json.loads((out / f"{name}.json").read_text())
                record["host"] = {"load_before": round(host_load, 1), "load_after": round(os.getloadavg()[0], 1),
                                  "start_to_passphrase_ms": round(prompt * 1000),
                                  "poweroff_to_exit_ms": round((time.monotonic() - asked) * 1000)}
                (out / f"{name}.json").write_text(json.dumps(record, indent=1) + "\n")
                print(f"install-test: ok   measured {name}, host load {host_load:.1f}", flush=True)
        except (TimeoutError, ValueError, OSError, subprocess.TimeoutExpired) as e:
            proc.kill()
            print(f"install-test: FAIL measuring {name}: {e}", file=sys.stderr)
            return False
        finally:
            stop(proc, log)
    return True


def unlock_and_login(serial: Serial) -> float:
    """Unlock the disk and log in; returns when the passphrase prompt came."""
    serial.expect(re.compile(rb"assphrase for"), 240)
    prompted = time.monotonic()
    serial.send(PASSPHRASE + "\n")
    serial.expect(re.compile(rb"login: "), 180)
    serial.send(USER + "\n")
    serial.expect(re.compile(rb"Password: "), 30)
    serial.send(PASSWORD + "\n")
    serial.claim_prompt(60)
    return prompted


def start_swtpm(fresh: bool) -> tuple[subprocess.Popen, list[str]]:
    """A software TPM 2.0 and the QEMU arguments for it. Its state is kept
    in build/vm/tpm; `fresh` starts with an empty one."""
    tpm_dir = VM / "tpm"
    if fresh:
        shutil.rmtree(tpm_dir, ignore_errors=True)
    tpm_dir.mkdir(parents=True, exist_ok=True)
    tpm_sock = socket_path("swtpm.sock")
    tpm_sock.unlink(missing_ok=True)
    swtpm = subprocess.Popen(
        ["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={tpm_dir}", "--ctrl", f"type=unixio,path={tpm_sock}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(50):
        if tpm_sock.exists():
            break
        time.sleep(0.1)
    return swtpm, ["-chardev", f"socket,id=chrtpm,path={tpm_sock}", "-tpmdev", "emulator,id=tpm0,chardev=chrtpm",
                   "-device", "tpm-tis,tpmdev=tpm0"]


def boot_secureboot(disk: Path, vars_file: Path) -> bool:
    """Enroll keys with `subcult secureboot setup`, then boot with Secure
    Boot enforced, take a snapshot (rewrites limine.conf, so the enrolled
    config hash must follow) and boot once more (ADR 0012)."""
    # A software TPM for this phase (ADR 0010 TPM unlock); fresh each run.
    swtpm, tpm_args = start_swtpm(fresh=True)
    cmd = qemu_command(vars_file, "-drive", f"file={disk},if=virtio,format=qcow2", *tpm_args)
    proc, serial, log = start(cmd, VM / "secureboot-serial.log")
    sb_state = f"od -An -t u1 -j4 -N1 {SB_VAR}"
    tpm_boot = b""
    try:
        unlock_and_login(serial)
        before = serial.run(f"{sb_state}; subcult secureboot status")
        setup = serial.run(f"echo {PASSWORD} | sudo -S -p '' -v && sudo subcult secureboot setup; echo SETUP_EXIT=$?", timeout=600)
        serial.send("sudo reboot\n")
        unlock_and_login(serial)
        after = serial.run(f"{sb_state}; systemctl is-system-running --wait", timeout=120)
        status = serial.run(f"echo {PASSWORD} | sudo -S -p '' subcult secureboot status", timeout=120)
        serial.run(
            f"echo {PASSWORD} | sudo -S -p '' -v && sudo snapper -c root create -d secureboot-test"
            " && sleep 5 && sudo limine-snapper-sync >/dev/null 2>&1; echo SNAP_DONE",
            timeout=180,
        )
        serial.send("sudo reboot\n")
        unlock_and_login(serial)
        again = serial.run(f"{sb_state}; systemctl is-system-running --wait", timeout=120)
        # A theme change rewrites the colour lines of limine.conf. With the
        # config's hash enrolled in the boot loader, the hash must follow,
        # or the next boot stops at Limine. Only the accent changes here,
        # so the splash and the initramfs stay as they are.
        themed = serial.run(
            "mkdir -p ~/.config/subcult/theme && printf '%s' '{\"schema\": 1, \"appearance\": \"dark\", \"colors\":"
            " {\"base\": \"#100B19\", \"text\": \"#F0ECE4\", \"mauve\": \"#33aa77\"}}' > ~/.config/subcult/theme/palette.json;"
            f" echo {PASSWORD} | sudo -S -p '' -v && subcult theme apply-system --elevate sudo; echo THEME_EXIT=$?",
            timeout=600,
        )
        serial.send("sudo reboot\n")
        unlock_and_login(serial)
        themed_boot = serial.run(f"{sb_state}; systemctl is-system-running --wait", timeout=120)
        # TPM unlock (ADR 0010): bind the disk to PCR 7, then boot without
        # typing the passphrase.
        tpm = serial.run(
            f"echo {PASSWORD} | sudo -S -p '' -v && sudo env PASSWORD={PASSPHRASE} subcult disk tpm enable;"
            " echo TPM_EXIT=$?; subcult disk tpm status 2>&1 || sudo subcult disk tpm status",
            timeout=300,
        )
        serial.send("sudo reboot\n")
        tpm_boot = serial.expect(re.compile(rb"assphrase for|login: "), 240)
        if b"login: " in tpm_boot:
            serial.send(USER + "\n")
            serial.expect(re.compile(rb"Password: "), 30)
            serial.send(PASSWORD + "\n")
            serial.claim_prompt(60)
            tpm_state = serial.run("systemctl is-system-running --wait", timeout=120)
            serial.send(f"echo {PASSWORD} | sudo -S -p '' poweroff\n")
        else:
            tpm_state = ""
            proc.kill()
    except TimeoutError as e:
        proc.kill()
        print(f"install-test: FAIL in the Secure Boot phase, timed out {e}", file=sys.stderr)
        print(serial.tail(), file=sys.stderr)
        return False
    finally:
        stop(proc, log)
        swtpm.terminate()
        swtpm.wait(timeout=10)
    checks = {
        "Secure Boot off before setup": before.split()[:1] == ["0"],
        "status before enrollment": "Firmware setup mode: on" in before and "Secure Boot enforcement: off" in before
        and "firmware db: unknown" in before,
        "status after enforcing boot": "Secure Boot enforcement: on" in status and "Firmware setup mode: off" in status
        and "firmware db: match" in status and "Active boot file signatures: signed" in status,
        "subcult secureboot setup succeeded": "SETUP_EXIT=0" in setup,
        "boots with Secure Boot on": after.split()[:1] == ["1"] and after.split()[-1] in ("running", "degraded"),
        "still boots after limine.conf changed": again.split()[:1] == ["1"] and again.split()[-1] in ("running", "degraded"),
        "still boots after the theme recoloured the boot menu": "THEME_EXIT=0" in themed and "wrote /boot/limine.conf" in themed
        and themed_boot.split()[:1] == ["1"] and themed_boot.split()[-1] in ("running", "degraded"),
        "TPM unlock enabled": "TPM_EXIT=0" in tpm and "TPM unlock: on" in tpm,
        "boots without the passphrase (TPM)": b"assphrase for" not in tpm_boot
        and tpm_state.strip().splitlines()[-1:] in (["running"], ["degraded"]),
    }
    for name, ok in checks.items():
        print(f"install-test: {'ok  ' if ok else 'FAIL'} {name}")
    return all(checks.values())


def login_tpm_or_passphrase(serial: Serial) -> bool:
    """Log in after a boot that may unlock the disk with the TPM; True when
    no passphrase was asked for."""
    seen = serial.expect(re.compile(rb"assphrase for|login: "), 240)
    if b"assphrase for" in seen:
        serial.send(PASSPHRASE + "\n")
        serial.expect(re.compile(rb"login: "), 180)
    serial.send(USER + "\n")
    serial.expect(re.compile(rb"Password: "), 30)
    serial.send(PASSWORD + "\n")
    serial.claim_prompt(60)
    return b"assphrase for" not in seen


def boot_factory_reset(disk: Path, vars_file: Path) -> bool:
    """`subcult system factory-reset` (#262) on the disk the Secure Boot
    phase left: Secure Boot on, TPM unlock on, a snapshot and a recoloured
    boot menu. First a reset that keeps /home, then a full one; each must
    boot with Secure Boot and the TPM as before, and leave the old root on
    the disk until `remove-old`."""
    swtpm, tpm_args = start_swtpm(fresh=False)
    cmd = qemu_command(vars_file, "-drive", f"file={disk},if=virtio,format=qcow2", *tpm_args)
    proc, serial, log = start(cmd, VM / "factory-reset-serial.log")
    sudo = f"echo {PASSWORD} | sudo -S -p ''"
    sb_state = f"echo SB=$(od -An -t u1 -j4 -N1 {SB_VAR} | tr -d ' ')"
    after = ("test -e /etc/subarchy-reset-marker && echo ROOT_MARKER || echo ROOT_CLEAN;"
             " test -e ~/reset-home-marker && echo HOME_KEPT || echo HOME_GONE;"
             f" {sb_state}; test -d /usr/lib/modules/$(uname -r) && echo MODULES_MATCH;"
             " findmnt -no OPTIONS / | tr , '\\n' | grep subvol=;"
             f" {sudo} snapper -c root list >/dev/null && echo SNAPPER_OK;"
             f" {sudo} subcult system factory-reset list-old | sed 's/^/OLD /';"
             " echo STATE=$(systemctl is-system-running --wait)")
    keep = full = after_keep = after_full = removed = ""
    tpm_keep = tpm_full = False
    try:
        login_tpm_or_passphrase(serial)
        serial.run(f"{sudo} sh -c 'echo changed >/etc/subarchy-reset-marker' && touch ~/reset-home-marker")
        keep = serial.run(f"{sudo} subcult system factory-reset --keep-home --yes; echo RESET_EXIT=$?", timeout=900)
        serial.send(f"{sudo} reboot\n")
        tpm_keep = login_tpm_or_passphrase(serial)
        after_keep = serial.run(after, timeout=180)
        full = serial.run(f"{sudo} subcult system factory-reset --yes; echo RESET_EXIT=$?", timeout=900)
        serial.send(f"{sudo} reboot\n")
        tpm_full = login_tpm_or_passphrase(serial)
        after_full = serial.run(after + "; test -s ~/.zshrc && echo ZSHRC; echo OWNER=$(stat -c %U ~)", timeout=180)
        removed = serial.run(f"{sudo} subcult system factory-reset remove-old --yes; echo REMOVE_EXIT=$?;"
                             f" {sudo} subcult system factory-reset list-old", timeout=300)
        serial.send(f"{sudo} poweroff\n")
    except (TimeoutError, ValueError) as e:
        proc.kill()
        print(f"install-test: FAIL in the factory reset phase, {e}", file=sys.stderr)
        print(serial.tail(), file=sys.stderr)
    finally:
        stop(proc, log)
        swtpm.terminate()
        swtpm.wait(timeout=10)
    for name, out in (("keep-home", keep), ("full", full)):
        print(f"install-test: factory reset ({name}): " + " | ".join(out.strip().splitlines()[-6:]))

    def booted_ok(out: str) -> bool:
        return ("ROOT_CLEAN" in out and "SB=1" in out and "MODULES_MATCH" in out and "SNAPPER_OK" in out
                and re.search(r"^subvol=/@$", out, re.M) is not None
                and re.search(r"^STATE=(running|degraded)$", out, re.M) is not None)

    def old(out: str) -> list[str]:
        return re.findall(r"^OLD (@old-\S+)$", out, re.M)

    checks = {
        "factory reset keeping /home succeeded": "RESET_EXIT=0" in keep,
        "after reset: system back as installed, Secure Boot on, kernel matches its modules": booted_ok(after_keep),
        "after reset: /home kept and the old root kept": "HOME_KEPT" in after_keep
        and [o.split("-")[1] for o in old(after_keep)] == ["root"],
        "after reset: TPM unlock still works": tpm_keep,
        "full factory reset succeeded": "RESET_EXIT=0" in full,
        "after full reset: boots as installed": booted_ok(after_full) and tpm_full,
        "after full reset: /home as installed, the old one kept": "HOME_GONE" in after_full and "ZSHRC" in after_full
        and f"OWNER={USER}" in after_full and sorted(o.split("-")[1] for o in old(after_full)) == ["home", "root", "root"],
        "remove-old deletes the old roots and home": "REMOVE_EXIT=0" in removed and "No old root or home is left" in removed,
    }
    for name, ok in checks.items():
        print(f"install-test: {'ok  ' if ok else 'FAIL'} {name}")
    return all(checks.values())


def lock_ok(out: str) -> bool:
    """Playback, shell-crash survival, prompt without playback, then unlock.

    The VM has no fingerprint reader and no fprintd, so no fingerprint
    check runs (#93) although the package ships its PAM service.
    """
    parts = [p.strip() for p in out.split("---")]
    if len(parts) < 4:
        return False
    try:
        first = json.loads(parts[0].splitlines()[-1])
        second = json.loads(parts[1].splitlines()[-1])
        prompt = json.loads(parts[2].splitlines()[-1])
    except (ValueError, IndexError):
        return False
    tail = parts[3].splitlines()
    return (first.get("locked") is True and first.get("playing", 0) > 0
            and first.get("screensaver") is True and second.get("locked") is True
            and prompt.get("locked") is True and prompt.get("prompt") is True
            and prompt.get("playing") == 0 and tail[-2:] == ["inactive", "active"]
            and prompt.get("fingerprint") == "off" and prompt.get("fingerprintChecking") is False)


def hw_ok(out: str) -> bool:
    """The installed hardware packages, then `subcult hw info`.

    With KVM the guest has the host's CPU, so the microcode follows the
    machine the test runs on: Intel also gets thermald (ADR 0021), AMD does
    not. A VM has no radios or audio DSP, so no firmware package.
    """
    vendor = re.search(r"(?m)^CPU:\s+(\S+)", out)
    wanted = {"GenuineIntel": {"intel-ucode", "thermald"}, "AuthenticAMD": {"amd-ucode"}}.get(vendor.group(1) if vendor else "")
    installed = {w for w in out.split() if w in ("intel-ucode", "amd-ucode", "thermald")}
    return wanted is not None and installed == wanted and "linux-firmware" not in out and "VM:        QEMU" in out


def docker_tui_ok(out: str) -> bool:
    """pkaction's lines for tv.subcult.docker.tui, the root side, the entry."""
    return ("implicit active: auth_admin_keep" in out
            and "org.freedesktop.policykit.exec.path -> /usr/lib/subcult/lazydocker-root" in out
            and out.split()[-2:] == ["ROOT_SIDE", "1"])


def tailscale_helper_ok(out: str) -> bool:
    """No operator, the user refused, the polkit action, the helper, the receiver unit."""
    words = out.split()
    return (words[:2] == ["0", "USER_DENIED"]
            and "implicit any: auth_admin" in out
            and "implicit active: yes" in out
            and "org.freedesktop.policykit.exec.path -> /usr/lib/subcult/tailscale-helper" in out
            and words[-4:] == ["HELPER", "WANTED", "enabled", "active"])


def theme_system_ok(out: str) -> bool:
    """Two runs (the first rebuilds every UKI, the second changes nothing), then the files."""
    parts = [p.strip() for p in re.split(r"(?m)^---$", out)]
    if len(parts) != 4:
        return False
    first, second, ukis, files = parts
    fresh, stale = (ukis.split() + ["", ""])[:2]
    return (
        "rebuilding the initramfs" in first and "wrote /usr/share/sddm/themes/subarchy/theme.conf" in first
        and "wrote /etc/chromium/policies/managed/color.json" in first and "SYSTEM_APPLY_EXIT=0" in first
        and fresh.isdigit() and int(fresh) >= 2 and stale == "0"
        and "no initramfs rebuild" in second and "wrote" not in second
        and files.splitlines()[-6:-1] == ["1", "1", "1", "1", "subarchy-user"] and files.splitlines()[-1] == "1"
    )


# The DNS step's shell script. The VM's wired connection is the one
# NetworkManager made at first boot; QEMU's user network answers DNS on
# 10.0.2.3 in plaintext.
DNS_STEPS = (
    "(export SYSTEMD_COLORS=0 SYSTEMD_PAGER=cat;"
    " conn=$(nmcli -t -e no -f NAME,TYPE connection show --active | sed -n 's/:802-3-ethernet$//p' | head -n1);"
    " dev=$(nmcli -e no -g GENERAL.DEVICES connection show \"$conn\"); echo \"DEV=$dev\";"
    " subcult dns | grep -F \"$conn: \" | head -n1; resolvectl dns \"$dev\";"
    " resolvectl query --cache=no archlinux.org >/dev/null 2>&1; echo NEVER_SWITCHED_QUERY_EXIT=$?;"
    " resolvectl query --cache=no -i \"$dev\" archlinux.org >/dev/null 2>&1; echo NEVER_SWITCHED_LINK_QUERY_EXIT=$?; echo ---;"
    " {sudo} subcult dns set untrusted --connection \"$conn\"; echo UNTRUSTED_EXIT=$?;"
    " resolvectl status | sed -n '/^Global/,/^$/p'; resolvectl dns \"$dev\";"
    " resolvectl query --cache=no archlinux.org; echo QUERY_EXIT=$?;"
    " resolvectl query --cache=no -i \"$dev\" archlinux.org >/dev/null 2>&1; echo LINK_QUERY_EXIT=$?; echo ---;"
    " {sudo} subcult dns set trusted --connection \"$conn\" --dns 10.0.2.3; echo TRUSTED_EXIT=$?;"
    " resolvectl status \"$dev\"; resolvectl query --cache=no -i \"$dev\" archlinux.org; echo LINK_QUERY_EXIT=$?; echo ---;"
    " {sudo} subcult dns set untrusted --connection \"$conn\"; echo BACK_EXIT=$?;"
    " echo \"SEARCH=$(nmcli -e no -g ipv4.dns-search,ipv6.dns-search connection show \"$conn\" | tr -d '\\n')\")"
)


def dns_parts(out: str) -> list[str]:
    """The DNS step's output in its four parts (fewer when it was cut short)."""
    return [p.strip() for p in out.split("---")]


def dns_never_switched_ok(out: str) -> bool:
    """Never switched: the NetworkManager dispatcher made the first-boot
    connection untrusted, so `subcult dns` says so, the link lists no
    servers, a lookup succeeds and one restricted to the link cannot."""
    part = dns_parts(out)[0]
    link_dns = re.search(r"^Link \d+ \([^)]*\):(.*)$", part, re.M)
    return (
        re.search(r"^.+: untrusted \(", part, re.M) is not None
        and link_dns is not None and link_dns.group(1).strip() == ""
        and "NEVER_SWITCHED_QUERY_EXIT=0" in part
        and re.search(r"^NEVER_SWITCHED_LINK_QUERY_EXIT=[1-9]", part, re.M) is not None
    )


def dns_untrusted_ok(out: str) -> bool:
    """Untrusted: the switch worked, the global servers are Quad9 with strict
    DNS-over-TLS and no routing domain, the link lists no servers, a lookup
    succeeds and one restricted to the link cannot."""
    parts = dns_parts(out)
    if len(parts) < 2:
        return False
    part = parts[1]
    glob = part.split("\nLink ", 1)[0]
    link_dns = re.search(r"^Link \d+ \([^)]*\):(.*)$", part, re.M)
    return (
        "UNTRUSTED_EXIT=0" in part
        and "+DNSOverTLS" in glob and "9.9.9.9#dns.quad9.net" in glob and "~." not in glob
        and link_dns is not None and link_dns.group(1).strip() == ""
        and "archlinux.org:" in part and "QUERY_EXIT=0" in part.split("LINK_QUERY_EXIT")[0]
        and re.search(r"^LINK_QUERY_EXIT=[1-9]", part, re.M) is not None
    )


def dns_trusted_ok(out: str) -> bool:
    """Trusted with 10.0.2.3: the switch (and its own link lookup) worked;
    resolved shows the link as default route with that server and `~.`; a
    lookup restricted to the link answers."""
    parts = dns_parts(out)
    if len(parts) < 3:
        return False
    part = parts[2]
    return (
        "TRUSTED_EXIT=0" in part
        and ("+DefaultRoute" in part or re.search(r"Default Route: yes", part) is not None)
        and re.search(r"^\s*DNS Servers: 10\.0\.2\.3\s*$", part, re.M) is not None
        and re.search(r"^\s*DNS Domain: .*~\.", part, re.M) is not None
        and "archlinux.org:" in part and "LINK_QUERY_EXIT=0" in part
    )


def dns_back_ok(out: str) -> bool:
    """Back to untrusted: the switch worked and the profile has no search or
    routing domains left."""
    parts = dns_parts(out)
    return len(parts) >= 4 and "BACK_EXIT=0" in parts[3] and parts[3].splitlines()[-1:] == ["SEARCH="]


def update_check_attempts(journal: str) -> str:
    """Attempts the last update check used, from its journal lines (#343)."""
    found = re.findall(r"update check: (?:ok|giving up) after (\d+) attempt", journal)
    return found[-1] if found else "unknown"


def channel_ok(out: str) -> bool:
    """`subcult channel` output: stable first, edge with Arch's mirrorlist, back with the warning,
    and multilib enabled on the channel's mirrorlist."""
    parts = [p.strip() for p in out.split("---")]
    if len(parts) < 5:
        return False
    first, edge, include, back, stable = parts[0], parts[1], parts[2], parts[3], parts[4]
    return (
        first.startswith("stable (snapshot ")
        and edge.splitlines()[-1].startswith("edge")
        and include.splitlines()[-1] == "1"
        and "newer than the snapshot" in back
        # core, extra and multilib (ADR 0006) follow the channel.
        and stable.splitlines()[:2] == ["1", "3"]
        and stable.splitlines()[2:] == ["[multilib]", "Include = /etc/pacman.d/subcult-mirrorlist"]
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("iso", type=Path)
    ap.add_argument("--skip-install", action="store_true", help="boot the existing build/vm disk only")
    ap.add_argument("--guided", action="store_true", help="install by answering subarchy-setup from the image")
    ap.add_argument("--timeout-install", type=float, default=2400)
    ap.add_argument("--offline", action="store_true", help="install with the guest's network off (needs --guided)")
    ap.add_argument("--net", action="store_true", help="install from the network-install image, online (needs --guided)")
    ap.add_argument("--kernel-recovery", metavar="YYYY/MM/DD", help="run recovery against a later Arch archive after installation")
    ap.add_argument("--measure", type=int, default=0, metavar="N",
                    help="measure N pairs of cold starts in an 8 GiB guest after installation (tools/iso/measure.py), and no other check")
    args = ap.parse_args()
    if args.kernel_recovery and not re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", args.kernel_recovery):
        ap.error("--kernel-recovery expects YYYY/MM/DD")
    if args.offline and not args.guided:
        ap.error("--offline needs --guided: the image's own setup and repository")
    if args.net and (not args.guided or args.offline):
        ap.error("--net needs --guided and cannot be combined with --offline")
    for f in (args.iso, OVMF_CODE, OVMF_VARS, ROOT / "build" / "repo" / "subarchy.db"):
        if not f.exists():
            print(f"install-test: missing {f} (run make iso first)", file=sys.stderr)
            return 2
    disk, vars_file = VM / "disk.qcow2", VM / "OVMF_VARS.fd"
    write_config()
    if not args.skip_install and not install(args.iso, disk, vars_file, args.timeout_install, args.guided, args.offline, args.net):
        return 1
    if args.kernel_recovery:
        try:
            return 0 if all(kernel_recovery(disk, vars_file, args.kernel_recovery, mode) for mode in (False, True)) else 1
        except (TimeoutError, ValueError) as e:
            print(f"install-test: FAIL kernel recovery: {e}", file=sys.stderr)
            return 1
    if args.measure:
        return 0 if measure_cold_starts(disk, vars_file, args.measure) else 1
    # A failed check in one stage does not skip the others.
    ok = boot(disk, vars_file, args.guided and not args.offline and not args.net)
    ok = boot_snapshot(disk, vars_file) and ok
    ok = boot_secureboot(disk, vars_file) and ok
    ok = boot_factory_reset(disk, vars_file) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
