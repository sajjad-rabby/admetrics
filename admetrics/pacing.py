"""Budget pacing against a plan.

Pacing answers one question: *if spend continues at the current rate, will the
budget land where it should?* It is the number a media buyer checks before
deciding whether to raise the bid or pull it back.
"""

from __future__ import annotations

import calendar
from typing import Dict, List, Optional, Sequence

from .models import AdsRecord, PacingStatus, Period


def _daily_spend(records: Sequence[AdsRecord]) -> Dict[str, float]:
    """Spend per date, ignoring lifetime rows."""
    spend: Dict[str, float] = {}
    for record in records:
        if record.period is Period.LIFETIME or not record.date:
            continue
        spend[record.date] = spend.get(record.date, 0.0) + record.spend
    return spend


def daily_pace_series(records: Sequence[AdsRecord]) -> List[Dict[str, float]]:
    """Cumulative spend against a straight-line daily pace.

    Each entry carries the date, the day's spend, the running total, the
    straight-line expectation and the variance. ``variance`` above zero means
    spending ahead of plan.
    """
    spend = _daily_spend(records)
    if not spend:
        return []

    dates = sorted(spend)
    total = sum(spend.values())
    days = len(dates)
    running = 0.0
    series: List[Dict[str, float]] = []

    for index, date in enumerate(dates, start=1):
        running += spend[date]
        expected = total * (index / days)
        series.append(
            {
                "date": date,  # type: ignore[dict-item]
                "day_spend": spend[date],
                "cumulative": running,
                "expected": expected,
                "variance": running - expected,
            }
        )
    return series


def pacing_status(
    records: Sequence[AdsRecord],
    budget: float,
    days_total: Optional[int] = None,
    days_elapsed: Optional[int] = None,
) -> PacingStatus:
    """Compare spend so far against a budget and a cycle length.

    ``days_total`` defaults to the number of distinct dates present in the
    data. ``days_elapsed`` defaults to the same, which makes the status
    "on pace" by construction - so pass a real elapsed count when the cycle
    is still running.
    """
    spend = _daily_spend(records)
    total = sum(spend.values())
    dates = sorted(spend)

    if days_total is None:
        days_total = len(dates)
    if days_elapsed is None:
        days_elapsed = len(dates)

    days_total = max(int(days_total), 1)
    days_elapsed = max(0, min(int(days_elapsed), days_total))

    expected = budget * (days_elapsed / days_total)
    per_day = total / days_elapsed if days_elapsed else 0.0
    projected = per_day * days_total

    return PacingStatus(
        budget=budget,
        spent=total,
        days_elapsed=days_elapsed,
        days_total=days_total,
        expected_spend=expected,
        projected_spend=projected,
    )


def days_in_month(year: int, month: int) -> int:
    """Number of days in a given calendar month."""
    return calendar.monthrange(year, month)[1]


def monthly_budget_plan(budget: float, year: int, month: int) -> Dict[str, float]:
    """Spread a monthly budget across the days of that month."""
    days = days_in_month(year, month)
    return {
        "budget": budget,
        "days": float(days),
        "daily_budget": budget / days if days else 0.0,
        "weekly_budget": (budget / days * 7) if days else 0.0,
    }
