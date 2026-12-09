"""Record shapes shared across the package."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Platform(str, enum.Enum):
    """Where a record came from."""

    META = "meta"
    GOOGLE = "google"
    UNKNOWN = "unknown"


class Channel(str, enum.Enum):
    """Paid channel, normalised across platforms.

    Meta Ads Manager splits spend across placements; Google Ads splits across
    network types. Both collapse onto this small set so blended reporting does
    not need per-platform special cases.
    """

    META_SOCIAL = "meta_social"
    META_MESSENGER = "meta_messenger"
    META_MARKETPLACE = "meta_marketplace"
    GOOGLE_SEARCH = "google_search"
    GOOGLE_DISPLAY = "google_display"
    GOOGLE_SHOPPING = "google_shopping"
    GOOGLE_VIDEO = "google_video"
    OTHER = "other"


class Period(str, enum.Enum):
    """Reporting window a record covers."""

    DAY = "day"
    LIFETIME = "lifetime"


@dataclass(frozen=True)
class AdsRecord:
    """One normalised row of paid-media performance.

    Money is stored as a float in the account's currency. Conversions are
    platform-reported counts. ``revenue`` is optional because Meta and Google
    do not both report it, and a missing revenue figure must never be
    silently read as zero revenue - it is stored as ``None``.
    """

    platform: Platform
    channel: Channel
    date: Optional[str]
    period: Period
    campaign: str
    ad_set: str = ""
    ad_name: str = ""
    spend: float = 0.0
    impressions: int = 0
    clicks: int = 0
    conversions: float = 0.0
    revenue: Optional[float] = None
    currency: str = "USD"

    @property
    def ctr(self) -> float:
        """Click-through rate as a fraction."""
        if self.impressions <= 0:
            return 0.0
        return self.clicks / self.impressions


@dataclass
class Summary:
    """Aggregate performance over a set of records."""

    spend: float = 0.0
    revenue: Optional[float] = None
    impressions: int = 0
    clicks: int = 0
    conversions: float = 0.0
    currency: str = "USD"
    record_count: int = 0
    has_revenue: bool = False

    def merge(self, other: "Summary") -> "Summary":
        """Return a new Summary combining both.

        Revenue is only summed when both sides carry it. If one side has no
        revenue at all, the merged total keeps ``None`` - a partial revenue
        figure presented as a blended one is how agencies talk themselves into
        a ROAS they cannot defend.
        """
        merged_revenue: Optional[float]
        if self.has_revenue and other.has_revenue:
            merged_revenue = (self.revenue or 0.0) + (other.revenue or 0.0)
            merged_has = True
        elif self.has_revenue and not other.has_revenue:
            merged_revenue = self.revenue
            merged_has = False
        elif other.has_revenue and not self.has_revenue:
            merged_revenue = other.revenue
            merged_has = False
        else:
            merged_revenue = None
            merged_has = False

        return Summary(
            spend=self.spend + other.spend,
            revenue=merged_revenue,
            impressions=self.impressions + other.impressions,
            clicks=self.clicks + other.clicks,
            conversions=self.conversions + other.conversions,
            currency=self.currency,
            record_count=self.record_count + other.record_count,
            has_revenue=merged_has,
        )


@dataclass
class FatigueSignal:
    """A creative or ad set whose efficiency is decaying."""

    scope: str
    key: str
    metric: str
    early_value: float
    late_value: float
    change: float
    severity: str
    detail: str


@dataclass
class PacingStatus:
    """How a spend plan is tracking against its pace."""

    budget: float
    spent: float
    days_elapsed: int
    days_total: int
    expected_spend: float
    projected_spend: float
    currency: str = "USD"

    @property
    def variance(self) -> float:
        """Spend minus expected spend at this point in the cycle."""
        return self.spent - self.expected_spend

    @property
    def status(self) -> str:
        """One of ``under``, ``on_pace`` or ``over``."""
        if self.days_total <= 0:
            return "on_pace"
        ratio = self.spent / self.expected_spend if self.expected_spend else 0.0
        if ratio < 0.9:
            return "under"
        if ratio > 1.1:
            return "over"
        return "on_pace"


@dataclass
class Breakdown:
    """A metric broken out by one dimension."""

    dimension: str
    key: str
    summary: Summary
    metrics: Dict[str, float] = field(default_factory=dict)
