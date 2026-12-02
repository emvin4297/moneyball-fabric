import pandas as pd

from moneyball_fabric.roi import build_transfers_roi, roi_summary


def test_transfer_roi_12_and_24_months():
    transfers = pd.DataFrame(
        {
            "player_id": [1, 1],
            "transfer_date": pd.to_datetime(["2022-07-01", "2023-07-01"]),
            "transfer_fee": [10_000_000.0, 0.0],
            "fee_class": ["paid", "free"],
            "from_club_id": [10, 20],
            "to_club_id": [20, 30],
            "from_competition_id": ["L2", "GB1"],
            "to_competition_id": ["GB1", "GB1"],
        }
    )
    valuations = pd.DataFrame(
        {
            "player_id": [1, 1, 1, 1],
            "date": pd.to_datetime(["2022-06-01", "2023-06-01", "2024-06-15", "2025-06-15"]),
            "market_value_in_eur": [8_000_000.0, 12_000_000.0, 15_000_000.0, 9_000_000.0],
        }
    )
    roi = build_transfers_roi(transfers, valuations)
    assert len(roi) == 1
    row = roi.iloc[0]
    assert row["mv_12m"] == 12_000_000.0
    assert abs(row["roi_12m_pct"] - 0.2) < 1e-9
    assert row["mv_24m"] == 15_000_000.0
    assert abs(row["roi_24m_pct"] - 0.5) < 1e-9
    summary = roi_summary(roi)
    assert summary["n_paid"] == 1
    assert summary["n_with_12m"] == 1
    assert summary["n_with_24m"] == 1


def test_roi_ignores_valuations_before_transfer():
    transfers = pd.DataFrame(
        {
            "player_id": [7],
            "transfer_date": pd.to_datetime(["2024-07-01"]),
            "transfer_fee": [5_000_000.0],
            "fee_class": ["paid"],
            "from_club_id": [1],
            "to_club_id": [2],
        }
    )
    valuations = pd.DataFrame(
        {
            "player_id": [7, 7],
            "date": pd.to_datetime(["2023-01-01", "2024-01-01"]),
            "market_value_in_eur": [4_000_000.0, 4_500_000.0],
        }
    )
    roi = build_transfers_roi(transfers, valuations)
    assert len(roi) == 1
    assert pd.isna(roi.iloc[0]["mv_12m"])
