"""End-to-end demo.

Runs the full pipeline against the bundled sample exports and prints the
report. No network, no API keys, no install.

    python examples/demo_end_to_end.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from admetrics import (  # noqa: E402
    blended_cpa,
    blended_roas,
    breakdown_by,
    breakdown_by_channel,
    channel_mix,
    concentration,
    fatigue_report,
    load_meta_ads,
    load_google_ads,
    summarise,
)
from admetrics.pacing import pacing_status  # noqa: E402
from admetrics.report import build_markdown  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    meta = load_meta_ads(os.path.join(HERE, "export_meta_ads.csv"))
    google = load_google_ads(os.path.join(HERE, "export_google_ads.csv"))
    records = meta + google

    summary = summarise(records)
    roas = blended_roas(summary)
    cpa = blended_cpa(summary)

    print("=" * 66)
    print("admetrics - paid media performance")
    print("=" * 66)
    print(f"records loaded : {len(records)}  ({len(meta)} Meta, {len(google)} Google)")
    print(f"spend          : {summary.spend:,.2f} {summary.currency}")
    revenue = summary.revenue if summary.has_revenue else None
    print(f"revenue        : {revenue if revenue is None else format(revenue, ',.2f')}")
    print(f"blended ROAS   : {roas if roas is None else f'{roas:.2f}x'}")
    print(f"blended CPA    : {cpa if cpa is None else f'{cpa:,.2f}'}")
    print(f"conversions    : {summary.conversions:,.0f}")
    print()

    print("Spend mix")
    for channel, share in sorted(channel_mix(records).items(), key=lambda kv: -kv[1]):
        print(f"  {channel:<20} {share * 100:5.1f}%")
    print()

    print("By channel")
    for row in breakdown_by_channel(records):
        row_roas = blended_roas(row.summary)
        print(
            f"  {row.key:<20} spend {row.summary.spend:>9,.2f}   "
            f"ROAS {row_roas if row_roas is None else f'{row_roas:.2f}x':>7}   "
            f"conv {row.summary.conversions:>5,.0f}"
        )
    print()

    print("Top campaigns")
    for row in breakdown_by(records, "campaign")[:5]:
        row_roas = blended_roas(row.summary)
        print(
            f"  {row.key:<32} spend {row.summary.spend:>9,.2f}   "
            f"ROAS {row_roas if row_roas is None else f'{row_roas:.2f}x':>7}"
        )
    print()

    conc = concentration(records, "campaign")
    print(
        f"Concentration: top campaign holds {conc['top_1'] * 100:.1f}% of spend, "
        f"top three hold {conc['top_3'] * 100:.1f}%"
    )
    print()

    # A monthly budget, ten days into the cycle.
    status = pacing_status(records, budget=30000.0, days_total=30, days_elapsed=10)
    print(
        f"Pacing: day {status.days_elapsed} of {status.days_total}, spent "
        f"{status.spent:,.2f} against a {status.budget:,.2f} budget "
        f"-> {status.status} (expected {status.expected_spend:,.2f}, "
        f"projected {status.projected_spend:,.2f})"
    )
    print()

    fatigue = fatigue_report(records)
    print(f"Fatigue signals: {fatigue['total']}")
    for signal in fatigue["signals"]:
        print(f"  [{signal.severity}] {signal.key}: {signal.detail}")
    print()

    report = build_markdown(
        records,
        budget=30000.0,
        days_total=30,
        days_elapsed=10,
        title="Skincare - January paid media review",
    )
    out = os.path.join(HERE, "demo-report.md")
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(report)
    print(f"Full Markdown report written to: {out}")
    print()
    print("First 24 lines of the report:")
    print("-" * 66)
    for line in report.splitlines()[:24]:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
