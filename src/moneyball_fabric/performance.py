"""Per-90 rates and per-season performance aggregates from appearances + games."""

from __future__ import annotations

import numpy as np
import pandas as pd

from collections.abc import Sequence

from moneyball_fabric.config import TOP5_COMPETITION_IDS


def per_90(stat: pd.Series | np.ndarray | float, minutes: pd.Series | np.ndarray | float):
    """Return stat * 90 / minutes, NaN when minutes are missing or not positive."""
    stat_arr = np.asarray(stat, dtype="float64")
    minutes_arr = np.asarray(minutes, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(minutes_arr > 0, stat_arr * 90.0 / minutes_arr, np.nan)
    if np.ndim(out) == 0:
        return float(out) if not np.isnan(out) else np.nan
    return out


def add_per90_columns(
    frame: pd.DataFrame,
    minutes_col: str = "minutes",
    stat_cols: tuple[str, ...] = ("goals", "assists", "yellow_cards", "red_cards"),
) -> pd.DataFrame:
    out = frame.copy()
    minutes = pd.to_numeric(out[minutes_col], errors="coerce")
    for col in stat_cols:
        if col not in out.columns:
            continue
        out[f"{col}_per90"] = per_90(pd.to_numeric(out[col], errors="coerce"), minutes)
    return out


def aggregate_season_stats(
    appearances: pd.DataFrame,
    games: pd.DataFrame,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Aggregate player–season–club–competition performance.

    Appearance share = appearances / club games in that competition season.
    Per-90 rates use summed minutes as the denominator.
    """
    apps = appearances.copy()
    gms = games.copy()
    apps["date"] = pd.to_datetime(apps["date"], errors="coerce")
    gms["date"] = pd.to_datetime(gms["date"], errors="coerce")

    if "season" not in gms.columns:
        from moneyball_fabric.dates import add_season_from_date

        gms = add_season_from_date(gms, "date", "season")
    gms["season"] = pd.to_numeric(gms["season"], errors="coerce").astype("Int64")

    scope = tuple(competition_ids) if competition_ids is not None else (
        TOP5_COMPETITION_IDS if top5_only else None
    )
    if scope is not None:
        apps = apps[apps["competition_id"].isin(scope)]
        gms = gms[gms["competition_id"].isin(scope)]

    games_slim = gms[["game_id", "season", "competition_id"]].drop_duplicates("game_id")
    joined = apps.merge(games_slim, on="game_id", how="inner", suffixes=("", "_game"))
    if "competition_id_game" in joined.columns:
        joined["competition_id"] = joined["competition_id"].fillna(joined["competition_id_game"])

    for col in ("goals", "assists", "yellow_cards", "red_cards", "minutes_played"):
        joined[col] = pd.to_numeric(joined[col], errors="coerce").fillna(0)

    count_col = "appearance_id" if "appearance_id" in joined.columns else "game_id"
    name_col = "player_name" if "player_name" in joined.columns else "player_id"
    grouped = (
        joined.groupby(
            ["player_id", "season", "competition_id", "player_club_id"],
            dropna=False,
            as_index=False,
        )
        .agg(
            appearances=(count_col, "nunique"),
            minutes=("minutes_played", "sum"),
            goals=("goals", "sum"),
            assists=("assists", "sum"),
            yellow_cards=("yellow_cards", "sum"),
            red_cards=("red_cards", "sum"),
            player_name=(name_col, "first"),
        )
        .rename(columns={"player_club_id": "club_id"})
    )

    home = gms.rename(columns={"home_club_id": "club_id"})[["club_id", "season", "competition_id", "game_id"]]
    away = gms.rename(columns={"away_club_id": "club_id"})[["club_id", "season", "competition_id", "game_id"]]
    club_games = pd.concat([home, away], ignore_index=True)
    team_games = (
        club_games.groupby(["club_id", "season", "competition_id"], dropna=False, as_index=False)[
            "game_id"
        ]
        .nunique()
        .rename(columns={"game_id": "team_games"})
    )

    out = grouped.merge(team_games, on=["club_id", "season", "competition_id"], how="left")
    out["appearance_share"] = np.where(
        out["team_games"].fillna(0) > 0,
        out["appearances"] / out["team_games"],
        np.nan,
    )
    out = add_per90_columns(
        out,
        minutes_col="minutes",
        stat_cols=("goals", "assists", "yellow_cards", "red_cards"),
    )
    out["cards_per90"] = per_90(out["yellow_cards"] + out["red_cards"], out["minutes"])
    out["season"] = out["season"].astype("Int64")
    return out
