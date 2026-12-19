"""Tests for the menu CLI helpers. No network, no pipeline run."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import football  # noqa: E402


class TestCli(unittest.TestCase):
    def test_bad_command(self):
        self.assertEqual(football.main(["bogus"]), 1)

    def test_results_missing_file(self):
        self.assertFalse(football.show_results("/nonexistent/predictions.csv"))


if __name__ == "__main__":
    unittest.main()
