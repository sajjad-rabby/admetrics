"""Tests for the CSV ingest layer."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admetrics.ingest import (  # noqa: E402
    IngestError,
    load_google_ads,
    load_meta_ads,
    sniff_platform,
)
from admetrics.models import Channel, Period, Platform  # noqa: E402


META_CSV = """Day,Campaign Name,Ad Set Name,Amount Spent (USD),Impressions,Link Clicks,Results,Purchase Conversion Value,Publisher Platform
2026-01-01,Winter Sale,Prospecting,125.50,10000,340,12,1450.00,facebook
2026-01-01,Winter Sale,Retarget,80.25,4200,210,9,980.00,instagram
2026-01-02,Winter Sale,Prospecting,140.00,11000,380,15,1720.00,facebook
2026-01-02,Brand Search,Brand,45.00,900,120,6,810.00,audience_network
"""


GOOGLE_CSV = """Day,Campaign,Ad group,Cost,Impressions,Clicks,Conversions,Conv value,Network
2026-01-01,Brand Search,Brand Terms,60.00,1200,150,11,990.00,Google Search
2026-01-01,Shopping,Products,210.00,18000,900,24,5400.00,Google Shopping
2026-01-02,Brand Search,Brand Terms,75.00,1400,170,13,1170.00,Google Search
2026-01-02,Display Prospecting,Interest,95.00,30000,400,4,180.00,Google Display
"""


class MetaIngestTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="admetrics-test-")
        self.path = os.path.join(self.dir, "meta.csv")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(META_CSV)

    def test_reads_all_rows(self):
        records = load_meta_ads(self.path)
        self.assertEqual(len(records), 4)

    def test_maps_platform_and_channel(self):
        records = load_meta_ads(self.path)
        self.assertTrue(all(r.platform is Platform.META for r in records))
        channels = {r.channel for r in records}
        self.assertIn(Channel.META_SOCIAL, channels)

    def test_maps_messenger_channel(self):
        path = os.path.join(self.dir, "messenger.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Amount Spent,Impressions,Clicks,Results,Publisher Platform\n"
                "2026-01-01,Chat,10.00,100,5,1,messenger\n"
            )
        records = load_meta_ads(path)
        self.assertIs(records[0].channel, Channel.META_MESSENGER)

    def test_reads_spend_and_revenue(self):
        records = load_meta_ads(self.path)
        self.assertAlmostEqual(sum(r.spend for r in records), 390.75, places=2)
        self.assertAlmostEqual(sum(r.revenue for r in records), 4960.0, places=2)

    def test_normalises_dates(self):
        records = load_meta_ads(self.path)
        self.assertEqual(records[0].date, "2026-01-01")

    def test_accepts_us_date_format(self):
        path = os.path.join(self.dir, "usdate.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Amount Spent,Impressions,Clicks,Results\n"
                "01/05/2026,Test,10.00,100,5,1\n"
            )
        records = load_meta_ads(path)
        self.assertEqual(records[0].date, "2026-01-05")

    def test_flags_lifetime_rows(self):
        path = os.path.join(self.dir, "lifetime.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Amount Spent,Impressions,Clicks,Results\n"
                "Last 12 months,All,500.00,1000,50,5\n"
            )
        records = load_meta_ads(path)
        self.assertIs(records[0].period, Period.LIFETIME)
        self.assertIsNone(records[0].date)

    def test_skips_total_rows_without_placement(self):
        path = os.path.join(self.dir, "total.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Amount Spent,Impressions,Clicks,Results,Publisher Platform\n"
                "2026-01-01,Camp,100.00,1000,50,5,\n"
                "2026-01-01,Camp,100.00,600,30,3,facebook\n"
                "2026-01-01,Camp,100.00,400,20,2,instagram\n"
            )
        records = load_meta_ads(path)
        # The blank-placement row is the total and must not be double counted.
        self.assertEqual(len(records), 2)
        self.assertAlmostEqual(sum(r.spend for r in records), 200.0, places=2)

    def test_raises_on_unreadable_number(self):
        path = os.path.join(self.dir, "bad.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Amount Spent,Impressions,Clicks,Results\n"
                "2026-01-01,Camp,not-a-number,1000,50,5\n"
            )
        with self.assertRaises(IngestError):
            load_meta_ads(path)

    def test_raises_without_spend_column(self):
        path = os.path.join(self.dir, "nospend.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Day,Campaign,Impressions\n2026-01-01,Camp,100\n")
        with self.assertRaises(IngestError):
            load_meta_ads(path)

    def test_raises_on_missing_file(self):
        with self.assertRaises(IngestError):
            load_meta_ads(os.path.join(self.dir, "nope.csv"))


class GoogleIngestTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="admetrics-test-")
        self.path = os.path.join(self.dir, "google.csv")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(GOOGLE_CSV)

    def test_reads_all_rows(self):
        records = load_google_ads(self.path)
        self.assertEqual(len(records), 4)

    def test_maps_channels(self):
        records = load_google_ads(self.path)
        channels = {r.channel for r in records}
        self.assertIn(Channel.GOOGLE_SEARCH, channels)
        self.assertIn(Channel.GOOGLE_SHOPPING, channels)
        self.assertIn(Channel.GOOGLE_DISPLAY, channels)

    def test_reads_cost_and_conv_value(self):
        records = load_google_ads(self.path)
        self.assertAlmostEqual(sum(r.spend for r in records), 440.0, places=2)
        self.assertAlmostEqual(sum(r.revenue for r in records), 7740.0, places=2)

    def test_skips_preamble_rows(self):
        path = os.path.join(self.dir, "preamble.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Some Google Ads report\n"
                "Account: 123-456-7890\n"
                "\n"
                + GOOGLE_CSV
            )
        records = load_google_ads(path)
        self.assertEqual(len(records), 4)

    def test_network_column_wins_over_campaign_name(self):
        """A campaign named after a Google type still follows its network.

        "Skincare - Discovery" on the Display network is display. Matching
        the campaign name first would file it under the wrong channel.
        """
        path = os.path.join(self.dir, "discovery.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Ad group,Cost,Impressions,Clicks,Conversions,Conv value,Network\n"
                "2026-01-01,Skincare - Discovery,Interest,100.00,30000,400,4,180.00,Google Display\n"
            )
        records = load_google_ads(path)
        self.assertIs(records[0].channel, Channel.GOOGLE_DISPLAY)

    def test_falls_back_to_campaign_name_when_network_missing(self):
        path = os.path.join(self.dir, "nonetwork.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "Day,Campaign,Ad group,Cost,Impressions,Clicks,Conversions,Conv value\n"
                "2026-01-01,Skincare - Shopping,Products,100.00,18000,900,24,5400.00\n"
            )
        records = load_google_ads(path)
        self.assertIs(records[0].channel, Channel.GOOGLE_SHOPPING)


class SniffTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="admetrics-test-")

    def test_sniffs_meta(self):
        path = os.path.join(self.dir, "a.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(META_CSV)
        self.assertIs(sniff_platform(path), Platform.META)

    def test_sniffs_google(self):
        path = os.path.join(self.dir, "b.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(GOOGLE_CSV)
        self.assertIs(sniff_platform(path), Platform.GOOGLE)


if __name__ == "__main__":
    unittest.main()
