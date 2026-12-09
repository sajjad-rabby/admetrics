"""Tests for pacing and fatigue detection."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admetrics.fatigue import detect_fatigue, fatigue_report  # noqa: E402
from admetrics.metrics import summarise  # noqa: E402
from admetrics.models import AdsRecord, Channel, Period, Platform  # noqa: E402
from admetrics.pacing import daily_pace_series, pacing_status  # noqa: E402


def record(date=None, spend=100.0, impressions=1000, clicks=50, conversions=5.0, **kwargs):
    base = dict(
        platform=Platform.META,
        channel=Channel.META_SOCIAL,
        date=date,
        period=Period.DAY,
        campaign="Camp",
        spend=spend,
        impressions=impressions,
        clicks=clicks,
        conversions=conversions,
    )
    base.update(kwargs)
    return AdsRecord(**base)


class PacingTests(unittest.TestCase):
    def test_daily_series_cumulates(self):
        records = [record(date="2026-01-01", spend=100.0), record(date="2026-01-02", spend=200.0)]
        series = daily_pace_series(records)
        self.assertEqual(len(series), 2)
        self.assertAlmostEqual(series[0]["cumulative"], 100.0)
        self.assertAlmostEqual(series[1]["cumulative"], 300.0)

    def test_series_is_empty_without_dates(self):
        self.assertEqual(daily_pace_series([]), [])

    def test_status_on_pace(self):
        records = [record(date=f"2026-01-0{i+1}", spend=100.0) for i in range(10)]
        status = pacing_status(records, budget=1000.0, days_total=10, days_elapsed=10)
        self.assertEqual(status.status, "on_pace")
        self.assertAlmostEqual(status.projected_spend, 1000.0)

    def test_status_under(self):
        records = [record(date=f"2026-01-0{i+1}", spend=50.0) for i in range(5)]
        status = pacing_status(records, budget=1000.0, days_total=10, days_elapsed=5)
        self.assertEqual(status.status, "under")

    def test_status_over(self):
        records = [record(date=f"2026-01-0{i+1}", spend=200.0) for i in range(5)]
        status = pacing_status(records, budget=1000.0, days_total=10, days_elapsed=5)
        self.assertEqual(status.status, "over")
        self.assertAlmostEqual(status.variance, 500.0)

    def test_projection_scales_to_full_cycle(self):
        records = [record(date=f"2026-01-0{i+1}", spend=100.0) for i in range(5)]
        status = pacing_status(records, budget=1000.0, days_total=10, days_elapsed=5)
        self.assertAlmostEqual(status.projected_spend, 1000.0)


class FatigueTests(unittest.TestCase):
    def test_no_signal_on_short_history(self):
        records = [record(date="2026-01-01"), record(date="2026-01-02")]
        self.assertEqual(detect_fatigue(records), [])

    def test_detects_ctr_drop(self):
        records = []
        for day in range(1, 6):
            records.append(record(date=f"2026-01-0{day}", impressions=1000, clicks=100))
        for day in range(6, 11):
            records.append(record(date=f"2026-01-{day:02d}", impressions=1000, clicks=50))
        signals = detect_fatigue(records)
        self.assertTrue(any(s.metric == "ctr" for s in signals))

    def test_detects_cpa_rise(self):
        records = []
        for day in range(1, 6):
            records.append(record(date=f"2026-01-0{day}", spend=100.0, conversions=10.0))
        for day in range(6, 11):
            records.append(record(date=f"2026-01-{day:02d}", spend=100.0, conversions=2.0))
        signals = detect_fatigue(records)
        self.assertTrue(any(s.metric == "cpa" for s in signals))

    def test_no_signal_when_stable(self):
        records = [
            record(date=f"2026-01-{day:02d}", impressions=1000, clicks=50, spend=100.0, conversions=5.0)
            for day in range(1, 11)
        ]
        self.assertEqual(detect_fatigue(records), [])

    def test_detects_zero_spend(self):
        records = [
            record(date=f"2026-01-0{day}", spend=100.0) for day in range(1, 6)
        ] + [
            record(date=f"2026-01-{day:02d}", spend=0.0, impressions=0, clicks=0, conversions=0.0)
            for day in range(6, 11)
        ]
        signals = detect_fatigue(records)
        self.assertTrue(any(s.metric == "spend" for s in signals))

    def test_report_shape(self):
        report = fatigue_report([record(date="2026-01-01")])
        self.assertIn("signals", report)
        self.assertIn("recommendations", report)
        self.assertEqual(report["scope"], "campaign")


if __name__ == "__main__":
    unittest.main()
