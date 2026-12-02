import numpy as np
import pandas as pd

from moneyball_fabric.ols import train_ols
from moneyball_fabric.splits import SPLIT_TRAIN, SPLIT_VALID, temporal_split
from moneyball_fabric.trees import train_tree
from moneyball_fabric.valuation import (
    attach_paid_transfer_diagnostics,
    build_fair_value_table,
    evaluate_paid_transfers,
    residual_log_std,
    undervalued_zscore,
    valuation_gap_eur,
    valuation_gap_pct,
)
from tests.conftest import make_ols_population


def test_gap_and_zscore_math():
    market = np.array([10.0, 20.0, 40.0])
    fair = np.array([12.0, 20.0, 30.0])
    np.testing.assert_allclose(valuation_gap_eur(market, fair), [2.0, 0.0, -10.0])
    np.testing.assert_allclose(valuation_gap_pct(market, fair), [0.2, 0.0, -0.25])

    std = 0.5
    z = undervalued_zscore(market, fair, std)
    expected = (np.log(fair) - np.log(market)) / std
    np.testing.assert_allclose(z, expected)
    assert z[0] > 0  # undervalued
    assert z[2] < 0  # overvalued


def test_gap_pct_undefined_for_zero_market():
    assert np.isnan(valuation_gap_pct(np.array([0.0]), np.array([10.0]))[0])


def test_paid_transfer_asof_when_dates_are_not_ordered_by_player():
    """pandas 3 requires the as-of key to be globally sorted, not only within `by`."""
    fair = pd.DataFrame(
        {
            "player_id": [2, 1],
            "date": pd.to_datetime(["2024-01-01", "2023-06-01"]),
            "fair_value_tree_eur": [8_000_000.0, 5_000_000.0],
            "market_value_in_eur": [7_000_000.0, 4_000_000.0],
            "model_version": ["t", "t"],
        }
    )
    transfers = pd.DataFrame(
        {
            "player_id": [1, 2],
            "transfer_date": pd.to_datetime(["2023-07-01", "2024-02-01"]),
            "transfer_fee": [4_500_000.0, 9_000_000.0],
            "fee_class": ["paid", "paid"],
        }
    )
    paid = evaluate_paid_transfers(transfers, fair)
    assert len(paid) == 2
    by_player = paid.set_index("player_id")
    assert by_player.loc[1, "fair_value_tree_eur"] == 5_000_000.0
    assert by_player.loc[2, "fair_value_tree_eur"] == 8_000_000.0


def test_fair_value_table_and_paid_transfer_eval():
    population = make_ols_population(n_per_season=100, noise=0.08, seed=11)
    splits = temporal_split(population)
    ols = train_ols(splits[SPLIT_TRAIN])
    tree = train_tree(splits[SPLIT_TRAIN], random_state=11)
    train_pred = ols.predict_log(splits[SPLIT_TRAIN])
    std = residual_log_std(splits[SPLIT_TRAIN]["log_market_value"].to_numpy(), train_pred)

    table = build_fair_value_table(
        splits[SPLIT_VALID],
        ols,
        tree,
        ols_log_std=std,
        tree_log_std=std,
        model_version="test-1",
    )
    assert "fair_value_ols_eur" in table.columns
    assert "fair_value_tree_eur" in table.columns
    assert "undervalued_zscore" in table.columns
    np.testing.assert_allclose(
        table["valuation_gap_tree_eur"],
        table["fair_value_tree_eur"] - table["market_value_in_eur"],
    )
    assert (table["model_version"] == "test-1").all()

    transfers = pd.DataFrame(
        {
            "player_id": table["player_id"].head(5).to_list(),
            "transfer_date": pd.to_datetime(table["date"].head(5)) + pd.Timedelta(days=10),
            "transfer_fee": [1_000_000, 2_000_000, 3_000_000, 4_000_000, 5_000_000],
            "fee_class": ["paid"] * 5,
        }
    )
    paid = evaluate_paid_transfers(transfers, table)
    assert not paid.empty
    assert "transfer_surplus_eur" in paid.columns
    np.testing.assert_allclose(
        paid["transfer_surplus_eur"],
        paid["fair_value_tree_eur"] - paid["transfer_fee"],
    )


def test_attach_paid_transfer_diagnostics_uses_eval_mae_on_tree_test():
    diag = pd.DataFrame(
        {
            "model_name": ["xgboost", "lightgbm", "ols"],
            "split_name": ["test", "train", "test"],
            "mae_eur": [1.0, 2.0, 3.0],
        }
    )
    paid = pd.DataFrame({"abs_error_eur": [100.0, 300.0]})
    out = attach_paid_transfer_diagnostics(diag, paid)
    assert out.loc[0, "paid_transfer_mae_eur"] == 200.0
    assert out.loc[0, "paid_transfer_n"] == 2
    assert pd.isna(out.loc[1, "paid_transfer_mae_eur"])
    assert pd.isna(out.loc[2, "paid_transfer_mae_eur"])
    empty = attach_paid_transfer_diagnostics(diag, pd.DataFrame())
    assert "paid_transfer_mae_eur" in empty.columns
    assert empty["paid_transfer_mae_eur"].isna().all()
