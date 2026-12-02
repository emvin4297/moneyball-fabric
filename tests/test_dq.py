import pandas as pd
import pytest

from moneyball_fabric.dq import (
    expect_column_not_null,
    expect_column_unique,
    expect_column_values_between,
    expect_foreign_key,
    run_gold_quality_suite,
)


def test_not_null_and_unique():
    frame = pd.DataFrame({"player_id": [1, 2, 2]})
    unique = expect_column_unique(frame, "player_id", "dim_player")
    assert unique.success is False
    assert unique.n_failed == 1
    nn = expect_column_not_null(pd.DataFrame({"player_id": [1, None]}), "player_id", "dim_player")
    assert nn.success is False
    assert nn.n_failed == 1


def test_range_and_fk():
    vals = pd.DataFrame({"age": [18, 22, 99], "market_value_in_eur": [1, 2, 3]})
    rng = expect_column_values_between(vals, "age", "fact", min_value=14, max_value=50)
    assert rng.n_failed == 1
    fact = pd.DataFrame({"player_id": [1, 9]})
    dim = pd.DataFrame({"player_id": [1, 2]})
    fk = expect_foreign_key(fact, "player_id", dim, "player_id", "fact")
    assert fk.n_failed == 1


def test_gold_suite_on_synthetic(bronze):
    from moneyball_fabric.gold import build_gold_star_schema
    from moneyball_fabric.silver import build_silver_tables

    silver = build_silver_tables(bronze, top5_only=True)
    gold = build_gold_star_schema(silver)
    results = run_gold_quality_suite(gold)
    assert not results.empty
    assert results["check_name"].str.contains("unique|null|between|foreign", regex=True).any()
    failed = results.loc[~results["success"]]
    assert failed.empty, failed.to_dict(orient="records")
