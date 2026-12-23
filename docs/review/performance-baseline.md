---
title: "Performance baseline"
type: review
status: active
review: pending
created: 2026-12-19
updated: 2026-12-19
tags: [review, performance, power, memory]
aliases: [Startup and memory baseline, Laptop measurement steps]
---

# Performance baseline

Issue #392, the virtual machine half. Measured on 2026-12-19 in an 8 GiB
guest on the development host. No setting or budget was changed. The laptop half still
needs [[#Laptop steps|a run by the owner]].

## Result

- **Running out of memory usually ends the session.** In five of five runs
  the kernel killed Quickshell first, while 34 processes of 256 MiB each
  held the memory. In four of the five it then killed Hyprland, which ends
  the session and loses whatever is open.
- **Memory overfull but not exhausted is usable.** The compositor's median
  answer stayed at 0.3 ms. The shell's doubled to 36 ms, with a worst case
  of 1.9 s. Everything was back to normal 10 seconds after the load stopped.
- **The boot loader phase is the longest part of the start**: 17 s of the
  26 s before the desktop's services are up. A VM may exaggerate this.
- **Idle cost is within budget.** Memory has 4.7% left before the limit
  that fails CI (#289).

## Machine and method

| | |
|---|---|
| Guest | QEMU Q35 with KVM, 4 CPUs, 8 GiB RAM, 3.8 GiB zram, no GPU or battery |
| Host | The development host, Ryzen 9 9900X; container limited to 4 CPUs and 10 GiB |
| Build | `subarchy` 0.0.0-708: `main` at `cd43955` plus the measuring scripts |
| Kernel | 7.3.4-zen2-2-zen |
| Host load | 3.5 to 8.4 on 24 threads; no ISO build or CI job during the run |

One installation, then five pairs of cold starts. The disk bypassed the
host's page cache. The first start of a pair was left idle for three
minutes. The second did the same, then ran both memory tests. The session
started by automatic login.

## Startup, shutdown and idle

Ten cold starts.

| Value | Median | Least | Most |
|---|---|---|---|
| Firmware | 0.77 s | 0.75 s | 0.79 s |
| Boot loader, including its 3 s menu | 17.0 s | 15.0 s | 19.4 s |
| Kernel | 0.71 s | 0.65 s | 0.79 s |
| Initrd, including the passphrase | 3.5 s | 3.0 s | 3.8 s |
| Services until startup finished | 3.7 s | 3.5 s | 4.8 s |
| Compositor start to shell start | 0.80 s | 0.80 s | 0.82 s |
| Shutdown, from the command to power off | 2.7 s | 2.5 s | 2.9 s |
| Session memory (sum of resident sizes) | 960,744 KiB | 954,848 | 972,156 |
| Shell memory | 434,024 KiB | 427,904 | 441,264 |
| Shell main-thread wake-ups, quietest minute of three | 12 | 10 | 13 |
| Shell wake-ups over all threads, same minute | 34 | 31 | 36 |
| Interrupts per second, whole system | 101 | 93 | 109 |

The first idle minute after a start had 13 to 19 main-thread wake-ups. The
CI limits were 1,008,053 KiB and 15 wake-ups on that day; the memory limit
is 1,056,000 KiB since 2026-12-21 ([[0054-lightweight-battery-first|ADR 0054]]).

## Memory pressure

Five runs each. Answers are round trips, probed two to four times a second.

**Overfull.** One process fills as much memory as the machine has (7,843 MiB
here) with data that compresses about 2:1, then rewrites every page for 60 s.
About 2.0 GiB went to zram. All tasks were stalled on memory 51% of the time
(51 to 53%). Nothing was killed.

| Answer | Before, median | During, median | During, 95th percentile | During, worst | After, median |
|---|---|---|---|---|---|
| Compositor | 0.3 ms | 0.3 ms (0.3–0.4) | 0.5 ms (0.4–0.6) | 130 ms (42–500) | 0.3 ms |
| Shell | 17 ms | 36 ms (29–43) | 223 ms (170–247) | 767 ms (396–1,876) | 17 ms |
| Starting a program | 1.6 ms | 2.9 ms (1.7–3.4) | 8.1 ms (7.9–15.8) | 33 ms (20–166) | 1.6 ms |

Each cell is the median of the five runs, with the least and most in brackets.

**Exhausted.** Processes of 256 MiB each are added until the kernel kills
something.

| Value | Median | Least | Most |
|---|---|---|---|
| Held at the first kill | 8,704 MiB | 8,704 | 8,704 |
| Time to the first kill | 21 s | 14 s | 23 s |
| Worst shell answer during the run | 6.7 s | 1.2 s | 7.9 s |
| Processes killed | 2 | 2 | 3 |

Every process of the session has the same OOM score adjustment, 200, and
apps inherit it from the shell or compositor that starts them. The kernel
therefore picks the largest process. Quickshell (about 430 MB) and Hyprland
(about 220 MB) are larger than many app processes. A single app larger than
Quickshell would go first; that case was not measured.

## Restoration

- After the overfull test the shell and compositor had the same process ids,
  and settings and failed units were unchanged, in five of five runs. About
  550 MiB stayed in zram until needed, which is normal.
- After the exhausted test the session was gone in four of five runs. In the
  fifth, systemd restarted the shell. Settings were unchanged every time.
- The shell and session started normally on every later cold start. An extra
  start after the last run had no failed units.
- All starts used a throwaway overlay. The installed disk's SHA-256 was the
  same before and after. The container, disks and state on the development host were then
  removed.

## A busier host

An earlier set of ten starts shared the host with an ISO job for most of the
time (load 4 to 12). Startup and idle medians agreed within 5%. Shutdown
took 3.0 s instead of 2.7 s. Under load, starting a program had a median of
1.7 ms instead of 2.9 ms, and worst-case latencies differed widely. The shell went first and the session
ended in five of five runs. In both sets the boot loader phase got shorter
from run to run; the cause was not found.

## Not measured

- **Battery health, idle draw and sleep drain:** the guest has no battery.
- **GPU memory:** the guest's driver does not report it.
- **Any real hardware**, including firmware and disk speed.
- **Time at the login screen:** the session started by automatic login.
- **The last part of shutdown, inside the guest.** The record's own value
  (1.2 s) ends when the journal stops. The table uses the host's clock.
- **Any changed setting.** This is the baseline only.

## Candidates to compare later

One at a time, against these numbers. None is proposed here.

1. OOM protection for the compositor and shell, or a higher score for apps.
2. A userspace OOM killer such as `systemd-oomd`.
3. `vm.swappiness` above 60, as swap is in memory. `vm.page-cluster` is
   already 0.
4. `lru_gen.min_ttl_ms` above 0, which protects recent pages from thrashing.
5. The zram size, now half of RAM.
6. The boot loader phase: the 3 s menu and the time to load and check the
   46 MB kernel image.

## Laptop steps

For the Linux workstation or another installed laptop. Takes about 30 minutes plus one
night. It sends nothing, installs nothing and changes no setting. A record
holds the laptop's model but no host name, user name or serial number.

1. Get the script: `git clone https://github.com/subculture-collective/subarchy`,
   or `git pull` in a checkout, then `cd subarchy`.
2. For sleep drain, unplug the charger, close the lid for the night, and open
   it in the morning before plugging in. `subcult battery` then lists the sleep.
3. Shut down. Start the laptop **without the charger** and log in.
4. Open one terminal in the checkout and close everything else. Wait a
   minute, then run this and leave the laptop alone for about 6 minutes:

   ```bash
   python3 tools/iso/measure.py --out ~/measure-1.json --pressure
   ```

   The screen may stutter for about a minute. The load is the first thing
   the kernel would kill, and it stops by itself within 5 minutes.
5. Repeat steps 3 and 4 twice, with `measure-2.json` and `measure-3.json`.
6. Print the table and paste it on #392:

   ```bash
   python3 tools/iso/measure.py --summary ~/measure-*.json
   ```

7. Check that this prints `"restored": true` three times:

   ```bash
   grep -h '"restored"' ~/measure-*.json
   ```

**Optional, and it will probably end the session:** with all work saved,
`--oom` in place of `--pressure` runs the laptop out of memory on purpose.
With a lot of RAM it can stay unresponsive for minutes. If the session ends,
log in again; a restart clears the rest.

The initrd time includes typing the passphrase, so compare the other phases
between runs. A powered-down NVIDIA card is recorded as unmeasured, because
asking it would wake it.

To repeat the guest measurement, see "Build and test" in `iso/README.md`.

Related: [[omarchy-461-assessment]] · [[0054-lightweight-battery-first|ADR 0054]] · [[0014-swap-hibernation|ADR 0014]] · [[review-index|Review]]
