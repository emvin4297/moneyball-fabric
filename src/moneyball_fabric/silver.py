"""Silver transforms: types, ages, fee coding, Top-5 scope, season stats."""

from __future__ import annotations

from typing import Any

import pandas as pd

from moneyball_fabric.config import TOP5_COMPETITION_IDS, TOP5_LEAGUES
from moneyball_fabric.dates import (
    add_age_at,
    add_incompleteness_flags,
    add_season_from_date,
    parse_transfer_season,
)
from moneyball_fabric.fees import add_fee_class_columns
from moneyball_fabric.performance import aggregate_season_stats


def _datetime_cols(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    out = frame.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce")
    return out


def _numeric_cols(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    out = frame.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def clean_competitions(competitions: pd.DataFrame) -> pd.DataFrame:
    out = competitions.copy()
    out["is_top5_domestic"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
    out["league_name"] = out["competition_id"].map(TOP5_LEAGUES)
    return out


def clean_clubs(clubs: pd.DataFrame, top5_only: bool = False) -> pd.DataFrame:
    out = _numeric_cols(
        clubs,
        (
            "club_id",
            "squad_size",
            "stadium_seats",
            "last_season",
            "national_team_players",
            "total_market_value",
            "average_age",
            "foreigners_percentage",
        ),
    )
    out["is_top5_club"] = out["domestic_competition_id"].isin(TOP5_COMPETITION_IDS)
    if top5_only:
        out = out[out["is_top5_club"]].copy()
    return out


def clean_players(players: pd.DataFrame, top5_only: bool = False) -> pd.DataFrame:
    out = _datetime_cols(players, ("date_of_birth", "contract_expiration_date"))
    out = _numeric_cols(
        out,
        (
            "player_id",
            "current_club_id",
            "height_in_cm",
            "market_value_in_eur",
            "highest_market_value_in_eur",
            "international_caps",
            "international_goals",
            "last_season",
        ),
    )
    out["international_caps"] = out["international_caps"].fillna(0)
    out["international_goals"] = out["international_goals"].fillna(0)
    out["is_top5_current_club"] = out["current_club_domestic_competition_id"].isin(
        TOP5_COMPETITION_IDS
    )
    if top5_only:
        out = out[out["is_top5_current_club"]].copy()
    return out


def clean_valuations(
    valuations: pd.DataFrame,
    players: pd.DataFrame,
    top5_only: bool = True,
) -> pd.DataFrame:
    out = _datetime_cols(valuations, ("date",))
    out = _numeric_cols(out, ("player_id", "current_club_id", "market_value_in_eur"))
    out = add_season_from_date(out, "date", "season")
    player_cols = [
        "player_id",
        "name",
        "date_of_birth",
        "position",
        "sub_position",
        "international_caps",
        "international_goals",
    ]
    extras = [c for c in player_cols if c in players.columns]
    out = out.merge(players[extras].drop_duplicates("player_id"), on="player_id", how="left")
    if "date_of_birth" in out.columns:
        out = add_age_at(out, "date_of_birth", "date", "age_at_valuation")
        out["age_sq"] = out["age_at_valuation"] ** 2
    out["is_top5"] = out["player_club_domestic_competition_id"].isin(TOP5_COMPETITION_IDS)
    if top5_only:
        out = out[out["is_top5"]].copy()
    out["league"] = out["player_club_domestic_competition_id"]
    return out


def clean_transfers(
    transfers: pd.DataFrame,
    players: pd.DataFrame,
    clubs: pd.DataFrame,
    top5_only: bool = True,
) -> pd.DataFrame:
    out = _datetime_cols(transfers, ("transfer_date",))
    out = _numeric_cols(
        out, ("player_id", "from_club_id", "to_club_id", "transfer_fee", "market_value_in_eur")
    )
    out = add_fee_class_columns(out, "transfer_fee")
    out = add_incompleteness_flags(out, "transfer_date")
    out["season"] = out["transfer_season"].map(parse_transfer_season).astype("Int64")
    derived = add_season_from_date(out[["transfer_date"]].copy(), "transfer_date", "season_from_date")
    out["season"] = out["season"].fillna(derived["season_from_date"])

    player_cols = [c for c in ("player_id", "date_of_birth", "position") if c in players.columns]
    out = out.merge(players[player_cols].drop_duplicates("player_id"), on="player_id", how="left")
    if "date_of_birth" in out.columns:
        out = add_age_at(out, "date_of_birth", "transfer_date", "age_at_transfer")

    club_lookup = clubs[["club_id", "domestic_competition_id"]].drop_duplicates("club_id")
    out = out.merge(
        club_lookup.rename(
            columns={"club_id": "from_club_id", "domestic_competition_id": "from_competition_id"}
        ),
        on="from_club_id",
        how="left",
    )
    out = out.merge(
        club_lookup.rename(
            columns={"club_id": "to_club_id", "domestic_competition_id": "to_competition_id"}
        ),
        on="to_club_id",
        how="left",
    )
    out["is_top5_from"] = out["from_competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_top5_to"] = out["to_competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_top5_transfer"] = out["is_top5_from"] | out["is_top5_to"]
    if top5_only:
        out = out[out["is_top5_transfer"]].copy()
    out["transfer_id"] = (
        out["player_id"].astype("Int64").astype(str)
        + "|"
        + out["transfer_date"].dt.strftime("%Y-%m-%d").fillna("na")
        + "|"
        + out["from_club_id"].astype("Int64").astype(str)
        + "|"
        + out["to_club_id"].astype("Int64").astype(str)
    )
    return out


def clean_games(games: pd.DataFrame, top5_only: bool = True) -> pd.DataFrame:
    out = _datetime_cols(games, ("date",))
    out = _numeric_cols(
        out,
        (
            "game_id",
            "season",
            "home_club_id",
            "away_club_id",
            "home_club_goals",
            "away_club_goals",
            "attendance",
        ),
    )
    out["is_top5"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
    if top5_only:
        out = out[out["is_top5"]].copy()
    return out


def clean_appearances(appearances: pd.DataFrame, top5_only: bool = True) -> pd.DataFrame:
    out = _datetime_cols(appearances, ("date",))
    out = _numeric_cols(
        out,
        (
            "player_id",
            "game_id",
            "player_club_id",
            "yellow_cards",
            "red_cards",
            "goals",
            "assists",
            "minutes_played",
        ),
    )
    out["is_top5"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
    if top5_only:
        out = out[out["is_top5"]].copy()
    return out


def build_silver_tables(bronze: dict[str, pd.DataFrame], top5_only: bool = True) -> dict[str, Any]:
    """Build analytical Silver tables. Full raw copies stay in Bronze."""
    competitions = clean_competitions(bronze["competitions"])
    clubs = clean_clubs(bronze["clubs"], top5_only=False)
    players = clean_players(bronze["players"], top5_only=False)
    games = clean_games(bronze["games"], top5_only=top5_only)
    appearances = clean_appearances(bronze["appearances"], top5_only=top5_only)
    valuations = clean_valuations(bronze["player_valuations"], players, top5_only=top5_only)
    transfers = clean_transfers(bronze["transfers"], players, clubs, top5_only=top5_only)
    season_stats = aggregate_season_stats(appearances, games, top5_only=top5_only)

    if top5_only:
        clubs_out = clean_clubs(bronze["clubs"], top5_only=True)
        player_ids = set(valuations["player_id"]).union(season_stats["player_id"]).union(
            transfers["player_id"]
        )
        players_out = players[players["player_id"].isin(player_ids)].copy()
        competitions_out = competitions[competitions["is_top5_domestic"]].copy()
    else:
        clubs_out = clubs
        players_out = players
        competitions_out = competitions

    return {
        "silver_competitions": competitions_out,
        "silver_clubs": clubs_out,
        "silver_players": players_out,
        "silver_player_valuations": valuations,
        "silver_transfers": transfers,
        "silver_games": games,
        "silver_appearances": appearances,
        "silver_player_season_stats": season_stats,
        "silver_competitions_all": competitions,
        "silver_clubs_all": clubs,
        "silver_players_all": players,
    }
