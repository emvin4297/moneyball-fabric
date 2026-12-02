import numpy as np
import pandas as pd
import pytest

from moneyball_fabric.fees import (
    FEE_FREE,
    FEE_PAID,
    FEE_UNKNOWN,
    add_fee_class_columns,
    classify_transfer_fee,
)
from moneyball_fabric.quality import DataQualityError, assert_fee_coding
from moneyball_fabric.silver import clean_transfers


def test_classify_null_vs_zero_vs_paid():
    assert classify_transfer_fee(None) == FEE_UNKNOWN
    assert classify_transfer_fee(np.nan) == FEE_UNKNOWN
    assert classify_transfer_fee("") == FEE_UNKNOWN
    assert classify_transfer_fee(0) == FEE_FREE
    assert classify_transfer_fee(0.0) == FEE_FREE
    assert classify_transfer_fee(1) == FEE_PAID
    assert classify_transfer_fee(25_000_000) == FEE_PAID


def test_negative_fee_rejected():
    with pytest.raises(ValueError):
        classify_transfer_fee(-1)


def test_vectorized_fee_flags_keep_null_distinct_from_zero():
    frame = pd.DataFrame({"transfer_fee": [None, 0.0, 12_000_000, np.nan]})
    out = add_fee_class_columns(frame)
    assert list(out["fee_class"]) == [FEE_UNKNOWN, FEE_FREE, FEE_PAID, FEE_UNKNOWN]
    assert list(out["is_unknown_fee"]) == [True, False, False, True]
    assert list(out["is_free_transfer"]) == [False, True, False, False]
    assert list(out["is_paid_transfer"]) == [False, False, True, False]
    assert_fee_coding(out)


def test_clean_transfers_fee_coding(transfers, players, clubs):
    out = clean_transfers(transfers, players, clubs, top5_only=True)
    paid = out[out["is_paid_transfer"]]
    free = out[out["is_free_transfer"]]
    unknown = out[out["is_unknown_fee"]]
    assert (paid["transfer_fee"] > 0).all()
    assert (free["transfer_fee"] == 0).all()
    assert unknown["transfer_fee"].isna().all()
    assert_fee_coding(out)


def test_assert_fee_coding_detects_mismatch():
    bad = pd.DataFrame({"transfer_fee": [0.0], "fee_class": [FEE_PAID]})
    with pytest.raises(DataQualityError):
        assert_fee_coding(bad)
