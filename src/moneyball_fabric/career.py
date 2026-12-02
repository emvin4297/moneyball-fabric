"""Career, minutes-efficiency, and availability features from appearances."""

from __future__ import annotations

import numpy as np
import pandas as pd

from moneyball_fabric.performance import per_90


def build_player_career_features(season_stats: pd.DataFrame) -> pd.DataFrame:
    """Player × season career-to-date plus minutes-efficiency / availability.

    Availability = minutes / (team_games × 90). Efficiency = (goals + assists) / 90 minutes.
    Career columns are strictly cumulative up to and including that season.
    """
    work = season_stats.copy()
    work["season"] = pd.to_numeric(work["season"], errors="coerce")
    for col in ("minutes", "goals", "assists", "appearances", "yellow_cards", "red_cards", "team_games"):
        if col not in work.columns:
            work[col] = 0.0
        work[col] = pd.to_numeric(work[col], errors="coerce").fillna(0.0)

    grain = ["player_id", "season"]
    extras = [c for c in ("competition_id", "club_id", "player_name") if c in work.columns]
    grouped = (
        work.groupby(grain, dropna=False, as_index=False)
        .agg(
            minutes=("minutes", "sum"),
            goals=("goals", "sum"),
            assists=("assists", "sum"),
            appearances=("appearances", "sum"),
            yellow_cards=("yellow_cards", "sum"),
            red_cards=("red_cards", "sum"),
            team_games=("team_games", "sum"),
            **({extras[0]: (extras[0], "first")} if extras else {}),
        )
    )
    if "player_name" in work.columns and "player_name" not in grouped.columns:
        names = work.groupby("player_id")["player_name"].first()
        grouped = grouped.merge(names, on="player_id", how="left")

    grouped["minutes_per_appearance"] = np.where(
        grouped["appearances"] > 0, grouped["minutes"] / grouped["appearances"], np.nan
    )
    grouped["availability_rate"] = np.where(
        grouped["team_games"] > 0, grouped["minutes"] / (grouped["team_games"] * 90.0), np.nan
    )
    grouped["goal_involvements"] = grouped["goals"] + grouped["assists"]
    grouped["goal_involvements_per90"] = per_90(grouped["goal_involvements"], grouped["minutes"])
    grouped["goals_per90"] = per_90(grouped["goals"], grouped["minutes"])
    grouped["assists_per90"] = per_90(grouped["assists"], grouped["minutes"])
    grouped["cards_per90"] = per_90(grouped["yellow_cards"] + grouped["red_cards"], grouped["minutes"])
    grouped["availability_rate"] = grouped["availability_rate"].clip(upper=1.0)

    grouped = grouped.sort_values(["player_id", "season"])
    cum_cols = ["minutes", "goals", "assists", "appearances", "yellow_cards", "red_cards"]
    for col in cum_cols:
        grouped[f"career_{col}"] = grouped.groupby("player_id")[col].cumsum()
    grouped["career_goal_involvements"] = grouped["career_goals"] + grouped["career_assists"]
    grouped["career_goals_per90"] = per_90(grouped["career_goals"], grouped["career_minutes"])
    grouped["career_availability_proxy"] = grouped.groupby("player_id")["availability_rate"].transform(
        lambda s: s.expanding().mean()
    )
    return grouped


def attach_career_to_valuations(
    valuations: pd.DataFrame,
    career: pd.DataFrame,
) -> pd.DataFrame:
    """Attach *previous* season career/availability features (no contemporaneous leak)."""
    lag = career.copy()
    lag["join_season"] = pd.to_numeric(lag["season"], errors="coerce") + 1
    keep = [
        "player_id",
        "join_season",
        "minutes",
        "availability_rate",
        "goal_involvements_per90",
        "cards_per90",
        "career_minutes",
        "career_goals",
        "career_assists",
        "career_appearances",
        "career_goals_per90",
        "career_availability_proxy",
    ]
    keep = [c for c in keep if c in lag.columns]
    lagged = lag[keep].rename(
        columns={
            "minutes": "minutes_lag_career",
            "availability_rate": "availability_rate_lag",
            "goal_involvements_per90": "gi_per90_lag",
            "cards_per90": "cards_per90_lag",
            "career_minutes": "career_minutes_lag",
            "career_goals": "career_goals_lag",
            "career_assists": "career_assists_lag",
            "career_appearances": "career_appearances_lag",
            "career_goals_per90": "career_goals_per90_lag",
            "career_availability_proxy": "career_availability_lag",
        }
    )
    values = valuations.copy()
    values["season"] = pd.to_numeric(values["season"], errors="coerce")
    return values.merge(
        lagged,
        left_on=["player_id", "season"],
        right_on=["player_id", "join_season"],
        how="left",
    ).drop(columns=["join_season"], errors="ignore")
