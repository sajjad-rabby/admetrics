"""admetrics - blended paid-media analytics from platform CSV exports.

Standard library only. Reads Meta Ads and Google Ads exports, normalises them
into one record shape, and computes the numbers a client actually asks for:
blended ROAS, CAC, CPA, pacing and creative fatigue.
"""

from .models import (
    AdsRecord,
    Channel,
    Period,
    Platform,
    Summary,
    FatigueSignal,
    PacingStatus,
)
from .ingest import (
    IngestError,
    load_meta_ads,
    load_google_ads,
    load_dir,
    sniff_platform,
)
from .metrics import (
    blended_roas,
    cost_per_acquisition,
    customer_acquisition_cost,
    blended_cpa,
    click_through_rate,
    cost_per_click,
    cost_per_impression,
    channel_mix,
    platform_mix,
    concentration,
    summarise,
    breakdown_by,
    breakdown_by_channel,
)
from .pacing import pacing_status, daily_pace_series
from .fatigue import detect_fatigue, fatigue_report

__all__ = [
    "AdsRecord",
    "Channel",
    "Period",
    "Platform",
    "Summary",
    "FatigueSignal",
    "PacingStatus",
    "IngestError",
    "load_meta_ads",
    "load_google_ads",
    "load_dir",
    "sniff_platform",
    "blended_roas",
    "cost_per_acquisition",
    "customer_acquisition_cost",
    "blended_cpa",
    "click_through_rate",
    "cost_per_click",
    "cost_per_impression",
    "channel_mix",
    "platform_mix",
    "concentration",
    "summarise",
    "breakdown_by",
    "breakdown_by_channel",
    "pacing_status",
    "daily_pace_series",
    "detect_fatigue",
    "fatigue_report",
]

__version__ = "1.0.0"
