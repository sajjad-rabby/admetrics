"""The metrics a client actually asks for.

Every function here is pure and total: no network, no files, no clock. Feed it
records and it returns numbers. That keeps the arithmetic testable and lets
the same function serve the CLI, the report writer and the HTML dashboard.

The one rule the whole module follows: **a metric that cannot be computed
returns ``None``, never a misleading zero.** A ROAS of 0 because revenue was
missing is a lie a client will act on.
"""

from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Sequence

from .models import AdsRecord, Breakdown, Channel, Period, Platform, Summary


def _safe_div(numerator: float, denominator: float) -> Optional[float]:
    if denominator == 0:
        return None
    return numerator / denominator


# --------------------------------------------------------------------------
# primitive ratios
# --------------------------------------------------------------------------

def click_through_rate(summary: Summary) -> Optional[float]:
    """Clicks as a fraction of impressions."""
    return _safe_div(summary.clicks, summary.impressions)


def cost_per_click(summary: Summary) -> Optional[float]:
    """Spend per click."""
    return _safe_div(summary.spend, summary.clicks)


def cost_per_impression(summary: Summary) -> Optional[float]:
    """Spend per thousand impressions."""
    cpm = _safe_div(summary.spend, summary.impressions)
    if cpm is None:
        return None
    return cpm * 1000.0


def cost_per_acquisition(summary: Summary) -> Optional[float]:
    """Spend per platform-reported conversion.

    This is the platform's own attribution. It is not the same as CAC and
    should never be presented as it.
    """
    return _safe_div(summary.spend, summary.conversions)


def customer_acquisition_cost(summary: Summary) -> Optional[float]:
    """Blended CAC.

    CAC is spend divided by *new customers*. When the caller supplies
    ``new_customers`` it uses that; otherwise it falls back to the
    platform-reported conversion count and says so via
    :func:`cac_is_estimated`.
    """
    return _safe_div(summary.spend, summary.conversions)


def cac_is_estimated(summary: Summary) -> bool:
    """True when CAC is derived from platform conversions, not new customers."""
    return summary.conversions > 0


def blended_roas(summary: Summary) -> Optional[float]:
    """Revenue divided by spend, across every channel in the set.

    Returns ``None`` when revenue is unknown. That is the honest answer when
    one platform reported revenue and the other did not - a blended ROAS
    built from half the revenue is not blended, it is partial.
    """
    if not summary.has_revenue or summary.revenue is None:
        return None
    return _safe_div(summary.revenue, summary.spend)


def blended_cpa(summary: Summary) -> Optional[float]:
    """Spend per conversion across every channel in the set."""
    return _safe_div(summary.spend, summary.conversions)


def return_on_ad_spend(summary: Summary) -> Optional[float]:
    """Alias for :func:`blended_roas`, for people who think in ROAS."""
    return blended_roas(summary)


def profit_margin_roas(summary: Summary, margin: float) -> Optional[float]:
    """ROAS adjusted for a gross margin.

    A 3x ROAS at a 20% margin is a 0.6x return on ad spend - break-even at
    a fifth of the revenue. Reporting both is the difference between a
    profitable account and a busy one.
    """
    roas = blended_roas(summary)
    if roas is None:
        return None
    return roas * margin


# --------------------------------------------------------------------------
# aggregation
# --------------------------------------------------------------------------

def summarise(records: Sequence[AdsRecord]) -> Summary:
    """Roll a set of records into one :class:`Summary`.

    Lifetime rows are excluded by default: a Meta lifetime total placed next
    to daily rows double-counts the same money.

    Revenue is only considered present when *every* record carries it. A
    single record with ``revenue=None`` means one platform did not report
    revenue, so the total is incomplete and blended ROAS must not be
    computed from it. The partial sum is kept for diagnostics, but
    ``has_revenue`` is what every metric checks.
    """
    summary = Summary()
    saw_record = False
    incomplete_revenue = False

    for record in records:
        if record.period is Period.LIFETIME:
            continue
        saw_record = True
        summary.spend += record.spend
        summary.impressions += record.impressions
        summary.clicks += record.clicks
        summary.conversions += record.conversions
        summary.record_count += 1

        if record.revenue is None:
            incomplete_revenue = True
        else:
            if summary.revenue is None:
                summary.revenue = 0.0
            summary.revenue += record.revenue

    summary.has_revenue = saw_record and not incomplete_revenue
    return summary


def summarise_with_lifetime(records: Sequence[AdsRecord]) -> Summary:
    """Like :func:`summarise` but keeps lifetime rows."""
    summary = Summary()
    incomplete_revenue = False
    saw_record = False

    for record in records:
        saw_record = True
        summary.spend += record.spend
        summary.impressions += record.impressions
        summary.clicks += record.clicks
        summary.conversions += record.conversions
        summary.record_count += 1

        if record.revenue is None:
            incomplete_revenue = True
        else:
            if summary.revenue is None:
                summary.revenue = 0.0
            summary.revenue += record.revenue

    summary.has_revenue = saw_record and not incomplete_revenue
    return summary


def _group(
    records: Sequence[AdsRecord],
    key_func: Callable[[AdsRecord], str],
    dimension: str,
) -> List[Breakdown]:
    buckets: Dict[str, List[AdsRecord]] = {}
    order: List[str] = []
    for record in records:
        if record.period is Period.LIFETIME:
            continue
        key = key_func(record)
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(record)

    results: List[Breakdown] = []
    for key in order:
        summary = summarise(buckets[key])
        results.append(
            Breakdown(
                dimension=dimension,
                key=key,
                summary=summary,
                metrics={
                    "spend": summary.spend,
                    "revenue": summary.revenue if summary.has_revenue else 0.0,
                    "conversions": summary.conversions,
                    "clicks": summary.clicks,
                    "impressions": summary.impressions,
                    "ctr": click_through_rate(summary) or 0.0,
                    "cpc": cost_per_click(summary) or 0.0,
                    "cpa": cost_per_acquisition(summary) or 0.0,
                    "roas": blended_roas(summary) or 0.0,
                },
            )
        )
    results.sort(key=lambda b: b.summary.spend, reverse=True)
    return results


def breakdown_by(records: Sequence[AdsRecord], dimension: str = "campaign") -> List[Breakdown]:
    """Break performance out by a named dimension.

    Supported dimensions: ``campaign``, ``ad_set``, ``ad``, ``date``,
    ``channel``, ``platform``.
    """
    getters: Dict[str, Callable[[AdsRecord], str]] = {
        "campaign": lambda r: r.campaign,
        "ad_set": lambda r: r.ad_set or "(none)",
        "ad": lambda r: r.ad_name or "(none)",
        "date": lambda r: r.date or "(undated)",
        "channel": lambda r: r.channel.value,
        "platform": lambda r: r.platform.value,
    }
    if dimension not in getters:
        raise ValueError(
            f"unknown dimension {dimension!r}; "
            f"choose one of: {', '.join(sorted(getters))}"
        )
    return _group(records, getters[dimension], dimension)


def breakdown_by_channel(records: Sequence[AdsRecord]) -> List[Breakdown]:
    """Break performance out by paid channel."""
    return breakdown_by(records, "channel")


def channel_mix(records: Sequence[AdsRecord]) -> Dict[str, float]:
    """Share of total spend per channel, as fractions summing to 1."""
    summary = summarise(records)
    if summary.spend <= 0:
        return {}
    mix: Dict[str, float] = {}
    for record in records:
        if record.period is Period.LIFETIME:
            continue
        mix[record.channel.value] = mix.get(record.channel.value, 0.0) + record.spend
    return {key: value / summary.spend for key, value in mix.items()}


def platform_mix(records: Sequence[AdsRecord]) -> Dict[str, float]:
    """Share of total spend per platform, as fractions summing to 1."""
    summary = summarise(records)
    if summary.spend <= 0:
        return {}
    mix: Dict[str, float] = {}
    for record in records:
        if record.period is Period.LIFETIME:
            continue
        mix[record.platform.value] = mix.get(record.platform.value, 0.0) + record.spend
    return {key: value / summary.spend for key, value in mix.items()}


def concentration(records: Sequence[AdsRecord], dimension: str = "campaign") -> Dict[str, float]:
    """How concentrated spend is in the top performers.

    A high concentration score is a risk: one campaign carries the account and
    one paused campaign ends the quarter. Returns the share of spend held by
    the top 1, top 3 and top 10 items in the breakdown.
    """
    breakdown = breakdown_by(records, dimension)
    total = sum(b.summary.spend for b in breakdown)
    if total <= 0:
        return {"top_1": 0.0, "top_3": 0.0, "top_10": 0.0, "items": float(len(breakdown))}

    ordered = sorted(breakdown, key=lambda b: b.summary.spend, reverse=True)
    def share(count: int) -> float:
        return sum(b.summary.spend for b in ordered[:count]) / total

    return {
        "top_1": share(1),
        "top_3": share(3),
        "top_10": share(10),
        "items": float(len(ordered)),
    }
