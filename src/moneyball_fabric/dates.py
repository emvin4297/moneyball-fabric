"""Season calendar, player age, and summer-2026 incompleteness flags."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

from moneyball_fabric.config import (
    SEASON_MONTH_START,
    SNAPSHOT_CUTOFF_DATE,
    SUMMER_2026_WINDOW_END,
    SUMMER_2026_WINDOW_START,
)


def _to_timestamp(value: Any) -> pd.Timestamp | pd.NaT:
    if value is None or value is pd.NA:
        return pd.NaT
    return pd.to_datetime(value, errors="coerce")


def season_start_year(value: Any) -> float:
    """European season start year from a date (July–June). July 2024 → 2024 (2024/25)."""
    ts = _to_timestamp(value)
    if pd.isna(ts):
        return np.nan
    return float(ts.year if ts.month >= SEASON_MONTH_START else ts.year - 1)


def season_label(start_year: Any) -> str | None:
    if start_year is None or (isinstance(start_year, float) and np.isnan(start_year)):
        return None
    year = int(start_year)
    return f"{year}/{str(year + 1)[-2:]}"


def parse_transfer_season(label: Any) -> float:
    """Parse Transfermarkt labels such as '25/26' or '99/00' to season start year."""
    if label is None or (isinstance(label, float) and np.isnan(label)):
        return np.nan
    text = str(label).strip().replace(" ", "")
    if not text or "/" not in text:
        return np.nan
    start = text.split("/", 1)[0]
    try:
        yy = int(start)
    except ValueError:
        return np.nan
    if yy >= 100:
        return float(yy)
    if yy >= 70:
        return float(1900 + yy)
    return float(2000 + yy)


def age_in_years(date_of_birth: Any, at_date: Any) -> float:
    """Age in years using day-count / 365.25 (includes leap years on average)."""
    dob = _to_timestamp(date_of_birth)
    at = _to_timestamp(at_date)
    if pd.isna(dob) or pd.isna(at):
        return np.nan
    return float((at - dob).days / 365.25)


def add_age_at(frame: pd.DataFrame, dob_col: str, date_col: str, out_col: str) -> pd.DataFrame:
    out = frame.copy()
    dob = pd.to_datetime(out[dob_col], errors="coerce")
    at = pd.to_datetime(out[date_col], errors="coerce")
    out[out_col] = (at - dob).dt.days / 365.25
    return out


def add_season_from_date(
    frame: pd.DataFrame, date_col: str, season_col: str = "season"
) -> pd.DataFrame:
    out = frame.copy()
    dates = pd.to_datetime(out[date_col], errors="coerce")
    year = dates.dt.year
    month = dates.dt.month
    season = year.where(month >= SEASON_MONTH_START, year - 1)
    out[season_col] = season.astype("Int64")
    out["season_label"] = out[season_col].map(lambda v: season_label(v) if pd.notna(v) else None)
    return out


def is_incomplete_summer_2026(transfer_date: Any) -> bool:
    """True when the transfer falls in the incomplete 2026 summer window."""
    ts = _to_timestamp(transfer_date)
    if pd.isna(ts):
        return False
    d = ts.date() if isinstance(ts, (pd.Timestamp, datetime)) else ts
    if not isinstance(d, date):
        d = pd.Timestamp(ts).date()
    return SUMMER_2026_WINDOW_START <= d <= SUMMER_2026_WINDOW_END


def is_post_snapshot_cutoff(value: Any) -> bool:
    ts = _to_timestamp(value)
    if pd.isna(ts):
        return False
    return ts.date() > SNAPSHOT_CUTOFF_DATE


def add_incompleteness_flags(
    frame: pd.DataFrame, date_col: str = "transfer_date"
) -> pd.DataFrame:
    out = frame.copy()
    dates = pd.to_datetime(out[date_col], errors="coerce")
    d = dates.dt.date
    out["is_incomplete_summer_2026"] = (d >= SUMMER_2026_WINDOW_START) & (
        d <= SUMMER_2026_WINDOW_END
    )
    out["is_post_snapshot_cutoff"] = d > SNAPSHOT_CUTOFF_DATE
    return out
