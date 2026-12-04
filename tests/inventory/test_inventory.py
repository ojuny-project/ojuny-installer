"""Run the compiler-builder inventory cases."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases_calamares
import cases_flake_checks
import cases_offline_scripts_report
import cases_tests_patches
import cases_unattended

CASES = (
    cases_flake_checks.CASES
    + cases_calamares.CASES
    + cases_unattended.CASES
    + cases_offline_scripts_report.CASES
    + cases_tests_patches.CASES
)


class InventoryTest(unittest.TestCase):
    def test_inventory(self):
        for inventory_id, title, check in CASES:
            with self.subTest(inventory=inventory_id, title=title):
                check()


if __name__ == "__main__":
    unittest.main()
