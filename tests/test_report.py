"""Tests for the report writers."""

import os
import sys
import tempfile
import unittest
import html as html_module

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admetrics.models import AdsRecord, Channel, Period, Platform  # noqa: E402
from admetrics.report import build_html, build_markdown, write_report  # noqa: E402


def record(**kwargs) -> AdsRecord:
    base = dict(
        platform=Platform.META,
        channel=Channel.META_SOCIAL,
        date="2026-01-01",
        period=Period.DAY,
        campaign="Winter Sale",
        spend=100.0,
        impressions=1000,
        clicks=50,
        conversions=5.0,
        revenue=400.0,
    )
    base.update(kwargs)
    return AdsRecord(**base)


class MarkdownTests(unittest.TestCase):
    def test_contains_headline_metrics(self):
        md = build_markdown([record()])
        self.assertIn("# Paid media performance", md)
        self.assertIn("Blended ROAS", md)
        self.assertIn("4.00x", md)
        self.assertIn("Winter Sale", md)

    def test_warns_when_revenue_missing(self):
        md = build_markdown([record(revenue=None)])
        self.assertIn("Revenue is missing", md)

    def test_includes_budget_pacing_when_budget_given(self):
        md = build_markdown([record()], budget=1000.0, days_total=10, days_elapsed=5)
        self.assertIn("## Budget pacing", md)
        self.assertIn("Projected at current rate", md)


class HtmlTests(unittest.TestCase):
    def test_is_self_contained(self):
        html = build_html([record()])
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        # No external requests: no http(s) asset references.
        self.assertNotIn("http://", html.replace("https://github.com", ""))
        self.assertNotIn("src=\"http", html)
        self.assertNotIn("<link", html)

    def test_contains_key_numbers(self):
        html = build_html([record()])
        self.assertIn("4.00x", html)
        self.assertIn("Winter Sale", html)

    def test_escapes_html_in_campaign_names(self):
        html = build_html([record(campaign="<script>alert(1)</script>")])
        # The literal tag must not survive into the page.
        self.assertNotIn("<script>alert(1)</script>", html)
        # It must appear escaped, so the text is still readable but inert.
        self.assertIn(html_module.escape("<script>alert(1)</script>"), html)

    def test_has_viewport_meta(self):
        html = build_html([record()])
        self.assertIn('name="viewport"', html)


class WriteReportTests(unittest.TestCase):
    def test_writes_both_files(self):
        out = tempfile.mkdtemp(prefix="admetrics-out-")
        paths = write_report([record()], out)
        self.assertTrue(os.path.isfile(paths["markdown"]))
        self.assertTrue(os.path.isfile(paths["html"]))
        with open(paths["html"], encoding="utf-8") as handle:
            self.assertIn("<!DOCTYPE html>", handle.read())


if __name__ == "__main__":
    unittest.main()
