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


class TestMultiMarketResults(unittest.TestCase):
    ROW = {
        "date": "2026-12-19", "time": "14:30", "home": "augsburg",
        "away": "paderborn", "lam_h": "1.816", "lam_a": "0.94",
        "ph_dc": "0.5743", "pd_dc": "0.2389", "pa_dc": "0.1867",
        "p_over_dc": "0.5201", "p_btts": "0.5158",
        "p_dc_1x": "0.8133", "p_dc_12": "0.7611", "p_dc_x2": "0.4257",
    }
    MARKETS = {
        "corners": {("augsburg", "paderborn"): {
            "mu_shots_cs": "10.0", "p_gt_8.5": "0.65",
            "p_gt_9.5": "0.53", "p_gt_10.5": "0.42"}},
        "sot": {("augsburg", "paderborn"): {
            "exp_sot_total": "9.6", "p_over_7.5": "0.78",
            "p_over_8.5": "0.68", "p_over_9.5": "0.56"}},
        "cards": {},
        "goals_halves": {("augsburg", "paderborn"): {
            "p_over_1h_0.5": "0.70", "p_over_2h_0.5": "0.78"}},
    }

    def test_format_covers_all_markets(self):
        text = "\n".join(football.format_fixture(self.ROW, self.MARKETS))
        for needle in ("Home 57%", "xG 1.82-0.94", "Over 2.5 52%",
                       "BTTS 52%", "DC 1X 81%", "Corners: exp 10.0",
                       "Shots on target: exp 9.6", "1H Over 0.5 70%"):
            self.assertIn(needle, text)
        self.assertNotIn("Cards:", text)

    def test_load_market_missing_file(self):
        self.assertEqual(football.load_market("cards", "/nonexistent"), {})
