"""Unit tests for open_climate_verify."""

import unittest

from open_climate_verify.sources import ProvenanceRecord, sha256_bytes
from open_climate_verify.verify import compute_temp_anomaly, cross_verify_series


class TestOpenClimateVerify(unittest.TestCase):
    def test_sha256_bytes(self):
        self.assertEqual(
            sha256_bytes(b"hello"),
            "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
        )

    def test_cross_verify_passes_within_tolerance(self):
        a = {2020: 14.0, 2021: 14.5, 2022: 14.8}
        b = {2020: 14.2, 2021: 14.4, 2022: 14.9}
        prov = [
            ProvenanceRecord("world_bank", "https://example.com/wb", "2026-01-01T00:00:00Z", "abc", 3),
            ProvenanceRecord("owid", "https://example.com/owid", "2026-01-01T00:00:00Z", "def", 3),
        ]
        report = cross_verify_series(
            a, b, "world_bank", "owid", "co2_per_capita", "USA", tolerance_pct=5.0, provenance=prov
        )
        self.assertTrue(report.passed)
        self.assertEqual(report.overlap_years, 3)
        self.assertLess(report.max_rel_diff_pct, 2.0)
        d = report.to_dict()
        self.assertEqual(len(d["provenance"]), 2)

    def test_cross_verify_fails_outside_tolerance(self):
        a = {2020: 10.0, 2021: 10.0}
        b = {2020: 10.1, 2021: 12.0}
        report = cross_verify_series(a, b, "src_a", "src_b", "metric", "USA", tolerance_pct=5.0)
        self.assertFalse(report.passed)
        self.assertGreater(report.max_rel_diff_pct, 15.0)

    def test_cross_verify_no_overlap_raises(self):
        with self.assertRaisesRegex(ValueError, "No overlapping years"):
            cross_verify_series({2020: 1.0}, {2021: 1.0}, "a", "b", "m", "USA")

    def test_compute_temp_anomaly_valid(self):
        temps = {2018: 10.0, 2019: 11.0, 2020: 12.0, 2021: 13.0}
        res = compute_temp_anomaly(temps, baseline_start=2018, baseline_end=2020)
        self.assertEqual(res["baseline_mean_c"], 11.0)
        self.assertEqual(res["max_anomaly_year"], 2021)
        self.assertEqual(res["max_anomaly_c"], 2.0)
        self.assertEqual(res["annual_anomalies_c"][2018], -1.0)

    def test_compute_temp_anomaly_missing_baseline_raises(self):
        with self.assertRaisesRegex(ValueError, "No temperature records"):
            compute_temp_anomaly({2021: 13.0}, baseline_start=2010, baseline_end=2015)


if __name__ == "__main__":
    unittest.main()
