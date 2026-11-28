#!/usr/bin/env python3
"""The mapping from a linux-zen package version to `uname -r` (tools/iso/vmlib.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "iso"))
from vmlib import kernel_release


class KernelRelease(unittest.TestCase):
    def test_snapshot_version(self):
        self.assertEqual(kernel_release("7.3.4.zen2-2"), "7.3.4-zen2-2-zen")

    def test_observed_live_kernel(self):
        self.assertEqual(kernel_release("7.3.5.zen1-1"), "7.3.5-zen1-1-zen")

    def test_first_release_of_a_series(self):
        # The 6.18.zen1-1 package installs /usr/lib/modules/6.18.0-zen1-1-zen.
        self.assertEqual(kernel_release("6.18.zen1-1"), "6.18.0-zen1-1-zen")

    def test_trailing_newline_and_epoch(self):
        self.assertEqual(kernel_release("1:7.3.4.zen2-2\n"), "7.3.4-zen2-2-zen")

    def test_rejects_other_packages(self):
        for v in ("6.18.63-3", "7.3.4.zen2", ""):
            with self.assertRaises(ValueError):
                kernel_release(v)


if __name__ == "__main__":
    unittest.main()
