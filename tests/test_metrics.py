"""Tests for the metric layer."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admetrics.metrics import (  # noqa: E402
    blended_cpa,
    blended_roas,
    breakdown_by,
    breakdown_by_channel,
    channel_mix,
    click_through_rate,
    concentration,
    cost_per_acquisition,
    cost_per_click,
    summarise,
)
from admetrics.models import (  # noqa: E402
    AdsRecord,
    Channel,
    Period,
    Platform,
    Summary,
)


def make_record(**kwargs) -> AdsRecord:
    base = dict(
        platform=Platform.META,
        channel=Channel.META_SOCIAL,
        date="2026-01-01",
        period=Period.DAY,
        campaign="Camp",
        spend=100.0,
        impressions=1000,
        clicks=50,
        conversions=5.0,
        revenue=400.0,
    )
    base.update(kwargs)
    return AdsRecord(**base)


class RatioTests(unittest.TestCase):
    def test_ctr(self):
        summary = summarise([make_record(impressions=1000, clicks=50)])
        self.assertAlmostEqual(click_through_rate(summary), 0.05)

    def test_ctr_is_none_without_impressions(self):
        summary = summarise([make_record(impressions=0, clicks=0)])
        self.assertIsNone(click_through_rate(summary))

    def test_cpc(self):
        summary = summarise([make_record(spend=100.0, clicks=50)])
        self.assertAlmostEqual(cost_per_click(summary), 2.0)

    def test_cpa(self):
        summary = summarise([make_record(spend=100.0, conversions=5.0)])
        self.assertAlmostEqual(cost_per_acquisition(summary), 20.0)

    def test_cpa_is_none_without_conversions(self):
        summary = summarise([make_record(conversions=0.0)])
        self.assertIsNone(cost_per_acquisition(summary))


class BlendedTests(unittest.TestCase):
    def test_blended_roas(self):
        records = [
            make_record(spend=100.0, revenue=400.0),
            make_record(spend=300.0, revenue=600.0),
        ]
        summary = summarise(records)
        self.assertAlmostEqual(blended_roas(summary), 2.5)

    def test_blended_cpa(self):
        records = [
            make_record(spend=100.0, conversions=5.0),
            make_record(spend=300.0, conversions=5.0),
        ]
        summary = summarise(records)
        self.assertAlmostEqual(blended_cpa(summary), 40.0)

    def test_roas_is_none_when_revenue_missing(self):
        records = [
            make_record(spend=100.0, revenue=400.0),
            make_record(spend=300.0, revenue=None),
        ]
        summary = summarise(records)
        self.assertIsNone(blended_roas(summary))

    def test_roas_is_none_when_no_revenue_at_all(self):
        summary = summarise([make_record(revenue=None)])
        self.assertIsNone(blended_roas(summary))
        self.assertFalse(summary.has_revenue)

    def test_summary_excludes_lifetime_rows(self):
        records = [
            make_record(spend=100.0),
            make_record(spend=999.0, period=Period.LIFETIME),
        ]
        summary = summarise(records)
        self.assertAlmostEqual(summary.spend, 100.0)


class BreakdownTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            make_record(campaign="A", spend=100.0, revenue=500.0, conversions=5.0),
            make_record(campaign="B", spend=50.0, revenue=50.0, conversions=1.0),
            make_record(campaign="C", spend=200.0, revenue=1000.0, conversions=10.0),
        ]

    def test_breakdown_sorted_by_spend(self):
        rows = breakdown_by(self.records, "campaign")
        self.assertEqual([r.key for r in rows], ["C", "A", "B"])

    def test_breakdown_keeps_roas_per_row(self):
        rows = {r.key: r for r in breakdown_by(self.records, "campaign")}
        self.assertAlmostEqual(rows["C"].metrics["roas"], 5.0)
        self.assertAlmostEqual(rows["B"].metrics["roas"], 1.0)

    def test_breakdown_by_channel(self):
        rows = breakdown_by_channel(self.records)
        self.assertEqual(len(rows), 1)

    def test_unknown_dimension_raises(self):
        with self.assertRaises(ValueError):
            breakdown_by(self.records, "colour")

    def test_channel_mix_sums_to_one(self):
        mix = channel_mix(self.records)
        self.assertAlmostEqual(sum(mix.values()), 1.0, places=6)

    def test_concentration(self):
        conc = concentration(self.records, "campaign")
        # Top campaign C: 200 of 350 total.
        self.assertAlmostEqual(conc["top_1"], 200.0 / 350.0, places=6)
        self.assertAlmostEqual(conc["top_3"], 1.0, places=6)


class SummaryMergeTests(unittest.TestCase):
    def test_merge_two_with_revenue(self):
        a = Summary(spend=100.0, revenue=400.0, has_revenue=True)
        b = Summary(spend=200.0, revenue=800.0, has_revenue=True)
        merged = a.merge(b)
        self.assertAlmostEqual(merged.revenue, 1200.0)
        self.assertTrue(merged.has_revenue)

    def test_merge_with_missing_revenue_drops_total(self):
        a = Summary(spend=100.0, revenue=400.0, has_revenue=True)
        b = Summary(spend=200.0, has_revenue=False)
        merged = a.merge(b)
        self.assertFalse(merged.has_revenue)
        self.assertIsNone(blended_roas(merged))


if __name__ == "__main__":
    unittest.main()
