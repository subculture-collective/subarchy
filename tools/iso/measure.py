#!/usr/bin/env python3
"""Measure an installed Subarchy system and write one JSON record (issue #392).

Run as the desktop user, in the session to measure, with nothing open:

  measure.py --out FILE               boot, shutdown and three idle minutes
  measure.py --out FILE --pressure    and latency while memory is overfull
  measure.py --out FILE --oom         and what the kernel kills when it runs
                                      out; this can end the session
  measure.py --summary FILE...        a table of median, least and most

It changes no setting, installs nothing and sends nothing. A value that
could not be read is null, with the reason under "unmeasured"; it is never 0.
The load runs in its own user unit, which is stopped at the end and which
systemd stops by itself after LOAD_LIMIT seconds. The record names the
machine's model, but no host name, user or serial number.
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime
import glob
import json
import mmap
import os
from pathlib import Path
import random
import re
import select
import signal
import socket
import statistics
import subprocess
import sys
import time

MIB = 1 << 20
UNIT = "subcult-measure-load.service"
LOAD_LIMIT = 300
CHUNK = 256 * MIB
SHELL = "/usr/share/subcult/shell"
SHUTDOWN_MESSAGE = "98268866d1d54a499c4e98921d93bc40"  # logind's SD_MESSAGE_SHUTDOWN
SETTINGS = {
    "vm.swappiness": "/proc/sys/vm/swappiness",
    "vm.page-cluster": "/proc/sys/vm/page-cluster",
    "vm.watermark_scale_factor": "/proc/sys/vm/watermark_scale_factor",
    "vm.vfs_cache_pressure": "/proc/sys/vm/vfs_cache_pressure",
    "lru_gen.min_ttl_ms": "/sys/kernel/mm/lru_gen/min_ttl_ms",
    "transparent_hugepage": "/sys/kernel/mm/transparent_hugepage/enabled",
    "zswap.enabled": "/sys/module/zswap/parameters/enabled",
    "zram.algorithm": "/sys/block/zram0/comp_algorithm",
    "zram.disksize": "/sys/block/zram0/disksize",
    "cpu.governor": "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor",
}


class Record:
    def __init__(self) -> None:
        self.data: dict = {"schema": 1, "unmeasured": {}}

    def put(self, path: str, value, reason: str = "") -> None:
        """Set a dotted path. None is kept as null, with the reason."""
        *parents, leaf = path.split(".")
        at = self.data
        for name in parents:
            at = at.setdefault(name, {})
        at[leaf] = value
        self.data["unmeasured"].pop(path, None)
        if value is None:
            self.data["unmeasured"][path] = reason


def sh(*cmd: str, timeout: float = 30) -> str:
    """A command's output, or "" when it is missing, fails to finish or fails."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout if done.returncode == 0 else ""


def read(path: str | Path) -> str | None:
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return None


# Boot and shutdown.

def boot_phases(show: str) -> dict[str, int | None]:
    """The phases systemd-analyze prints, from `systemctl show`'s timestamps.

    Firmware and loader count back from the kernel's start. systemd writes 0
    for what it does not know. The initrd phase includes the wait for the
    disk passphrase.
    """
    at = {k: int(v) for k, v in re.findall(r"^(\w+)TimestampMonotonic=(\d+)$", show, re.M)}

    def span(end: str, start: str | None = None) -> int | None:
        if not at.get(end) or (start and not at.get(start)):
            return None
        return (at[end] - (at[start] if start else 0)) // 1000
    return {"firmware_ms": span("Firmware", "Loader"), "loader_ms": span("Loader"), "kernel_ms": span("InitRD"),
            "initrd_ms": span("Userspace", "InitRD"), "userspace_ms": span("Finish", "Userspace")}


def journal_span_ms(first: str, last: str) -> int | None:
    try:
        start, end = (int(json.loads(text)["__MONOTONIC_TIMESTAMP"]) for text in (first, last))
    except (ValueError, KeyError):
        return None
    return (end - start) // 1000


def measure_boot(r: Record) -> None:
    names = ("Firmware", "Loader", "InitRD", "Userspace", "Finish")
    for name, value in boot_phases(sh("systemctl", "show", *(f"-p{n}TimestampMonotonic" for n in names))).items():
        r.put(f"boot.{name}", value, "systemd has no timestamp for it")

    def stamp(unit: str, prop: str) -> int:
        got = re.search(r"=(\d+)", sh("systemctl", "--user", "show", "-p", prop, unit))
        return int(got[1]) if got else 0
    compositor = sh("systemctl", "--user", "list-units", "--plain", "--no-legend", "wayland-wm@*").split()
    start = stamp(compositor[0], "InactiveExitTimestampMonotonic") if compositor else 0
    end = stamp("subcult-shell.service", "ActiveEnterTimestampMonotonic")
    r.put("boot.compositor_to_shell_ms", (end - start) // 1000 if 0 < start < end else None, "the session's units have no start times")
    last_boot = ("journalctl", "-b", "-1", "-o", "json", "-n", "1")
    r.put("shutdown.previous_ms", journal_span_ms(sh(*last_boot, f"MESSAGE_ID={SHUTDOWN_MESSAGE}"), sh(*last_boot)),
          "the journal holds no clean shutdown of the previous boot")


# Idle cost. tools/iso/install-test.py judges its budgets with the same functions.

def thread_wakeups(before: str, after: str) -> int | None:
    """Wake-ups over all threads between two samples of `tid count` lines.

    Only threads in both samples count. A thread that exited in between took
    its count with it, and a plain difference of two sums came out as 60, 0
    and -10 for the same build; a thread that started in between has no
    earlier count. None when a sample has no usable line.
    """
    def read(text: str) -> dict[str, int]:
        rows = (line.split() for line in text.splitlines())
        return {r[0]: int(r[1]) for r in rows if len(r) == 2 and r[0].isdigit() and r[1].isdigit()}
    first, second = read(before), read(after)
    if not first or not second:
        return None
    return sum(second[tid] - count for tid, count in first.items() if tid in second)


def quietest_minute(sample, attempts: int = 3) -> tuple[int, int]:
    """The quietest of `attempts` idle minutes, as (main thread, all threads).

    `sample()` waits a minute and returns both counts, or None when they
    could not be read. Something else waking the shell (a D-Bus signal, a
    job still finishing after the tests before) only ever adds to a minute:
    runs of the same build read 11 to 16 against a limit of 15. A timer or
    a polling loop shows in every minute, so the quietest one is judged.
    Every minute is sampled, so the reported value is the quietest one and
    shows the headroom (issue #289): stopping at the first minute within
    budget reported 13 to 15 for builds whose quietest minute was lower.
    """
    best = (-1, -1)
    for _ in range(attempts):
        got = sample()
        if got is None:
            return (-1, -1)
        if best[0] < 0 or got[0] < best[0]:
            best = got
    return best


def session_processes(ps: str, count: int = 15) -> list[tuple[int, str]]:
    """The largest `count` processes of `ps -o rss=,comm=` output, as (KiB, name).

    The memory budget is the sum over every process of the user; this list
    says which processes make it up (issue #289). Lines that are not a
    number and a name (serial noise) are left out.
    """
    rows = []
    for line in ps.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            rows.append((int(parts[0]), parts[1].strip()))
    return sorted(rows, key=lambda row: -row[0])[:count]


def drm_memory(fdinfos) -> dict[str, int]:
    """Resident GPU memory in KiB by driver, device and region, from DRM fdinfo.

    A client's descriptors share one client id and repeat its numbers. A
    buffer shared between clients counts for each of them. Regions in system
    memory (gtt, system0) are listed beside dedicated ones (vram, local0).
    """
    clients: dict[tuple, int] = {}
    units = {"": 1 / 1024, "KiB": 1, "MiB": 1024, "GiB": 1 << 20}
    for text in fdinfos:
        f = dict(re.findall(r"^(drm-\S+):\s*(.*?)\s*$", text, re.M))
        if "drm-client-id" not in f:
            continue
        device = f"{f.get('drm-driver', '')} {f.get('drm-pdev', '')}".strip()
        for key, value in f.items():
            got = re.fullmatch(r"(\d+)\s*(|KiB|MiB|GiB)", value)
            if key.startswith("drm-resident-") and got:
                clients[f"{device} {key[13:]}", f["drm-client-id"]] = int(int(got[1]) * units[got[2]])
    total: dict[str, int] = {}
    for (region, _), kib in sorted(clients.items()):
        total[region] = total.get(region, 0) + kib
    return total


def measure_gpu(r: Record) -> None:
    infos = (read(path) or "" for path in glob.iglob("/proc/[0-9]*/fdinfo/*"))
    r.put("gpu.session_kib", drm_memory(text for text in infos if "drm-client-id" in text) or None,
          "no DRM driver reports resident memory for this user's processes")
    # Asking nvidia-smi would wake a card that is powered down.
    states = {read(path) for path in glob.glob("/sys/bus/pci/drivers/nvidia/*/power/runtime_status")}
    used = sh("nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits").split() if "active" in states else []
    r.put("gpu.nvidia_used_kib", sum(int(mib) for mib in used) * 1024 if used and all(m.isdigit() for m in used) else None,
          "the NVIDIA GPU is powered down" if states and "active" not in states else "no NVIDIA driver reports it")


def shell_pid() -> int | None:
    got = sh("pgrep", "-o", "-u", str(os.getuid()), "-f", f"^[^ ]*quickshell -n -p {SHELL}").split()
    return int(got[0]) if got else None


def compositor_pid() -> int | None:
    got = sh("pgrep", "-o", "-u", str(os.getuid()), "-x", "Hyprland").split()
    return int(got[0]) if got else None


def switches(pid: int) -> tuple[int, str] | None:
    """Voluntary context switches: the main thread's, and `tid count` lines."""
    def count(path: str) -> str:
        got = re.search(r"^voluntary_ctxt_switches:\s*(\d+)", read(path) or "", re.M)
        return got[1] if got else ""
    main = count(f"/proc/{pid}/status")
    rows = "\n".join(f"{Path(t).name} {count(t + '/status')}" for t in glob.glob(f"/proc/{pid}/task/*"))
    return (int(main), rows) if main else None


def interrupts() -> int:
    return int(re.search(r"^intr (\d+)", Path("/proc/stat").read_text(), re.M)[1])


def battery_watts(root: Path = Path("/sys/class/power_supply")) -> float | None:
    """The draw now, or None unless a laptop battery is discharging."""
    total = None
    for supply in root.glob("*"):
        if read(supply / "type") != "Battery" or read(supply / "scope") == "Device" or read(supply / "status") != "Discharging":
            continue
        power, current, voltage = (read(supply / f"{name}_now") for name in ("power", "current", "voltage"))
        if power:
            watts = abs(int(power)) / 1e6
        elif current and voltage:
            watts = abs(int(current)) * int(voltage) / 1e12
        else:
            continue
        total = (total or 0) + watts
    return total


def sleep_drain(battery: dict) -> list[dict]:
    """Charge used per recorded sleep, where no charger was connected at
    either end. Dates are left out: the record may be shared."""
    out = []
    for s in battery.get("sleeps") or []:
        before, after = s["before"], s.get("after")
        if not after or before["external"] is not False or after["external"] is not False \
                or before["percent"] is None or after["percent"] is None:
            continue
        hours = (datetime.fromisoformat(after["time"]) - datetime.fromisoformat(before["time"])).total_seconds() / 3600
        if hours > 0.1:
            used = before["percent"] - after["percent"]
            out.append({"hours": round(hours, 2), "percent": used, "percent_per_hour": round(used / hours, 2)})
    return out


def measure_idle(r: Record) -> None:
    pid = shell_pid()
    minutes, irqs, watts = [], [], []

    def minute():
        before, irq = switches(pid) if pid else None, interrupts()
        time.sleep(60)
        after = switches(pid) if pid else None
        irqs.append(interrupts() - irq)
        draw = battery_watts()
        if draw is not None:
            watts.append(draw)
        total = thread_wakeups(before[1], after[1]) if before and after else None
        if total is None:
            return None
        minutes.append(after[0] - before[0])
        return minutes[-1], total
    main, threads = quietest_minute(minute)
    gone = "the shell is not running"
    r.put("idle.shell_main_wakeups_per_minute", main if main >= 0 else None, gone)
    r.put("idle.shell_all_threads_wakeups_per_minute", threads if main >= 0 else None, gone)
    r.put("idle.shell_main_minutes", minutes or None, gone)
    r.put("idle.interrupts_per_second", round(min(irqs) / 60, 1))
    # Taken after the quiet minutes, as in the install test: the sum over
    # every process of the user, so shared pages count once per process.
    # This script and ps itself are left out.
    rows = (line.split(None, 1) for line in sh("ps", "-u", str(os.getuid()), "-o", "pid=,rss=,comm=").splitlines())
    ps = session_processes("\n".join(rest for owner, rest in rows if int(owner) != os.getpid() and not rest.endswith(" ps")), 10000)
    r.put("idle.session_rss_kib", sum(kib for kib, _ in ps) or None, "ps gave no processes")
    r.put("idle.processes", [{"rss_kib": kib, "name": name} for kib, name in ps[:15]] or None, "ps gave no processes")
    rss = re.search(r"^VmRSS:\s*(\d+)", read(f"/proc/{pid}/status") or "", re.M)
    r.put("idle.shell_rss_kib", int(rss[1]) if rss else None, gone)
    r.put("battery.idle_watts", round(statistics.median(watts), 2) if watts else None, "no battery was discharging")
    try:
        battery = json.loads(sh("subcult", "battery", "--json"))
    except ValueError:
        battery = {}
    absent = "no laptop battery" if battery.get("present") is False else "subcult battery gave no reading"
    r.put("battery.health_percent", battery.get("health"), absent)
    r.put("battery.sleeps", sleep_drain(battery) or None,
          "no recorded sleep without a charger" if battery.get("present") else absent)
    measure_gpu(r)


# Memory pressure.

def page_block(size: int) -> bytes:
    """`size` bytes whose pages are half random, half zero: about 2:1 in zram."""
    half = random.Random(392).randbytes(2048)
    return (half + bytes(2048)) * (size // 4096)


def fill(size: int) -> mmap.mmap:
    memory, block = mmap.mmap(-1, size), page_block(MIB)
    for at in range(0, size - MIB + 1, MIB):
        memory[at:at + MIB] = block
    return memory


def fill_and_sweep(size: int) -> None:
    """The fixed load: fill `size` bytes, then write one byte to every page
    over and over. Offered first to the OOM killer."""
    Path("/proc/self/oom_score_adj").write_text("1000")
    size -= size % MIB
    memory = fill(size)
    print("ready", flush=True)
    value = 0
    while True:
        value = (value + 1) % 256
        for at in range(0, size, MIB):
            memory[at:at + MIB:4096] = bytes([value]) * (MIB // 4096)


def grow(limit: int) -> None:
    """The OOM load: processes of 256 MiB each, added until one is killed
    and systemd stops the unit. They score as an app of the session does."""
    print(f"adj {read('/proc/self/oom_score_adj')}", flush=True)
    for number in range(1, limit // CHUNK + 1):
        done, ready = os.pipe()
        if os.fork() == 0:
            kept = fill(CHUNK)  # noqa: F841 - held until the unit stops
            os.write(ready, b"1")
            while True:
                signal.pause()
        os.close(ready)
        os.read(done, 1)
        os.close(done)
        print(f"held {number}", flush=True)
    while True:
        signal.pause()


@contextlib.contextmanager
def load(*args: str):
    """Run this script as the load, in a user unit like an app's."""
    proc = subprocess.Popen(
        ["systemd-run", "--user", "--quiet", "--collect", "--pipe", "--wait", "--slice=app-graphical.slice",
         f"--unit={UNIT}", f"--property=RuntimeMaxSec={LOAD_LIMIT}", sys.executable, os.path.abspath(__file__), *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        yield proc
    finally:
        sh("systemctl", "--user", "stop", UNIT, timeout=90)
        proc.kill()
        proc.wait()


def probe_sleep() -> None:
    time.sleep(0.01)


def probe_spawn() -> None:
    subprocess.run(["true"], check=True, timeout=30)


def probe_compositor() -> None:
    """One round trip on Hyprland's command socket."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(30)
        s.connect(max(glob.glob(f"/run/user/{os.getuid()}/hypr/*/.socket.sock"), key=os.path.getmtime))
        s.sendall(b"version")
        if not s.recv(4096):
            raise OSError("no answer")


def probe_shell() -> None:
    """The shell's status over its IPC, with the client's start."""
    subprocess.run(["quickshell", "ipc", "--any-display", "-p", SHELL, "call", "subcult.shell", "status"],
                   check=True, timeout=30, capture_output=True)


PROBES = {"sleep_10ms": probe_sleep, "spawn": probe_spawn, "compositor": probe_compositor, "shell_ipc": probe_shell}


def latency_summary(samples: list[float]) -> dict | None:
    if not samples:
        return None
    ordered = sorted(samples)
    return {"samples": len(ordered), "median_ms": round(statistics.median(ordered), 1),
            "p95_ms": round(ordered[(len(ordered) * 95 + 99) // 100 - 1], 1), "max_ms": round(ordered[-1], 1)}


def probe_latency(r: Record, path: str, seconds: float, until=lambda: False) -> None:
    samples: dict[str, list[float]] = {name: [] for name in PROBES}
    failed = dict.fromkeys(PROBES, 0)
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        for name, probe in PROBES.items():
            started = time.monotonic()
            try:
                probe()
                samples[name].append((time.monotonic() - started) * 1000)
            except (OSError, ValueError, subprocess.SubprocessError):
                failed[name] += 1
        time.sleep(0.25)
    for name in PROBES:
        r.put(f"{path}.{name}", latency_summary(samples[name]), "no probe was answered")
        r.put(f"{path}.{name}_failed", failed[name])


def meminfo() -> dict[str, int]:
    return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)}


def oom_kills() -> int:
    return int(re.search(r"^oom_kill (\d+)", Path("/proc/vmstat").read_text(), re.M)[1])


def oom_victims(log: str) -> list[dict]:
    return [{"name": name, "oom_score_adj": int(adj)}
            for name, adj in re.findall(r"Killed process \d+ \((.*?)\) total-vm.*?oom_score_adj:(-?\d+)", log)]


def settings() -> dict[str, str | None]:
    return {name: read(path) for name, path in SETTINGS.items()}


def system_state() -> dict:
    failed = [line.split()[0] for scope in ("--system", "--user")
              for line in sh("systemctl", scope, "--failed", "--plain", "--no-legend").splitlines() if line.split()]
    memory = meminfo()
    return {"shell_pid": shell_pid(), "compositor_pid": compositor_pid(), "failed_units": failed, "settings": settings(),
            "load_unit": bool(sh("systemctl", "--user", "list-units", "--all", "--plain", "--no-legend", UNIT).strip()),
            "memory_available_kib": memory["MemAvailable"], "swap_used_kib": memory["SwapTotal"] - memory["SwapFree"]}


def restored(before: dict, after: dict) -> bool:
    """Same shell, compositor, settings and failed units, and no load left.
    Pages the load pushed to swap stay there until used, so the amounts are
    recorded but not judged."""
    same = ("shell_pid", "compositor_pid", "failed_units", "settings")
    return bool(before["shell_pid"] and before["compositor_pid"]) and not after["load_unit"] and all(before[k] == after[k] for k in same)


def stall_us() -> int | None:
    got = re.search(r"^full .*total=(\d+)", read("/proc/pressure/memory") or "", re.M)
    return int(got[1]) if got else None


def lines(proc: subprocess.Popen) -> list[str]:
    """The load's output so far, without waiting."""
    out = b""
    while select.select([proc.stdout], [], [], 0)[0]:
        chunk = os.read(proc.stdout.fileno(), 65536)
        if not chunk:
            break
        out += chunk
    return out.decode().splitlines()


def measure_pressure(r: Record) -> None:
    before, kills, size = system_state(), oom_kills(), meminfo()["MemTotal"] * 1024
    r.put("pressure.load_mib", size // MIB)
    probe_latency(r, "pressure.before", 30)
    started = time.monotonic()
    with load("--fill", str(size)) as proc:
        ready = bool(select.select([proc.stdout], [], [], 120)[0]) and lines(proc) == ["ready"]
        r.put("pressure.fill_seconds", round(time.monotonic() - started, 1) if ready else None, "the load did not fill within 120 s")
        stalled, at = stall_us(), time.monotonic()
        probe_latency(r, "pressure.during", 60)
        end = stall_us()
        r.put("pressure.all_stalled_percent",
              round((end - stalled) / (time.monotonic() - at) / 1e4, 1) if None not in (stalled, end) else None, "no pressure accounting")
        memory = meminfo()
        r.put("pressure.swap_used_kib", memory["SwapTotal"] - memory["SwapFree"])
        r.put("pressure.load_survived", proc.poll() is None)
    r.put("pressure.oom_kills", oom_kills() - kills)
    time.sleep(10)
    probe_latency(r, "pressure.after", 30)
    after = system_state()
    r.put("pressure.restoration", {"before": before, "after": after, "restored": restored(before, after)})


def measure_oom(r: Record) -> None:
    before, kills, memory = system_state(), oom_kills(), meminfo()
    since, started, held, killed_at = time.time(), time.monotonic(), 0, None
    with load("--grow", str(2 * 1024 * (memory["MemTotal"] + memory["SwapTotal"]))) as proc:
        def ended() -> bool:
            nonlocal held, killed_at
            for word, value in (line.split() for line in lines(proc)):
                if word == "adj":
                    r.put("oom.load_oom_score_adj", int(value))
                else:
                    held = int(value)
            if killed_at is None and oom_kills() > kills:
                killed_at = time.monotonic()
            return proc.poll() is not None
        probe_latency(r, "oom.during", LOAD_LIMIT, ended)
        ended()
    r.put("oom.held_mib", held * CHUNK // MIB)
    r.put("oom.seconds_to_first_kill", round(killed_at - started, 1) if killed_at else None, "the kernel killed nothing")
    time.sleep(10)
    probe_latency(r, "oom.after", 30)
    # Read late: right after a kill the journal does not have it all yet.
    count = oom_kills() - kills
    r.put("oom.kills", count)
    names = oom_victims(sh("journalctl", "-k", "-o", "cat", f"--since=@{int(since)}"))
    r.put("oom.killed", names if names or not count else None, "this user cannot read the kernel log")
    after = system_state()
    r.put("oom.restoration", {"before": before, "after": after, "restored": restored(before, after)})


# The record and its summary.

def measure_system(r: Record) -> None:
    r.put("taken_at", datetime.now().astimezone().isoformat(timespec="seconds"))
    for name in ("sys_vendor", "product_name"):
        r.put(f"machine.{name}", read(f"/sys/class/dmi/id/{name}"), "not readable")
    cpu = re.search(r"^model name\s*:\s*(.*)", read("/proc/cpuinfo") or "", re.M)
    r.put("machine.cpu", cpu[1] if cpu else None, "not in /proc/cpuinfo")
    r.put("machine.cpus", os.cpu_count())
    memory = meminfo()
    r.put("machine.memory_kib", memory["MemTotal"])
    r.put("machine.swap_kib", memory["SwapTotal"])
    # It exits 1 on real hardware, where sh() gives "".
    r.put("machine.virtual", sh("systemd-detect-virt").strip() or "none")
    r.put("build.subarchy", (sh("pacman", "-Q", "subarchy").split() or [None])[-1], "the subarchy package is not installed")
    r.put("build.kernel", os.uname().release)
    r.put("load_average", os.getloadavg()[0])
    r.put("settings", settings())


def numbers(value, path: str = "") -> dict[str, float]:
    """Every measured number of a record by its dotted path; lists and
    process ids are left out."""
    if isinstance(value, dict):
        return {k: v for name, item in value.items() for k, v in numbers(item, f"{path}.{name}" if path else name).items()}
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return {path: value} if number and path != "schema" and not path.endswith("_pid") else {}


def summary(records: list[dict]) -> str:
    rows = [numbers(r) for r in records]
    missing = [(path, reason) for r in records for path, reason in r["unmeasured"].items()]
    out = ["| Value | Runs | Median | Least | Most |", "|---|---|---|---|---|"]
    for path in dict.fromkeys(p for row in rows for p in row):
        got = [row[path] for row in rows if path in row]
        shown = " | ".join(f"{round(value, 1):,.10g}" for value in (statistics.median(got), min(got), max(got)))
        out.append(f"| {path} | {len(got)} | {shown} |")
    out += [f"| {path} | unmeasured in {missing.count((path, reason))} | {reason} | | |" for path, reason in dict.fromkeys(missing)]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="the record to write")
    ap.add_argument("--pressure", action="store_true", help="measure latency with memory overfull")
    ap.add_argument("--oom", action="store_true", help="run the machine out of memory; this can end the session")
    ap.add_argument("--summary", nargs="+", type=Path, metavar="FILE", help="print a table over several records")
    ap.add_argument("--fill", type=int, help=argparse.SUPPRESS)
    ap.add_argument("--grow", type=int, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.summary:
        print(summary([json.loads(path.read_text()) for path in args.summary]))
        return 0
    if args.fill:
        fill_and_sweep(args.fill)
    if args.grow:
        grow(args.grow)
    if not args.out or os.getuid() == 0:
        ap.error("--out is needed, and the desktop user, not root")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    r = Record()
    steps = [measure_system, measure_boot, measure_idle]
    steps += [measure_pressure] if args.pressure else []
    steps += [measure_oom] if args.oom else []
    for step in steps:
        print(f"measure: {step.__name__[8:]}", file=sys.stderr, flush=True)
        step(r)
        # After every step, so a session that ends keeps what came before.
        args.out.write_text(json.dumps(r.data, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
