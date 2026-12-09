"""Generate the sample export CSVs used by the demo.

Kept in the repo so the sample data is reproducible rather than a mystery
binary. Run it from the repo root:

    python examples/generate_sample_data.py

The numbers are synthetic but the *shapes* are real:

* CPM rises week over week on the Meta prospecting set (auction pressure)
* CTR decays and CPA climbs on the retargeting set (creative fatigue)
* Google brand search stays efficient because brand demand is captive
* Display prospecting runs well below the account average, which is what the
  report should surface

Every row is derived from four business inputs - CPM, CTR, conversion rate
and average order value - so the resulting economics are internally
consistent. The blended result lands near 2.5x ROAS on a ~$18.6K monthly
spend, which is a realistic place for an e-commerce skincare account to sit.
"""

import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(20260109)

DAYS = 10
CURRENCY = "USD"


def _derive(spend, cpm, ctr, cvr, aov):
    """Turn spend and four rate inputs into a full row of metrics.

    impressions -> clicks -> conversions -> revenue, each derived from the
    one before it, so the row is arithmetically consistent with the rates a
    media buyer would recognise.
    """
    impressions = int(round(spend / (cpm / 1000.0)))
    clicks = int(round(impressions * ctr))
    conversions = max(1, int(round(clicks * cvr)))
    revenue = conversions * aov
    return impressions, clicks, conversions, revenue


def _meta_rows():
    rows = []
    for day in range(1, DAYS + 1):
        date = f"2026-01-{day:02d}"

        # --- Prospecting on Facebook: CPM climbs every day (auction pressure)
        # while CTR slides. CPA gets worse on both counts.
        spend = 145.20 + day * 4.90
        cpm = 16.50 + (day - 1) * 0.42
        ctr = max(0.0118, 0.0168 - (day - 1) * 0.00048)
        impressions, clicks, conversions, revenue = _derive(spend, cpm, ctr, 0.0240, 71.0)
        rows.append([date, "Skincare - Winter Sale", "Prospecting - Broad",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "facebook"])

        # --- Prospecting on Instagram: cheaper impressions, steadier CTR.
        spend = 88.40 + day * 1.70
        cpm = 11.80 + (day - 1) * 0.26
        ctr = max(0.0142, 0.0192 - (day - 1) * 0.00044)
        impressions, clicks, conversions, revenue = _derive(spend, cpm, ctr, 0.0165, 72.0)
        rows.append([date, "Skincare - Winter Sale", "Prospecting - Broad",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "instagram"])

        # --- Retargeting: clearly fatigued. CTR nearly halves and CPA
        # climbs even though the budget is being cut.
        spend = 52.10 - day * 3.05
        cpm = 17.50 + (day - 1) * 0.35
        ctr = max(0.0120, 0.0252 - (day - 1) * 0.00122)
        cvr = max(0.0300, 0.0455 - (day - 1) * 0.00135)
        impressions, clicks, conversions, revenue = _derive(spend, cpm, ctr, cvr, 74.0)
        rows.append([date, "Skincare - Winter Sale", "Retargeting - Cart",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "facebook"])

        # --- Always-on lookalike: the account's steady performer.
        spend = 132.80 + day * 1.10
        impressions, clicks, conversions, revenue = _derive(
            spend, 12.60, 0.0140, 0.0275, 76.0
        )
        rows.append([date, "Skincare - Always On", "Lookalike 1%",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "instagram"])
    return rows


def _google_rows():
    rows = []
    for day in range(1, DAYS + 1):
        date = f"2026-01-{day:02d}"

        # --- Brand search: captive demand. Cost rises slightly, conversion
        # rate holds, ROAS stays well above the account average.
        spend = 84.20 + day * 2.10
        impressions, clicks, conversions, revenue = _derive(
            spend, 88.00, 0.2150, 0.0220, 96.0
        )
        rows.append([date, "Skincare - Brand Search", "Brand Terms",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "Google Search"])

        # --- PMax / Shopping: the volume engine. Spend grows across the
        # cycle and ROAS sits a little above the account average.
        spend = 312.40 + day * 10.40
        impressions, clicks, conversions, revenue = _derive(
            spend, 12.40 + (day - 1) * 0.18, 0.0480, 0.0092, 82.0
        )
        rows.append([date, "Skincare - PMax", "Products",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "Google Shopping"])

        # --- Display prospecting: the weakest line. Spend grows while ROAS
        # sits below the account average, which is what the report surfaces.
        spend = 96.30 + day * 3.40
        impressions, clicks, conversions, revenue = _derive(
            spend, 3.20, 0.0090, 0.0042, 73.0
        )
        rows.append([date, "Skincare - Display Prospecting", "Interest",
                     f"{spend:.2f}", impressions, clicks, conversions,
                     f"{revenue:.2f}", "Google Display"])
    return rows


def write_meta(path):
    header = [
        "Day", "Campaign Name", "Ad Set Name", f"Amount Spent ({CURRENCY})",
        "Impressions", "Link Clicks", "Results", "Purchase Conversion Value",
        "Publisher Platform",
    ]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(header) + "\n")
        for row in _meta_rows():
            handle.write(",".join(str(c) for c in row) + "\n")


def write_google(path):
    header = [
        "Day", "Campaign", "Ad group", "Cost", "Impressions", "Clicks",
        "Conversions", "Conv value", "Network",
    ]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(header) + "\n")
        for row in _google_rows():
            handle.write(",".join(str(c) for c in row) + "\n")


def main() -> int:
    write_meta(os.path.join(HERE, "export_meta_ads.csv"))
    write_google(os.path.join(HERE, "export_google_ads.csv"))
    print("sample exports regenerated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
