#!/usr/bin/env python3
"""The parts of tools/iso/measure.py that read a system, against samples."""

import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ISO = Path(__file__).parents[1] / "iso"
sys.path.insert(0, str(ISO))
import measure


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


class RecordTest(unittest.TestCase):
    def test_a_missing_value_is_null_with_a_reason_and_never_zero(self):
        r = measure.Record()
        r.put("gpu.vram_kib", None, "no driver reports it")
        r.put("idle.wakeups", 0, "unread")
        self.assertIsNone(r.data["gpu"]["vram_kib"])
        self.assertEqual(r.data["idle"]["wakeups"], 0)
        self.assertEqual(r.data["unmeasured"], {"gpu.vram_kib": "no driver reports it"})

    def test_a_later_value_clears_the_reason(self):
        r = measure.Record()
        r.put("oom.kills", None, "did not finish")
        r.put("oom.kills", 1, "did not finish")
        self.assertEqual(r.data["unmeasured"], {})


class Boot(unittest.TestCase):
    SHOW = ("FirmwareTimestampMonotonic=9000000\nLoaderTimestampMonotonic=4000000\n"
            "InitRDTimestampMonotonic=1500000\nUserspaceTimestampMonotonic=8500000\nFinishTimestampMonotonic=20500000\n")

    def test_phases(self):
        self.assertEqual(measure.boot_phases(self.SHOW), {
            "firmware_ms": 5000, "loader_ms": 4000, "kernel_ms": 1500, "initrd_ms": 7000, "userspace_ms": 12000})

    def test_a_timestamp_of_zero_means_not_recorded(self):
        got = measure.boot_phases("FirmwareTimestampMonotonic=0\nLoaderTimestampMonotonic=0\n"
                                  "InitRDTimestampMonotonic=1500000\nUserspaceTimestampMonotonic=8500000\nFinishTimestampMonotonic=0\n")
        self.assertEqual(got, {"firmware_ms": None, "loader_ms": None, "kernel_ms": 1500, "initrd_ms": 7000, "userspace_ms": None})

    def test_shutdown_is_from_the_request_to_the_last_journal_entry(self):
        a, b = ('{"__MONOTONIC_TIMESTAMP":"%d"}\n' % t for t in (5_000_000, 7_250_000))
        self.assertEqual(measure.journal_span_ms(a, b), 2250)
        self.assertIsNone(measure.journal_span_ms("", b))
        self.assertIsNone(measure.journal_span_ms(a, "-- No entries --"))


class Graphics(unittest.TestCase):
    def test_each_client_counts_once_per_region(self):
        one = "pos:\t0\ndrm-driver:\tamdgpu\ndrm-pdev:\t0000:01:00.0\ndrm-client-id:\t7\ndrm-resident-vram:\t2 MiB\ndrm-resident-gtt:\t512 KiB\n"
        other = one.replace("id:\t7", "id:\t8")
        self.assertEqual(measure.drm_memory([one, one, other, "pos:\t0\n"]),
                         {"amdgpu 0000:01:00.0 gtt": 1024, "amdgpu 0000:01:00.0 vram": 4096})

    def test_a_driver_that_reports_no_memory_is_not_zero(self):
        self.assertEqual(measure.drm_memory(["drm-driver:\tvirtio_gpu\ndrm-client-id:\t7\n"]), {})


class Battery(unittest.TestCase):
    def test_sleep_drain_needs_both_readings_without_a_charger(self):
        def sleep(before, after, external=False, hours=4):
            return {"before": {"time": "2026-12-01T20:00:00.5-06:00", "percent": before, "external": False},
                    "after": {"time": f"2026-12-02T0{hours + 2}:00:00.123456789Z", "percent": after, "external": external}}
        self.assertEqual(measure.sleep_drain({"sleeps": [
            sleep(80, 78), sleep(80, 90, external=True), sleep(80, None), sleep(80, 80, hours=0),
            {"before": {"time": "2026-12-01T20:00:00Z", "percent": 5, "external": False}, "after": None}]}),
            [{"hours": 4.0, "percent": 2, "percent_per_hour": 0.5}])

    def test_draw_is_read_only_while_discharging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(measure.battery_watts(root))
            write(root, {"BAT0/type": "Battery\n", "BAT0/status": "Discharging\n", "BAT0/power_now": "6500000\n",
                         "mouse/type": "Battery\n", "mouse/scope": "Device\n", "mouse/status": "Discharging\n", "mouse/power_now": "9\n"})
            self.assertEqual(measure.battery_watts(root), 6.5)
            (root / "BAT0/power_now").unlink()
            write(root, {"BAT0/current_now": "500000\n", "BAT0/voltage_now": "12000000\n"})
            self.assertEqual(measure.battery_watts(root), 6.0)
            write(root, {"BAT0/status": "Charging\n"})
            self.assertIsNone(measure.battery_watts(root))


class Pressure(unittest.TestCase):
    def test_latency_summary(self):
        got = measure.latency_summary([1.0] * 18 + [5.0, 30.0])
        self.assertEqual(got, {"samples": 20, "median_ms": 1.0, "p95_ms": 5.0, "max_ms": 30.0})
        self.assertIsNone(measure.latency_summary([]))

    def test_oom_victims(self):
        line = "Out of memory: Killed process 812 (Web Content) total-vm:1kB, anon-rss:2kB, UID:1000 pgtables:3kB oom_score_adj:200"
        self.assertEqual(measure.oom_victims(f"noise\n{line}\n"), [{"name": "Web Content", "oom_score_adj": 200}])

    def test_the_load_is_stopped_when_the_measurement_fails(self):
        calls = []
        with patch.object(measure, "sh", side_effect=lambda *a, **k: calls.append(a) or ""), \
             patch.object(measure.subprocess, "Popen"):
            with self.assertRaises(KeyboardInterrupt):
                with measure.load("--fill", "1"):
                    raise KeyboardInterrupt
        self.assertEqual(calls[-1], ("systemctl", "--user", "stop", measure.UNIT))

    def test_the_fixed_load_fills_memory_and_keeps_running(self):
        p = subprocess.Popen([sys.executable, ISO / "measure.py", "--fill", str((8 << 20) + 12288)], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline(), "ready\n")
            time.sleep(0.2)
            self.assertIsNone(p.poll())
        finally:
            p.send_signal(signal.SIGTERM)
            p.communicate()

    def test_restored_compares_processes_settings_and_units(self):
        state = {"shell_pid": 5, "compositor_pid": 4, "failed_units": [], "settings": {"vm.swappiness": "60"}, "load_unit": False,
                 "memory_available_kib": 100, "swap_used_kib": 0}
        self.assertTrue(measure.restored(state, state | {"memory_available_kib": 90, "swap_used_kib": 7}))
        for change in ({"shell_pid": 9}, {"compositor_pid": None}, {"failed_units": ["a.service"]}, {"load_unit": True}):
            self.assertFalse(measure.restored(state, state | change), change)
        self.assertFalse(measure.restored(state | {"shell_pid": None}, state | {"shell_pid": None}))


class Summary(unittest.TestCase):
    def test_spread_over_runs_with_what_is_missing(self):
        a = {"schema": 1, "kib": 7900000, "shell_pid": 5, "boot": {"userspace_ms": 10, "firmware_ms": None}, "ok": True, "unmeasured": {"boot.firmware_ms": "not recorded"}}
        b = {"boot": {"userspace_ms": 30, "firmware_ms": None}, "ok": True, "unmeasured": {"boot.firmware_ms": "not recorded"}}
        out = measure.summary([a, b])
        self.assertIn("| boot.userspace_ms | 2 | 20 | 10 | 30 |", out)
        self.assertIn("| boot.firmware_ms | unmeasured in 2 | not recorded | | |", out)
        self.assertIn("| kib | 1 | 7,900,000 | 7,900,000 | 7,900,000 |", out)
        for left_out in ("ok", "schema", "shell_pid"):
            self.assertNotIn(f"| {left_out} |", out)


if __name__ == "__main__":
    unittest.main()
