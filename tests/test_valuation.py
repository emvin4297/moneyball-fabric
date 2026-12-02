import numpy as np
import pandas as pd

from moneyball_fabric.ols import train_ols
from moneyball_fabric.splits import SPLIT_TRAIN, SPLIT_VALID, temporal_split
from moneyball_fabric.trees import train_tree
from moneyball_fabric.valuation import (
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
