"""Transfer-fee coding: missing/null vs free (0) vs paid (> 0).

Upstream contract from dcaribou/transfermarkt-datasets:
`transfer_fee` is null if unknown, 0 if a free transfer, and > 0 if paid.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

FEE_UNKNOWN = "unknown"
FEE_FREE = "free"
FEE_PAID = "paid"


def _as_float(value: Any) -> float | None:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, str) and value.strip() == "":
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    number = float(value)
    if np.isnan(number):
        return None
    return number


def classify_transfer_fee(fee: Any) -> str:
    """Classify a scalar transfer fee into unknown / free / paid."""
    number = _as_float(fee)
    if number is None:
        return FEE_UNKNOWN
    if number < 0:
        raise ValueError(f"transfer_fee cannot be negative: {fee!r}")
    if number == 0:
        return FEE_FREE
    return FEE_PAID


def add_fee_class_columns(frame: pd.DataFrame, fee_col: str = "transfer_fee") -> pd.DataFrame:
    """Add fee_class plus boolean flags without collapsing null and zero."""
    out = frame.copy()
    fee = pd.to_numeric(out[fee_col], errors="coerce")
    out[fee_col] = fee
    cls = pd.Series(FEE_UNKNOWN, index=out.index, dtype="object")
    cls = cls.mask(fee.eq(0), FEE_FREE)
    cls = cls.mask(fee.gt(0), FEE_PAID)
    out["fee_class"] = cls
    out["is_unknown_fee"] = cls.eq(FEE_UNKNOWN)
    out["is_free_transfer"] = cls.eq(FEE_FREE)
    out["is_paid_transfer"] = cls.eq(FEE_PAID)
    return out
