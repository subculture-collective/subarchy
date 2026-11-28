"""QEMU helpers shared by the ISO boot test and the install test.

Runs a UEFI (OVMF) q35 guest headless with its serial console on stdio and
drives that console with expect-style reads.
"""

from __future__ import annotations

import os
import re
import selectors
import subprocess
import time
from pathlib import Path

# Secure Boot capable firmware; with the stock VARS template it starts in
# setup mode (no keys), so unsigned media boot until keys are enrolled.
OVMF_CODE = Path("/usr/share/edk2/x64/OVMF_CODE.secboot.4m.fd")
OVMF_VARS = Path("/usr/share/edk2/x64/OVMF_VARS.4m.fd")
PROMPT = re.compile(rb"SUBARCHY-READY> ")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][0-9A-B]|\r")

def kernel_release(package_version: str) -> str:
    """The `uname -r` of an Arch linux-zen package version.

    The PKGBUILD takes the upstream tag `7.3.4-zen2` as pkgver `7.3.4.zen2`
    and builds the release `<tag>-<pkgrel>-zen`: 7.3.4.zen2-2 is
    7.3.4-zen2-2-zen. A series' first release has no patch level in the
    tag, but the kernel always prints one: 6.18.zen1-1 is 6.18.0-zen1-1-zen.
    """
    m = re.fullmatch(r"(?:\d+:)?(\d+\.\d+)(\.\d+)?\.(zen\d+)-(\d+)", package_version.strip())
    if not m:
        raise ValueError(f"not a linux-zen package version: {package_version!r}")
    return f"{m[1]}{m[2] or '.0'}-{m[3]}-{m[4]}-zen"


# Units that may be failed on a booted image without failing the test. Each
# entry needs a reason. Empty on 2026-11-20: the five green main runs of
# 2026-11-16 (iso.yml, boot and install) all reported `running`, with no
# failed unit listed.
ALLOWED_FAILED_UNITS: dict[str, str] = {}


def failed_units(listing: str) -> list[str]:
    """Unit names from `systemctl --failed --no-legend --plain | awk '{print $1}'`."""
    return listing.split()


def system_state_ok(state: str, failed_listing: str, allowed: dict[str, str] | None = None) -> bool:
    """`running` passes. `degraded` passes only when every failed unit is allowlisted."""
    allowed = ALLOWED_FAILED_UNITS if allowed is None else allowed
    if state == "running":
        return True
    if state == "degraded":
        failed = failed_units(failed_listing)
        return bool(failed) and all(u in allowed for u in failed)
    return False


NOTICE_COLUMNS = ("package", "licence", "notices", "source", "status", "accepted", "note")


def notice_paths(row: dict[str, str]) -> list[str]:
    """The installed notice paths a matrix row expects; none for a gap (`-`)."""
    return [] if row["notices"] == "-" else row["notices"].split()


def load_notice_matrix(text: str) -> list[dict[str, str]]:
    """Rows of packaging/notice-matrix.tsv: one per shipped package.

    `notices` holds the installed paths the package must own, separated by
    spaces; `-` only for a row whose status is `gap` or `debug` (makepkg's
    split debug symbols of another row's package, which install no notices).
    """
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    if not lines or tuple(lines[0].split("\t")) != NOTICE_COLUMNS:
        raise ValueError(f"notice matrix header must be: {' '.join(NOTICE_COLUMNS)}")
    rows = []
    for n, line in enumerate(lines[1:], 2):
        cells = line.split("\t")
        if len(cells) != len(NOTICE_COLUMNS):
            raise ValueError(f"notice matrix row {n}: {len(cells)} columns, want {len(NOTICE_COLUMNS)}")
        row = dict(zip(NOTICE_COLUMNS, cells))
        if row["status"] not in ("present", "gap", "debug"):
            raise ValueError(f"notice matrix row {n} ({row['package']}): status must be present, gap or debug")
        paths = notice_paths(row)
        if bool(paths) != (row["status"] == "present"):
            raise ValueError(f"notice matrix row {n} ({row['package']}): paths and status disagree")
        if not all(p.startswith("/usr/share/") for p in paths):
            raise ValueError(f"notice matrix row {n} ({row['package']}): notice paths must be absolute under /usr/share")
        rows.append(row)
    names = [r["package"] for r in rows]
    if len(set(names)) != len(names):
        raise ValueError("notice matrix names a package twice")
    return rows


def install_list_packages(root: Path) -> set[str]:
    """Package names in install/packages/*.txt: what a new system installs."""
    names = set()
    for path in sorted((root / "install/packages").glob("*.txt")):
        for line in path.read_text().splitlines():
            name = line.split("#", 1)[0].strip()
            if name:
                names.add(name)
    return names


def notice_commands(rows: list[dict[str, str]], installed: set[str], batch: int = 6) -> list[str]:
    """Guest commands that check the notice paths of the matrix rows in `installed`.

    A tty line is at most 4096 bytes, so the paths go in batches. Per path
    the guest prints `NOTICE_OK pkg path` when the file is non-empty and
    pacman says that package owns it, else `NOTICE_MISSING pkg path`; a
    package pacman does not know prints `NOTICE_NOPKG pkg`.
    """
    import shlex

    pairs = [(r["package"], p) for r in rows if r["package"] in installed for p in notice_paths(r)]
    commands = []
    for i in range(0, len(pairs), batch):
        chunk = pairs[i:i + batch]
        parts = []
        for pkg in dict.fromkeys(p for p, _ in chunk):
            parts.append(f"pacman -Q {shlex.quote(pkg)} >/dev/null 2>&1 || echo NOTICE_NOPKG {shlex.quote(pkg)}")
        for pkg, path in chunk:
            q, f = shlex.quote(pkg), shlex.quote(path)
            parts.append(f"if [ -s {f} ] && [ \"$(pacman -Qqo {f} 2>/dev/null)\" = {q} ];"
                         f" then echo NOTICE_OK {q} {f}; else echo NOTICE_MISSING {q} {f}; fi")
        commands.append("; ".join(parts))
    return commands


def notice_failures(rows: list[dict[str, str]], installed: set[str], output: str) -> list[str]:
    """Why the guest's notice output falls short of the matrix: one message per problem."""
    seen: dict[tuple[str, str], str] = {}
    nopkg = set()
    for line in output.splitlines():
        words = line.split()
        if len(words) == 3 and words[0] in ("NOTICE_OK", "NOTICE_MISSING"):
            seen[(words[1], words[2])] = words[0]
        elif len(words) == 2 and words[0] == "NOTICE_NOPKG":
            nopkg.add(words[1])
    problems = []
    for r in rows:
        if r["package"] not in installed:
            continue
        if r["package"] in nopkg:
            problems.append(f"{r['package']} is not installed, but the install lists name it")
            continue
        for path in notice_paths(r):
            if (r["package"], path) not in seen:
                problems.append(f"{r['package']}: no answer from the guest for {path}")
            elif seen[(r["package"], path)] != "NOTICE_OK":
                problems.append(f"{r['package']}: notice {path} is missing, empty or not owned by the package")
    return problems


def screendump(qmp_socket: Path, out: Path, timeout: float = 10) -> None:
    """Save the guest display as a PNG through QEMU's QMP socket."""
    import json
    import socket

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(str(qmp_socket))
        f = s.makefile("rw")
        f.readline()  # greeting
        for cmd in (
            {"execute": "qmp_capabilities"},
            {"execute": "screendump", "arguments": {"filename": str(out), "format": "png"}},
        ):
            f.write(json.dumps(cmd) + "\n")
            f.flush()
            while True:
                reply = json.loads(f.readline())
                if "return" in reply:
                    break
                if "error" in reply:
                    raise RuntimeError(f"QMP {cmd['execute']}: {reply['error']}")


_QCODES = {"-": "minus", "/": "slash", " ": "spc", ".": "dot", ",": "comma", "=": "equal", "\n": "ret"}


def send_keys(qmp_socket: Path, *keys: str, timeout: float = 10) -> None:
    """Press keys on the guest's keyboard through QMP. A key is a QEMU key
    name ("ret", "esc", "down") or a combination joined by "+"."""
    import json
    import socket

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(str(qmp_socket))
        f = s.makefile("rw")
        f.readline()  # greeting
        cmds = [{"execute": "qmp_capabilities"}]
        for key in keys:
            codes = [{"type": "qcode", "data": k} for k in key.split("+")]
            cmds.append({"execute": "send-key", "arguments": {"keys": codes, "hold-time": 40}})
        for cmd in cmds:
            f.write(json.dumps(cmd) + "\n")
            f.flush()
            while True:
                reply = json.loads(f.readline())
                if "return" in reply:
                    break
                if "error" in reply:
                    raise RuntimeError(f"QMP {cmd['execute']}: {reply['error']}")
            time.sleep(0.08)  # one key at a time: QEMU drops keys sent while one is held


def type_text(qmp_socket: Path, text: str) -> None:
    """Type text on the guest's keyboard (US layout)."""
    keys = []
    for ch in text:
        if ch in _QCODES:
            keys.append(_QCODES[ch])
        elif ch == "_":
            keys.append("shift+minus")
        elif ch.isupper():
            keys.append("shift+" + ch.lower())
        elif ch.isalnum():
            keys.append(ch)
        else:
            raise ValueError(f"no key for {ch!r}")
    send_keys(qmp_socket, *keys)


def distinct_colours(png: Path) -> int:
    """Number of distinct colours in an image (ImageMagick); 1 means blank."""
    out = subprocess.run(["magick", "identify", "-format", "%k", str(png)], capture_output=True, text=True, check=True)
    return int(out.stdout.strip())


def colours_in(png: Path, rows: int) -> set[str]:
    """Colours present in the top `rows` rows of an image, as RRGGBB."""
    out = subprocess.run(
        ["magick", str(png), "-crop", f"x{rows}+0+0", "+repage", "-format", "%c", "histogram:info:-"],
        capture_output=True, text=True, check=True)
    return {m.upper() for m in re.findall(r"#([0-9A-Fa-f]{6})", out.stdout)}


def has_colour(png: Path, colour: str) -> bool:
    """Whether any pixel of an image has this RRGGBB colour."""
    out = subprocess.run(["magick", str(png), "-format", "%c", "histogram:info:-"],
                         capture_output=True, text=True, check=True)
    return colour.upper() in {m.upper() for m in re.findall(r"#([0-9A-Fa-f]{6})", out.stdout)}


def qemu_command(vars_file: Path, *extra: str, memory: str = "4096", network: bool = True) -> list[str]:
    """Base QEMU command line: q35, OVMF, serial on stdio, user networking (or none)."""
    cmd = [
        "qemu-system-x86_64", "-machine", "q35,smm=on", "-m", memory, "-smp", "4",
        "-global", "driver=cfi.pflash01,property=secure,value=on",
        "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE}",
        "-drive", f"if=pflash,format=raw,file={vars_file}",
        "-display", "none", "-serial", "stdio", "-monitor", "none",
        "-nic", "user,model=virtio-net-pci" if network else "none",
        *extra,
    ]
    if os.access("/dev/kvm", os.R_OK | os.W_OK):
        cmd[1:1] = ["-enable-kvm", "-cpu", "host"]
    return cmd


class Serial:
    """Reads QEMU's serial console from its stdout and writes to its stdin."""

    def __init__(self, proc: subprocess.Popen, log):
        self.proc = proc
        self.log = log
        self.buf = b""
        self.sel = selectors.DefaultSelector()
        self.sel.register(proc.stdout, selectors.EVENT_READ)
        os.set_blocking(proc.stdout.fileno(), False)

    def expect(self, pattern: re.Pattern, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        while True:
            m = pattern.search(self.buf)
            if m:
                out, self.buf = self.buf[: m.end()], self.buf[m.end():]
                return out
            left = deadline - time.monotonic()
            if left <= 0 or self.proc.poll() is not None:
                raise TimeoutError(f"waiting for {pattern.pattern!r}")
            for _ in self.sel.select(min(left, 1.0)):
                chunk = self.proc.stdout.read(65536) or b""
                self.buf += chunk
                self.log.write(chunk)
                self.log.flush()

    def send(self, text: str) -> None:
        self.proc.stdin.write(text.encode())
        self.proc.stdin.flush()

    def run(self, command: str, timeout: float = 30) -> str:
        """Run a command at the claimed prompt and return its output.

        Each command ends with a numbered marker, so a stray prompt left
        over from an earlier retry cannot shift output to the next command.
        The quoted halves keep the echoed command from matching the marker.
        """
        self.seq = getattr(self, "seq", 0) + 1
        end = f"__END_{self.seq}__"
        self.buf = b""
        self.send(f"{command}; printf '%s\\n' '__E''ND_{self.seq}__'\n")
        out = ANSI.sub("", self.expect(re.compile(end.encode()), timeout).decode(errors="replace"))
        lines = out.splitlines()
        # The tty can echo the command twice (type-ahead, then at the prompt);
        # output starts after the last echo.
        echoes = [i for i, line in enumerate(lines) if f"'__E''ND_{self.seq}__'" in line]
        start = echoes[-1] + 1 if echoes else 0
        return "\n".join(lines[start:-1])

    def settle(self, quiet: float, timeout: float) -> None:
        """Read until the guest has printed nothing for `quiet` seconds."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.sel.select(quiet):
            chunk = self.proc.stdout.read(65536) or b""
            self.buf += chunk
            self.log.write(chunk)
            self.log.flush()

    def claim_prompt(self, timeout: float, attempt: float = 5) -> None:
        """Replace the login shell with a plain bash, retrying until its prompt shows.

        zsh prompts (grml on the ISO) redraw themselves, so the tests run
        bash. The quoted halves keep the echoed command from matching PROMPT.
        """
        deadline = time.monotonic() + timeout
        # A shell that is still starting loses what is typed at it, so wait
        # for the login's output to stop first.
        self.settle(min(1.0, attempt), min(15.0, timeout))
        first = True
        while time.monotonic() < deadline:
            # The front of the line can still be lost. What is left may end
            # inside a quote, and zsh then holds every later line as its
            # continuation; Ctrl-C abandons that. Not on the first try,
            # where it could still reach the login prompt.
            if not first:
                self.send("\x03")
            first = False
            self.send("exec env TERM=dumb PS1='SUBARCHY''-READY> ' bash --norc --noprofile -i\n")
            try:
                self.expect(PROMPT, attempt)
                # A serial console is 80 columns; tools like findmnt truncate
                # to fit. Set at the claimed prompt, where nothing is lost.
                self.buf = b""
                self.send("stty cols 1000\n")
                self.expect(PROMPT, attempt)
                self.buf = b""
                return
            except TimeoutError:
                continue
        raise TimeoutError("shell prompt")

    def tail(self, n: int = 2000) -> str:
        return ANSI.sub("", self.buf[-n:].decode(errors="replace"))
