import pandas as pd
import pytest

from moneyball_fabric.features import add_lagged_season_features
from moneyball_fabric.splits import (
    SPLIT_TEST,
    SPLIT_TRAIN,
    SPLIT_VALID,
    assert_no_temporal_leakage,
    temporal_split,
)


def test_temporal_split_bounds():
    frame = pd.DataFrame({"season": [2021, 2023, 2024, 2025, 2026], "player_id": range(5)})
    splits = temporal_split(frame)
    assert set(splits[SPLIT_TRAIN]["season"]) == {2021, 2023}
    assert set(splits[SPLIT_VALID]["season"]) == {2024}
    assert set(splits[SPLIT_TEST]["season"]) == {2025}


def test_assert_rejects_future_rows_in_train():
    splits = {
        SPLIT_TRAIN: pd.DataFrame({"season": [2024], "player_id": [1], "date": ["2024-01-01"]}),
        SPLIT_VALID: pd.DataFrame({"season": [2024], "player_id": [2], "date": ["2024-09-01"]}),
        SPLIT_TEST: pd.DataFrame({"season": [2025], "player_id": [3], "date": ["2025-09-01"]}),
    }
    with pytest.raises(AssertionError, match="Train max season"):
        assert_no_temporal_leakage(splits)


def test_assert_rejects_overlapping_keys():
    key = {"player_id": [1], "date": ["2024-09-01"], "season": [2024]}
    splits = {
        SPLIT_TRAIN: pd.DataFrame({"player_id": [1], "date": ["2023-01-01"], "season": [2022]}),
        SPLIT_VALID: pd.DataFrame(key),
        SPLIT_TEST: pd.DataFrame(key) | pd.DataFrame({"season": [2025]}),
    }
    # overlapping (player_id, date) between valid and test
    splits[SPLIT_TEST] = pd.DataFrame(
        {"player_id": [1], "date": ["2024-09-01"], "season": [2025]}
    )
    with pytest.raises(AssertionError, match="overlap"):
        assert_no_temporal_leakage(splits)


def test_lagged_features_are_strictly_prior_season(bronze):
    from moneyball_fabric.silver import build_silver_tables

    silver = build_silver_tables(bronze, top5_only=True)
    featured = add_lagged_season_features(
        silver["silver_player_valuations"], silver["silver_player_season_stats"]
    )
    both = featured.dropna(subset=["lag_season", "season"])
    assert (both["lag_season"] + 1 == both["season"]).all()
    splits = temporal_split(featured)
    assert_no_temporal_leakage(splits)


def test_lag_leakage_detector():
    splits = {
        SPLIT_TRAIN: pd.DataFrame(
            {
                "player_id": [1],
                "date": ["2023-01-01"],
                "season": [2023],
                "lag_season": [2023],
            }
        ),
        SPLIT_VALID: pd.DataFrame(
            {"player_id": [2], "date": ["2024-01-01"], "season": [2024], "lag_season": [2023]}
        ),
        SPLIT_TEST: pd.DataFrame(
            {"player_id": [3], "date": ["2025-01-01"], "season": [2025], "lag_season": [2024]}
        ),
    }
    with pytest.raises(AssertionError, match="lagged season"):
        assert_no_temporal_leakage(splits)
