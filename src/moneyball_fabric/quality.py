"""Data-quality assertions used by notebooks and tests."""

from __future__ import annotations

import pandas as pd

from moneyball_fabric.config import TOP5_COMPETITION_IDS
from moneyball_fabric.fees import FEE_FREE, FEE_PAID, FEE_UNKNOWN


class DataQualityError(AssertionError):
    """Raised when a pipeline assertion fails."""


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise DataQualityError(message)


def assert_fee_coding(transfers: pd.DataFrame, fee_col: str = "transfer_fee") -> None:
    fee = pd.to_numeric(transfers[fee_col], errors="coerce")
    cls = transfers["fee_class"]
    _check(set(cls.unique()) <= {FEE_UNKNOWN, FEE_FREE, FEE_PAID}, "Unexpected fee_class values")
    _check(bool((cls[fee.isna()] == FEE_UNKNOWN).all()), "Null fees must be classed unknown")
    _check(bool((cls[fee.eq(0)] == FEE_FREE).all()), "Zero fees must be classed free")
    _check(bool((cls[fee.gt(0)] == FEE_PAID).all()), "Positive fees must be classed paid")
    _check(bool((~fee.lt(0).fillna(False)).all()), "Negative transfer fees are invalid")


def assert_top5_scope(frame: pd.DataFrame, competition_col: str) -> None:
    values = set(frame[competition_col].dropna().unique())
    _check(values <= set(TOP5_COMPETITION_IDS), f"{competition_col} contains non Top-5 ids: {values}")


def assert_positive_market_values(frame: pd.DataFrame, col: str = "market_value_in_eur") -> None:
    values = pd.to_numeric(frame[col], errors="coerce")
    _check(bool((values.dropna() > 0).all()), f"{col} must be positive when present")


def assert_age_bounds(
    frame: pd.DataFrame, col: str, low: float = 14.0, high: float = 50.0
) -> None:
    age = pd.to_numeric(frame[col], errors="coerce")
    bad = age.dropna()[(age.dropna() < low) | (age.dropna() > high)]
    _check(bad.empty, f"{col} has {len(bad)} values outside [{low}, {high}]")


def assert_bronze_not_filtered(bronze_table: pd.DataFrame, silver_table: pd.DataFrame) -> None:
    _check(
        len(bronze_table) >= len(silver_table),
        "Silver must not be larger than the unfiltered Bronze source",
    )
