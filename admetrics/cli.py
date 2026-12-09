"""Command-line interface for admetrics."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence

from .fatigue import fatigue_report
from .ingest import IngestError, load_dir, load_mixed
from .metrics import (
    blended_cpa,
    blended_roas,
    breakdown_by,
    breakdown_by_channel,
    channel_mix,
    click_through_rate,
    concentration,
    cost_per_click,
    summarise,
)
from .models import AdsRecord
from .pacing import pacing_status
from .report import build_html, build_markdown, write_report


def _load(args: argparse.Namespace) -> List[AdsRecord]:
    if args.dir:
        return load_dir(args.dir)
    if args.files:
        return load_mixed(args.files)
    raise SystemExit("give either --dir or one or more export files")


def _summary_payload(
    records: Sequence[AdsRecord], budget: Optional[float]
) -> dict:
    summary = summarise(records)
    roas = blended_roas(summary)
    cpa = blended_cpa(summary)

    payload = {
        "records": summary.record_count,
        "spend": round(summary.spend, 2),
        "revenue": round(summary.revenue, 2) if summary.has_revenue and summary.revenue is not None else None,
        "has_revenue": summary.has_revenue,
        "blended_roas": round(roas, 4) if roas is not None else None,
        "blended_cpa": round(cpa, 4) if cpa is not None else None,
        "conversions": summary.conversions,
        "clicks": summary.clicks,
        "impressions": summary.impressions,
        "ctr": round(click_through_rate(summary), 6) if click_through_rate(summary) is not None else None,
        "cpc": round(cost_per_click(summary), 4) if cost_per_click(summary) is not None else None,
        "currency": summary.currency,
        "channel_mix": {k: round(v, 4) for k, v in channel_mix(records).items()},
        "concentration": {k: round(v, 4) for k, v in concentration(records).items()},
        "top_campaigns": [
            {
                "campaign": row.key,
                "spend": round(row.summary.spend, 2),
                "conversions": row.summary.conversions,
                "roas": round(blended_roas(row.summary), 4) if blended_roas(row.summary) is not None else None,
                "cpa": round(blended_cpa(row.summary), 4) if blended_cpa(row.summary) is not None else None,
            }
            for row in breakdown_by(records, "campaign")[:10]
        ],
        "fatigue": {
            "total": fatigue_report(records)["total"],
            "signals": [
                {
                    "scope": s.key,
                    "metric": s.metric,
                    "change": round(s.change, 4),
                    "severity": s.severity,
                    "detail": s.detail,
                }
                for s in fatigue_report(records)["signals"]
            ],
        },
    }

    if budget:
        status = pacing_status(records, budget)
        payload["pacing"] = {
            "budget": status.budget,
            "spent": round(status.spent, 2),
            "expected": round(status.expected_spend, 2),
            "projected": round(status.projected_spend, 2),
            "variance": round(status.variance, 2),
            "status": status.status,
        }
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="admetrics",
        description=(
            "Blended paid-media analytics for Meta and Google Ads exports. "
            "ROAS, CPA, CAC, pacing and creative fatigue from CSV in, "
            "Markdown and HTML out."
        ),
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="export CSV files (Meta Ads or Google Ads)",
    )
    parser.add_argument("--dir", help="directory of export CSVs to load")
    parser.add_argument(
        "--budget", type=float, default=None, help="budget for pacing analysis"
    )
    parser.add_argument(
        "--days-total", type=int, default=None, help="length of the cycle in days"
    )
    parser.add_argument(
        "--days-elapsed", type=int, default=None, help="days elapsed in the cycle"
    )
    parser.add_argument(
        "--currency", default="USD", help="currency label for the report (default USD)"
    )
    parser.add_argument(
        "--title", default="Paid media performance", help="report title"
    )
    parser.add_argument(
        "--out", default=None, help="write both reports into this directory"
    )
    parser.add_argument(
        "--format",
        choices=["summary", "markdown", "html", "json"],
        default="summary",
        help="what to print (default: summary)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        records = _load(args)
    except IngestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not records:
        print("error: no records loaded", file=sys.stderr)
        return 2

    try:
        if args.format == "json":
            print(json.dumps(_summary_payload(records, args.budget), indent=2))
        elif args.format == "markdown":
            print(
                build_markdown(
                    records,
                    args.currency,
                    args.budget,
                    args.days_total,
                    args.days_elapsed,
                    args.title,
                )
            )
        elif args.format == "html":
            print(
                build_html(
                    records,
                    args.currency,
                    args.budget,
                    args.days_total,
                    args.days_elapsed,
                    args.title,
                )
            )
        else:
            summary = summarise(records)
            roas = blended_roas(summary)
            cpa = blended_cpa(summary)
            print(f"records      : {summary.record_count}")
            print(f"spend        : {summary.spend:,.2f} {summary.currency}")
            revenue = summary.revenue if summary.has_revenue else None
            print(f"revenue      : {revenue if revenue is None else format(revenue, ',.2f')}")
            print(f"blended ROAS : {roas if roas is None else f'{roas:.2f}x'}")
            print(f"blended CPA  : {cpa if cpa is None else f'{cpa:,.2f}'}")
            print(f"conversions  : {summary.conversions:,.0f}")
            print(f"clicks       : {summary.clicks:,}")
            print(f"impressions  : {summary.impressions:,}")
            if roas is None:
                print(
                    "\nnote: revenue missing from at least one export, so blended ROAS is withheld.",
                    file=sys.stderr,
                )
            fatigue = fatigue_report(records)
            if fatigue["total"]:
                print(f"\nfatigue signals: {fatigue['total']}")
                for signal in fatigue["signals"][:5]:
                    print(f"  [{signal.severity}] {signal.key}: {signal.detail}")
    except Exception as exc:  # pragma: no cover - defensive CLI guard
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.out:
        paths = write_report(
            records,
            args.out,
            args.currency,
            args.budget,
            args.days_total,
            args.days_elapsed,
            args.title,
        )
        if args.format == "summary":
            print(f"\nwrote {paths['markdown']}")
            print(f"wrote {paths['html']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
