"""Feature engineering for fair-value models (lagged season performance)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from moneyball_fabric.config import (
    INTERACTION_FEATURE_COLUMNS,
    MODEL_LOG_TARGET_COL,
    MODEL_TARGET_COL,
)
from moneyball_fabric.splits import add_split_column


def add_lagged_season_features(
    valuations: pd.DataFrame,
    season_stats: pd.DataFrame,
) -> pd.DataFrame:
    """Attach *previous* season performance to each valuation row.

    Stats are aggregated to player–season (sum across clubs/competitions) and
    then shifted by one season so they cannot leak the contemporaneous year.
    """
    stats = season_stats.copy()
    stats["season"] = pd.to_numeric(stats["season"], errors="coerce")
    agg = (
        stats.groupby(["player_id", "season"], dropna=False, as_index=False)
        .agg(
            minutes=("minutes", "sum"),
            goals=("goals", "sum"),
            assists=("assists", "sum"),
            appearances=("appearances", "sum"),
            team_games=("team_games", "sum"),
        )
        .sort_values(["player_id", "season"])
    )
    agg["goals_per90"] = np.where(agg["minutes"] > 0, agg["goals"] * 90.0 / agg["minutes"], np.nan)
    agg["assists_per90"] = np.where(
        agg["minutes"] > 0, agg["assists"] * 90.0 / agg["minutes"], np.nan
    )
    agg["appearance_share"] = np.where(
        agg["team_games"] > 0, agg["appearances"] / agg["team_games"], np.nan
    )

    lag_map = {
        "season": "lag_season",
        "minutes": "minutes_lag",
        "goals_per90": "goals_per90_lag",
        "assists_per90": "assists_per90_lag",
        "appearance_share": "appearance_share_lag",
        "appearances": "appearances_lag",
    }
    lagged = agg[["player_id"] + list(lag_map)].rename(columns=lag_map)
    lagged["join_season"] = lagged["lag_season"] + 1

    values = valuations.copy()
    values["season"] = pd.to_numeric(values["season"], errors="coerce")
    if "age" not in values.columns:
        if "age_at_valuation" in values.columns:
            values["age"] = values["age_at_valuation"]
        else:
            values["age"] = np.nan
    values["age_sq"] = values["age"] ** 2

    featured = values.merge(
        lagged,
        left_on=["player_id", "season"],
        right_on=["player_id", "join_season"],
        how="left",
    ).drop(columns=["join_season"], errors="ignore")

    featured["age_x_goals_per90_lag"] = featured["age"] * featured["goals_per90_lag"]
    featured["age_x_minutes_lag"] = featured["age"] * featured["minutes_lag"]
    featured["appearance_share_x_goals_per90_lag"] = (
        featured["appearance_share_lag"] * featured["goals_per90_lag"]
    )

    if MODEL_TARGET_COL in featured.columns:
        mv = pd.to_numeric(featured[MODEL_TARGET_COL], errors="coerce")
        featured[MODEL_TARGET_COL] = mv
        featured[MODEL_LOG_TARGET_COL] = np.where(mv > 0, np.log(mv), np.nan)

    if "league" not in featured.columns and "player_club_domestic_competition_id" in featured.columns:
        featured["league"] = featured["player_club_domestic_competition_id"]
    if "competition_id" not in featured.columns:
        featured["competition_id"] = featured.get("league")
    if "club_id" not in featured.columns and "current_club_id" in featured.columns:
        featured["club_id"] = featured["current_club_id"]

    for col in ("international_caps", "international_goals"):
        if col in featured.columns:
            featured[col] = pd.to_numeric(featured[col], errors="coerce").fillna(0)

    return add_split_column(featured, "season")


def model_ready_frame(featured: pd.DataFrame) -> pd.DataFrame:
    """Drop rows that cannot be used for log-value modeling."""
    required = [MODEL_LOG_TARGET_COL, "age", "league", "position", "minutes_lag"]
    present = [c for c in required if c in featured.columns]
    out = featured.dropna(subset=present).copy()
    out = out[out[MODEL_TARGET_COL] > 0]
    out = out[out["age"].between(15, 45)]
    return out


def align_columns(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = frame.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = 0.0
    return out[columns]


def design_matrix(
    frame: pd.DataFrame,
    *,
    dummy_columns: list[str] | None = None,
    include_interactions: bool = True,
) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """Build a numeric design matrix with position/league dummies.

    When ``dummy_columns`` is provided (inference), missing dummies are filled
    with 0 so train/serve schemas match.
    """
    base = [
        "age",
        "age_sq",
        "minutes_lag",
        "goals_per90_lag",
        "assists_per90_lag",
        "appearance_share_lag",
        "international_caps",
        "international_goals",
    ]
    if include_interactions:
        base.extend(INTERACTION_FEATURE_COLUMNS)

    work = frame.copy()
    for col in base:
        if col not in work.columns:
            work[col] = 0.0
        work[col] = pd.to_numeric(work[col], errors="coerce").fillna(0.0)

    pos = pd.get_dummies(work["position"].fillna("Missing"), prefix="position", dtype=float)
    league = pd.get_dummies(work["league"].fillna("UNK"), prefix="league", dtype=float)
    dummies = pd.concat([pos, league], axis=1)
    if dummy_columns is not None:
        dummies = align_columns(dummies, dummy_columns)
        dummy_list = dummy_columns
    else:
        dummy_list = list(dummies.columns)

    x = pd.concat([work[base].reset_index(drop=True), dummies.reset_index(drop=True)], axis=1)
    y = pd.to_numeric(work[MODEL_LOG_TARGET_COL], errors="coerce").reset_index(drop=True)
    return x, y, dummy_list
