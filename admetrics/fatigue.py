"""Creative fatigue detection.

Fatigue is what happens when a creative has been shown to the same people too
many times: CTR falls, CPA rises, and the account keeps spending against a
dead ad. It is visible in the data as a downward trend in efficiency, but only
if you compare the *recent* window against the *earlier* one instead of
looking at a month average that mixes both.

The detector here compares a trailing window against a preceding window of
the same length. A single campaign needs more than a couple of days to say
anything, so short series are skipped rather than reported with false
confidence.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .models import AdsRecord, FatigueSignal, Period

# Minimum days in each window before a verdict is offered.
MIN_WINDOW_DAYS = 4

# A CTR drop or CPA rise beyond this fraction is flagged.
DEFAULT_CTR_DROP_THRESHOLD = 0.20
DEFAULT_CPA_RISE_THRESHOLD = 0.20


def _series_by_date(
    records: Sequence[AdsRecord], scope: str
) -> Dict[str, List[AdsRecord]]:
    """Group records by date for one scope."""
    grouped: Dict[str, List[AdsRecord]] = {}
    for record in records:
        if record.period is Period.LIFETIME or not record.date:
            continue
        grouped.setdefault(record.date, []).append(record)
    return grouped


def _scope_key(record: AdsRecord, scope: str) -> str:
    if scope == "campaign":
        return record.campaign
    if scope == "ad_set":
        return record.ad_set or "(none)"
    if scope == "ad":
        return record.ad_name or "(none)"
    raise ValueError(f"unknown scope {scope!r}; choose campaign, ad_set or ad")


def _window_stats(
    rows: Sequence[Sequence[AdsRecord]]
) -> Tuple[Optional[float], Optional[float], float]:
    """CTR, CPA and spend for a set of daily record groups."""
    impressions = 0
    clicks = 0
    spend = 0.0
    conversions = 0.0
    for day in rows:
        for record in day:
            impressions += record.impressions
            clicks += record.clicks
            spend += record.spend
            conversions += record.conversions

    ctr = (clicks / impressions) if impressions else None
    cpa = (spend / conversions) if conversions else None
    return ctr, cpa, spend


def detect_fatigue(
    records: Sequence[AdsRecord],
    scope: str = "campaign",
    ctr_drop_threshold: float = DEFAULT_CTR_DROP_THRESHOLD,
    cpa_rise_threshold: float = DEFAULT_CPA_RISE_THRESHOLD,
) -> List[FatigueSignal]:
    """Find scopes whose efficiency is decaying.

    Compares the most recent half of the observed dates against the earlier
    half. Returns signals sorted by severity, strongest first.
    """
    by_key: Dict[str, Dict[str, List[AdsRecord]]] = {}
    for record in records:
        if record.period is Period.LIFETIME or not record.date:
            continue
        key = _scope_key(record, scope)
        by_key.setdefault(key, {}).setdefault(record.date, []).append(record)

    signals: List[FatigueSignal] = []
    for key, dates in by_key.items():
        ordered_dates = sorted(dates)
        total_days = len(ordered_dates)
        if total_days < MIN_WINDOW_DAYS * 2:
            continue

        midpoint = total_days // 2
        early_rows = [dates[d] for d in ordered_dates[:midpoint]]
        late_rows = [dates[d] for d in ordered_dates[midpoint:]]

        early_ctr, early_cpa, early_spend = _window_stats(early_rows)
        late_ctr, late_cpa, late_spend = _window_stats(late_rows)

        if early_ctr and late_ctr is not None and early_ctr > 0:
            change = (late_ctr - early_ctr) / early_ctr
            if change <= -ctr_drop_threshold:
                signals.append(
                    FatigueSignal(
                        scope=scope,
                        key=key,
                        metric="ctr",
                        early_value=early_ctr,
                        late_value=late_ctr,
                        change=change,
                        severity=_severity(-change, ctr_drop_threshold),
                        detail=(
                            f"CTR fell from {early_ctr * 100:.2f}% to {late_ctr * 100:.2f}% "
                            f"({change * 100:.1f}%) over the last {len(late_rows)} days"
                        ),
                    )
                )

        if early_cpa and late_cpa is not None and early_cpa > 0:
            change = (late_cpa - early_cpa) / early_cpa
            if change >= cpa_rise_threshold:
                signals.append(
                    FatigueSignal(
                        scope=scope,
                        key=key,
                        metric="cpa",
                        early_value=early_cpa,
                        late_value=late_cpa,
                        change=change,
                        severity=_severity(change, cpa_rise_threshold),
                        detail=(
                            f"CPA rose from {early_cpa:.2f} to {late_cpa:.2f} "
                            f"(+{change * 100:.1f}%) over the last {len(late_rows)} days"
                        ),
                    )
                )

        # A creative that stopped spending entirely is a different problem -
        # it was paused or lost its bid. Worth surfacing because the account
        # looks the same on a spend-only dashboard.
        if late_spend == 0 and early_spend > 0:
            signals.append(
                FatigueSignal(
                    scope=scope,
                    key=key,
                    metric="spend",
                    early_value=early_spend,
                    late_value=late_spend,
                    change=-1.0,
                    severity="critical",
                    detail="No spend in the recent window while earlier spend was recorded",
                )
            )

    signals.sort(key=lambda s: (s.severity != "critical", -abs(s.change)))
    return signals


def _severity(change: float, threshold: float) -> str:
    """Grade a change against its threshold."""
    if change >= threshold * 2:
        return "critical"
    if change >= threshold * 1.5:
        return "high"
    return "medium"


def fatigue_report(
    records: Sequence[AdsRecord], scope: str = "campaign"
) -> Dict[str, object]:
    """A fatigue summary ready to print or embed in a report."""
    signals = detect_fatigue(records, scope=scope)
    by_metric: Dict[str, int] = {}
    for signal in signals:
        by_metric[signal.metric] = by_metric.get(signal.metric, 0) + 1

    recommendations: List[str] = []
    if by_metric.get("ctr", 0):
        recommendations.append(
            "Rotate creative on the flagged scopes. A CTR drop with stable spend "
            "means the audience is still buying but the ad is not landing."
        )
    if by_metric.get("cpa", 0):
        recommendations.append(
            "Review bid and audience on the flagged scopes. A rising CPA with a "
            "stable CTR points at auction pressure, not the creative."
        )
    if by_metric.get("spend", 0):
        recommendations.append(
            "Check whether the flagged scopes were paused, out of budget, or lost "
            "their bid. Zero spend with zero delivery is not fatigue."
        )

    return {
        "scope": scope,
        "signals": signals,
        "counts": by_metric,
        "total": len(signals),
        "recommendations": recommendations,
    }
