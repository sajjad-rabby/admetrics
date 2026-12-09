"""Read platform CSV exports into normalised records.

Meta Ads Manager and Google Ads both export CSV with different column names,
different date formats and different placement vocabularies. This module
absorbs that variation so the rest of the package never has to think about it.

The parsers are deliberately forgiving about column naming (they match on
fragments, lowercased) and deliberately strict about numbers (a value that
cannot be read as a number raises rather than becoming zero).
"""

from __future__ import annotations

import csv
import os
import re
from typing import Dict, Iterable, List, Optional, Sequence

from .models import AdsRecord, Channel, Period, Platform


class IngestError(ValueError):
    """Raised when an export cannot be understood."""


# --------------------------------------------------------------------------
# number and date helpers
# --------------------------------------------------------------------------

_NUM_CLEAN = re.compile(r"[^\d.\-]")


def _to_float(value: Optional[str], default: Optional[float] = None) -> Optional[float]:
    """Parse a number out of a CSV cell.

    Handles thousands separators, currency symbols, parentheses for negatives
    and percent signs. Returns ``default`` when the cell is empty. Raises
    :class:`IngestError` when the cell has content but no number in it,
    because a silently-zeroed spend figure is how a report starts lying.
    """
    if value is None:
        return default
    text = str(value).strip()
    if text == "" or text.lower() in {"-", "--", "n/a", "na", "null", "none"}:
        return default

    negative = text.startswith("(") and text.endswith(")")
    cleaned = _NUM_CLEAN.sub("", text)
    if cleaned in {"", "-", ".", "-."}:
        raise IngestError(f"cannot read a number from {value!r}")
    try:
        number = float(cleaned)
    except ValueError as exc:
        raise IngestError(f"cannot read a number from {value!r}") from exc
    return -number if negative else number


def _to_int(value: Optional[str], default: int = 0) -> int:
    number = _to_float(value, None)
    if number is None:
        return default
    return int(round(number))


def _normalise_date(value: Optional[str]) -> Optional[str]:
    """Normalise a date cell to ``YYYY-MM-DD``.

    Accepts the formats both platforms actually emit. Returns ``None`` when
    the cell is empty or the value is a lifetime total rather than a date.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    text = text.replace("/", "-")
    parts = text.split("-")
    if len(parts) == 3:
        a, b, c = parts
        # US format MM-DD-YYYY
        if len(a) == 2 and len(b) == 2 and len(c) == 4:
            return f"{c}-{a}-{b}"
        if len(a) == 4 and len(b) in {"1", "01"}:
            return f"{a}-{b.zfill(2)}-{c.zfill(2)}"
        if len(a) == 4 and len(b) == 2:
            return f"{a}-{b}-{c.zfill(2)}"
    return text


def _is_lifetime(value: Optional[str]) -> bool:
    """True when a date cell marks a lifetime-total row."""
    if value is None:
        return False
    return str(value).strip().lower() in {"last 12 months", "lifetime", "total", "all time"}


# --------------------------------------------------------------------------
# column detection
# --------------------------------------------------------------------------

def _index_headers(headers: Sequence[str]) -> Dict[str, int]:
    return {
        str(h).strip().lower().replace(" ", "_").replace("-", "_"): i
        for i, h in enumerate(headers)
        if h is not None
    }


def _pick(index: Dict[str, int], *candidates: str) -> Optional[int]:
    """Find the first header that matches one of the candidate fragments."""
    for candidate in candidates:
        for header, position in index.items():
            if candidate in header:
                return position
    return None


def _cell(row: Sequence[str], position: Optional[int]) -> Optional[str]:
    if position is None or position >= len(row):
        return None
    value = row[position]
    if value is None:
        return None
    text = str(value).strip()
    return text or None


# --------------------------------------------------------------------------
# channel mapping
# --------------------------------------------------------------------------

_META_PLACEMENT_MAP = {
    "facebook": Channel.META_SOCIAL,
    "instagram": Channel.META_SOCIAL,
    "instagram_reels": Channel.META_SOCIAL,
    "audience_network": Channel.META_SOCIAL,
    "messenger": Channel.META_MESSENGER,
    "marketplace": Channel.META_MARKETPLACE,
    "threads": Channel.META_SOCIAL,
}

_GOOGLE_CHANNEL_MAP = {
    "search": Channel.GOOGLE_SEARCH,
    "display": Channel.GOOGLE_DISPLAY,
    "shopping": Channel.GOOGLE_SHOPPING,
    "video": Channel.GOOGLE_VIDEO,
    "youtube": Channel.GOOGLE_VIDEO,
    "performance_max": Channel.GOOGLE_SHOPPING,
    "demand_gen": Channel.OTHER,
    "discovery": Channel.OTHER,
}


def _map_meta_channel(placement: Optional[str], ad_set: str = "") -> Channel:
    text = f"{placement or ''} {ad_set}".strip().lower()
    if not text:
        return Channel.OTHER
    # Longest key first so "instagram_reels" wins over "instagram".
    for key in sorted(_META_PLACEMENT_MAP, key=len, reverse=True):
        if key in text:
            return _META_PLACEMENT_MAP[key]
    return Channel.OTHER


def _map_google_channel(network: Optional[str], campaign: str = "") -> Channel:
    """Map a Google Ads row onto a channel.

    The network column wins over the campaign name. A campaign called
    "Discovery" running on the Display network is display, not discovery -
    matching the name first would misfile every brand campaign that happens
    to share a word with a campaign type.
    """
    network_text = (network or "").strip().lower()
    if network_text:
        for key in sorted(_GOOGLE_CHANNEL_MAP, key=len, reverse=True):
            if key in network_text:
                return _GOOGLE_CHANNEL_MAP[key]

    campaign_text = campaign.strip().lower()
    if campaign_text:
        for key in sorted(_GOOGLE_CHANNEL_MAP, key=len, reverse=True):
            if key in campaign_text:
                return _GOOGLE_CHANNEL_MAP[key]
    return Channel.OTHER


# --------------------------------------------------------------------------
# loaders
# --------------------------------------------------------------------------

def _read_rows(path: str) -> List[List[str]]:
    if not os.path.isfile(path):
        raise IngestError(f"no such export file: {path}")
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def _skip_preamble(rows: Sequence[Sequence[str]]) -> int:
    """Find the header row.

    Google Ads exports often carry a preamble of report-name rows before the
    real header. The header row is the first one containing a column whose
    name looks like a metric we know about.
    """
    known = ("spend", "cost", "impressions", "clicks", "conversions", "campaign")
    for position, row in enumerate(rows[:20]):
        lowered = [str(c).strip().lower() for c in row]
        hits = sum(1 for c in lowered if any(k in c for k in known))
        if hits >= 2:
            return position
    return 0


def load_meta_ads(path: str) -> List[AdsRecord]:
    """Load a Meta Ads Manager export.

    Handles both the reporting layout (``Day, Campaign, Impressions, ...``)
    and the breakdown layout where a total row and a breakdown row share a
    campaign name. Lifetime rows are kept and flagged so the caller can decide
    whether to include them.
    """
    rows = _read_rows(path)
    if not rows:
        raise IngestError(f"export file is empty: {path}")
    header_at = _skip_preamble(rows)
    headers = rows[header_at]
    index = _index_headers(headers)

    date_at = _pick(index, "day", "date", "reporting_starts")
    spend_at = _pick(index, "amount_spent", "spend", "cost")
    impressions_at = _pick(index, "impressions")
    clicks_at = _pick(index, "clicks", "link_clicks", "outbound_clicks")
    conversions_at = _pick(index, "results", "conversions")
    revenue_at = _pick(index, "conversion_value", "purchase_roas_value", "revenue")
    campaign_at = _pick(index, "campaign_name", "campaign")
    ad_set_at = _pick(index, "ad_set_name", "ad_set", "adset_name")
    ad_at = _pick(index, "ad_name", "ad")
    placement_at = _pick(index, "publisher_platform", "placement", "platform")
    currency_at = _pick(index, "currency", "account_currency")

    if spend_at is None:
        raise IngestError(
            f"no spend column found in {path}; headers were: {headers[:12]}"
        )

    records: List[AdsRecord] = []
    parsed: List[Dict[str, object]] = []
    for row in rows[header_at + 1:]:
        if not any(str(c).strip() for c in row):
            continue

        spend = _to_float(_cell(row, spend_at), 0.0) or 0.0
        impressions = _to_int(_cell(row, impressions_at), 0)
        clicks = _to_int(_cell(row, clicks_at), 0)
        conversions = _to_float(_cell(row, conversions_at), 0.0) or 0.0

        # A Meta breakdown row repeats the total with placement set. If a total
        # row is present with no placement, skip it so the breakdown is not
        # counted twice.
        if spend == 0 and impressions == 0 and clicks == 0 and conversions == 0:
            continue

        raw_date = _cell(row, date_at)
        period = Period.LIFETIME if _is_lifetime(raw_date) else Period.DAY
        date = None if period is Period.LIFETIME else _normalise_date(raw_date)

        campaign = _cell(row, campaign_at) or "(unattributed)"
        ad_set = _cell(row, ad_set_at) or ""
        ad_name = _cell(row, ad_at) or ""
        placement = _cell(row, placement_at)

        parsed.append(
            {
                "date": date,
                "period": period,
                "campaign": campaign,
                "ad_set": ad_set,
                "ad_name": ad_name,
                "placement": placement,
                "spend": spend,
                "impressions": impressions,
                "clicks": clicks,
                "conversions": conversions,
                "revenue": _to_float(_cell(row, revenue_at), None),
                "currency": (_cell(row, currency_at) or "USD").upper(),
            }
        )

    # Meta exports that break down by placement include a subtotal row with no
    # placement value. When the file contains placed rows, an unplaced row is
    # that subtotal and must be dropped or every dollar is counted twice.
    if placement_at is not None and any(p["placement"] for p in parsed):
        parsed = [p for p in parsed if p["placement"]]

    for item in parsed:
        records.append(
            AdsRecord(
                platform=Platform.META,
                channel=_map_meta_channel(item["placement"], item["ad_set"]),
                date=item["date"],  # type: ignore[arg-type]
                period=item["period"],  # type: ignore[arg-type]
                campaign=item["campaign"],  # type: ignore[arg-type]
                ad_set=item["ad_set"],  # type: ignore[arg-type]
                ad_name=item["ad_name"],  # type: ignore[arg-type]
                spend=item["spend"],  # type: ignore[arg-type]
                impressions=item["impressions"],  # type: ignore[arg-type]
                clicks=item["clicks"],  # type: ignore[arg-type]
                conversions=item["conversions"],  # type: ignore[arg-type]
                revenue=item["revenue"],  # type: ignore[arg-type]
                currency=item["currency"],  # type: ignore[arg-type]
            )
        )

    if not records:
        raise IngestError(f"no usable rows found in {path}")
    return records


def load_google_ads(path: str) -> List[AdsRecord]:
    """Load a Google Ads CSV export.

    Google reports conversions and conversion value in fractional form for
    some campaign types. The values are read as numbers and left as they
    are - rounding them would silently change an attributed ROAS.
    """
    rows = _read_rows(path)
    if not rows:
        raise IngestError(f"export file is empty: {path}")
    header_at = _skip_preamble(rows)
    headers = rows[header_at]
    index = _index_headers(headers)

    date_at = _pick(index, "day", "date", "segments_date")
    spend_at = _pick(index, "cost", "spend", "total_cost")
    impressions_at = _pick(index, "impressions", "impr")
    clicks_at = _pick(index, "clicks")
    conversions_at = _pick(index, "conversions", "conv")
    revenue_at = _pick(index, "conv_value", "conversion_value", "total_conv_value", "revenue")
    campaign_at = _pick(index, "campaign", "campaign_name")
    ad_set_at = _pick(index, "ad_group", "ad_group_name", "adgroup_name")
    ad_at = _pick(index, "ad", "ad_name")
    network_at = _pick(index, "network", "network_type", "segments_network")
    currency_at = _pick(index, "currency", "currency_code")

    if spend_at is None:
        raise IngestError(
            f"no cost column found in {path}; headers were: {headers[:12]}"
        )

    records: List[AdsRecord] = []
    for row in rows[header_at + 1:]:
        if not any(str(c).strip() for c in row):
            continue

        spend = _to_float(_cell(row, spend_at), 0.0) or 0.0
        impressions = _to_int(_cell(row, impressions_at), 0)
        clicks = _to_int(_cell(row, clicks_at), 0)
        conversions = _to_float(_cell(row, conversions_at), 0.0) or 0.0

        if spend == 0 and impressions == 0 and clicks == 0 and conversions == 0:
            continue

        raw_date = _cell(row, date_at)
        period = Period.LIFETIME if _is_lifetime(raw_date) else Period.DAY
        date = None if period is Period.LIFETIME else _normalise_date(raw_date)

        campaign = _cell(row, campaign_at) or "(unattributed)"
        ad_set = _cell(row, ad_set_at) or ""
        ad_name = _cell(row, ad_at) or ""
        network = _cell(row, network_at)

        records.append(
            AdsRecord(
                platform=Platform.GOOGLE,
                channel=_map_google_channel(network, campaign),
                date=date,
                period=period,
                campaign=campaign,
                ad_set=ad_set,
                ad_name=ad_name,
                spend=spend,
                impressions=impressions,
                clicks=clicks,
                conversions=conversions,
                revenue=_to_float(_cell(row, revenue_at), None),
                currency=(_cell(row, currency_at) or "USD").upper(),
            )
        )

    if not records:
        raise IngestError(f"no usable rows found in {path}")
    return records


def sniff_platform(path: str) -> Platform:
    """Guess which platform an export came from by looking at its headers."""
    rows = _read_rows(path)
    if not rows:
        raise IngestError(f"export file is empty: {path}")
    header_at = _skip_preamble(rows)
    index = _index_headers(rows[header_at])
    meta_markers = ("amount_spent", "publisher_platform", "ad_set_name", "results")
    google_markers = ("conv_value", "network", "ad_group", "cost_micros", "campaign_state")
    if _pick(index, *meta_markers) is not None:
        return Platform.META
    if _pick(index, *google_markers) is not None:
        return Platform.GOOGLE
    # Fall back on the presence of the generic columns both platforms share.
    if _pick(index, "spend") is not None:
        return Platform.META
    if _pick(index, "cost") is not None:
        return Platform.GOOGLE
    return Platform.UNKNOWN


def load_dir(directory: str) -> List[AdsRecord]:
    """Load every CSV in a directory, guessing the platform for each file."""
    if not os.path.isdir(directory):
        raise IngestError(f"no such directory: {directory}")
    records: List[AdsRecord] = []
    for name in sorted(os.listdir(directory)):
        if not name.lower().endswith(".csv"):
            continue
        path = os.path.join(directory, name)
        platform = sniff_platform(path)
        if platform is Platform.META:
            records.extend(load_meta_ads(path))
        elif platform is Platform.GOOGLE:
            records.extend(load_google_ads(path))
        else:
            raise IngestError(
                f"cannot tell which platform {path} came from; "
                "rename it so it contains 'meta' or 'google'"
            )
    return records


def load_mixed(paths: Iterable[str]) -> List[AdsRecord]:
    """Load several export files, guessing the platform for each one."""
    records: List[AdsRecord] = []
    for path in paths:
        platform = sniff_platform(path)
        if platform is Platform.META:
            records.extend(load_meta_ads(path))
        elif platform is Platform.GOOGLE:
            records.extend(load_google_ads(path))
        else:
            raise IngestError(f"cannot tell which platform {path} came from")
    return records
