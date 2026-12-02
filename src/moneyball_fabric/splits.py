"""Strict temporal train / validation / test split (no future leakage)."""

from __future__ import annotations

import pandas as pd

from moneyball_fabric.config import TEST_SEASON, TRAIN_SEASON_MAX, VALID_SEASON

SPLIT_TRAIN = "train"
SPLIT_VALID = "validation"
SPLIT_TEST = "test"
SPLIT_OTHER = "other"


def split_name_from_season(season: float | int | None) -> str:
    if season is None or pd.isna(season):
        return SPLIT_OTHER
    year = int(season)
    if year <= TRAIN_SEASON_MAX:
        return SPLIT_TRAIN
    if year == VALID_SEASON:
        return SPLIT_VALID
    if year == TEST_SEASON:
        return SPLIT_TEST
    return SPLIT_OTHER


def add_split_column(frame: pd.DataFrame, season_col: str = "season") -> pd.DataFrame:
    out = frame.copy()
    out["split_name"] = out[season_col].map(split_name_from_season)
    return out


def temporal_split(
    frame: pd.DataFrame, season_col: str = "season"
) -> dict[str, pd.DataFrame]:
    tagged = add_split_column(frame, season_col)
    return {
        SPLIT_TRAIN: tagged[tagged["split_name"] == SPLIT_TRAIN].copy(),
        SPLIT_VALID: tagged[tagged["split_name"] == SPLIT_VALID].copy(),
        SPLIT_TEST: tagged[tagged["split_name"] == SPLIT_TEST].copy(),
    }


def assert_no_temporal_leakage(
    splits: dict[str, pd.DataFrame],
    *,
    season_col: str = "season",
    lag_season_col: str = "lag_season",
    key_cols: tuple[str, ...] = ("player_id", "date"),
) -> None:
    """Raise AssertionError if the temporal contract is violated.

    Contract:
    - train seasons <= 2023, validation == 2024, test == 2025
    - no shared observation keys across splits
    - lagged performance season is strictly before the valuation season
    """
    train = splits[SPLIT_TRAIN]
    valid = splits[SPLIT_VALID]
    test = splits[SPLIT_TEST]

    if not train.empty and train[season_col].max() > TRAIN_SEASON_MAX:
        raise AssertionError(
            f"Train max season {train[season_col].max()} exceeds {TRAIN_SEASON_MAX}"
        )
    if not valid.empty and set(valid[season_col].dropna().astype(int).unique()) - {VALID_SEASON}:
        raise AssertionError(f"Validation seasons must equal {VALID_SEASON}")
    if not test.empty and set(test[season_col].dropna().astype(int).unique()) - {TEST_SEASON}:
        raise AssertionError(f"Test seasons must equal {TEST_SEASON}")

    if not train.empty and not valid.empty:
        if train[season_col].max() >= valid[season_col].min():
            raise AssertionError("Train seasons overlap or follow validation seasons")
    if not valid.empty and not test.empty:
        if valid[season_col].max() >= test[season_col].min():
            raise AssertionError("Validation seasons overlap or follow test seasons")

    present_keys = [c for c in key_cols if all(c in part.columns for part in splits.values())]
    if present_keys:
        sets = []
        for part in (train, valid, test):
            if part.empty:
                sets.append(set())
            else:
                sets.append(set(map(tuple, part[present_keys].itertuples(index=False, name=None))))
        if sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2]:
            raise AssertionError("Observation keys overlap across temporal splits")

    for name, part in splits.items():
        if part.empty or lag_season_col not in part.columns:
            continue
        both = part[[season_col, lag_season_col]].dropna()
        leaked = both[both[lag_season_col] >= both[season_col]]
        if not leaked.empty:
            raise AssertionError(
                f"{name}: lagged season is not strictly before valuation season "
                f"({len(leaked)} rows)"
            )
