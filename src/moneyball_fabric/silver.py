"""Silver transforms: types, ages, fee coding, Top-5 scope, season stats."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pandas as pd

from moneyball_fabric.config import (
    ANALYTICAL_LEAGUES,
    TOP5_COMPETITION_IDS,
    TOP5_LEAGUES,
)
from moneyball_fabric.dates import (
    add_age_at,
    add_incompleteness_flags,
    add_season_from_date,
    parse_transfer_season,
)
from moneyball_fabric.fees import add_fee_class_columns
from moneyball_fabric.performance import aggregate_season_stats


def resolve_scope_ids(
    *,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> tuple[str, ...] | None:
    """Return competition ids to keep, or None for an unfiltered extract."""
    if competition_ids is not None:
        return tuple(competition_ids)
    if top5_only:
        return TOP5_COMPETITION_IDS
    return None


def _in_scope(series: pd.Series, scope_ids: tuple[str, ...] | None) -> pd.Series:
    if scope_ids is None:
        return pd.Series(True, index=series.index)
    return series.isin(scope_ids)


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
    out["is_scouting_domestic"] = out["competition_id"].isin(ANALYTICAL_LEAGUES) & ~out[
        "is_top5_domestic"
    ]
    out["league_name"] = out["competition_id"].map(ANALYTICAL_LEAGUES)
    out["league_name"] = out["league_name"].fillna(out.get("name"))
    return out


def clean_clubs(
    clubs: pd.DataFrame,
    top5_only: bool = False,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_scope_club"] = _in_scope(out["domestic_competition_id"], scope)
    if (top5_only or competition_ids is not None) and scope is not None:
        out = out[out["is_scope_club"]].copy()
    return out


def clean_players(
    players: pd.DataFrame,
    top5_only: bool = False,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_scope_current_club"] = _in_scope(out["current_club_domestic_competition_id"], scope)
    if top5_only and competition_ids is None:
        out = out[out["is_top5_current_club"]].copy()
    elif competition_ids is not None:
        out = out[out["is_scope_current_club"]].copy()
    return out


def clean_valuations(
    valuations: pd.DataFrame,
    players: pd.DataFrame,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_top5"] = out["player_club_domestic_competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_scope"] = _in_scope(out["player_club_domestic_competition_id"], scope)
    if scope is not None:
        out = out[out["is_scope"]].copy()
    out["league"] = out["player_club_domestic_competition_id"]
    league_names = {**TOP5_LEAGUES, **ANALYTICAL_LEAGUES}
    out["league_name"] = out["league"].map(league_names)
    return out


def clean_transfers(
    transfers: pd.DataFrame,
    players: pd.DataFrame,
    clubs: pd.DataFrame,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_top5_from"] = out["from_competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_top5_to"] = out["to_competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_top5_transfer"] = out["is_top5_from"] | out["is_top5_to"]
    out["is_scope_from"] = _in_scope(out["from_competition_id"], scope)
    out["is_scope_to"] = _in_scope(out["to_competition_id"], scope)
    out["is_scope_transfer"] = out["is_scope_from"] | out["is_scope_to"]
    if scope is not None:
        out = out[out["is_scope_transfer"]].copy()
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


def clean_games(
    games: pd.DataFrame,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_top5"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_scope"] = _in_scope(out["competition_id"], scope)
    if scope is not None:
        out = out[out["is_scope"]].copy()
    return out


def clean_appearances(
    appearances: pd.DataFrame,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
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
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    out["is_top5"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
    out["is_scope"] = _in_scope(out["competition_id"], scope)
    if scope is not None:
        out = out[out["is_scope"]].copy()
    return out


def clean_club_games(
    club_games: pd.DataFrame,
    games: pd.DataFrame,
    *,
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
    out = _numeric_cols(
        club_games,
        (
            "game_id",
            "club_id",
            "own_goals",
            "own_position",
            "opponent_id",
            "opponent_goals",
            "opponent_position",
            "is_win",
        ),
    )
    game_cols = [c for c in ("game_id", "competition_id", "season", "date") if c in games.columns]
    out = out.merge(games[game_cols].drop_duplicates("game_id"), on="game_id", how="left")
    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    if "competition_id" in out.columns:
        out["is_top5"] = out["competition_id"].isin(TOP5_COMPETITION_IDS)
        out["is_scope"] = _in_scope(out["competition_id"], scope)
        if scope is not None:
            out = out[out["is_scope"]].copy()
    return out


def build_silver_tables(
    bronze: dict[str, pd.DataFrame],
    top5_only: bool = True,
    competition_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Build analytical Silver tables. Full raw copies stay in Bronze."""
    competitions = clean_competitions(bronze["competitions"])
    clubs = clean_clubs(bronze["clubs"], top5_only=False)
    players = clean_players(bronze["players"], top5_only=False)
    games = clean_games(
        bronze["games"], top5_only=top5_only, competition_ids=competition_ids
    )
    appearances = clean_appearances(
        bronze["appearances"], top5_only=top5_only, competition_ids=competition_ids
    )
    valuations = clean_valuations(
        bronze["player_valuations"],
        players,
        top5_only=top5_only,
        competition_ids=competition_ids,
    )
    transfers = clean_transfers(
        bronze["transfers"],
        players,
        clubs,
        top5_only=top5_only,
        competition_ids=competition_ids,
    )
    season_stats = aggregate_season_stats(
        appearances, games, top5_only=top5_only, competition_ids=competition_ids
    )
    club_games = None
    if "club_games" in bronze:
        club_games = clean_club_games(
            bronze["club_games"],
            games,
            top5_only=top5_only,
            competition_ids=competition_ids,
        )

    scope = resolve_scope_ids(top5_only=top5_only, competition_ids=competition_ids)
    if scope is not None:
        clubs_out = clean_clubs(
            bronze["clubs"], top5_only=False, competition_ids=scope
        )
        player_ids = set(valuations["player_id"]).union(season_stats["player_id"]).union(
            transfers["player_id"]
        )
        players_out = players[players["player_id"].isin(player_ids)].copy()
        competitions_out = competitions[competitions["competition_id"].isin(scope)].copy()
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
        "silver_club_games": club_games if club_games is not None else pd.DataFrame(),
    }
