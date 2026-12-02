"""Direct Lake–ready Gold star schema builders."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from moneyball_fabric.config import (
    SNAPSHOT_CUTOFF,
    TEST_SEASON,
    TOP5_COMPETITION_IDS,
    TOP5_LEAGUES,
    TRAIN_SEASON_MAX,
    VALID_SEASON,
)
from moneyball_fabric.dates import season_label


def date_key(value) -> int | None:
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return None
    return int(ts.strftime("%Y%m%d"))


def build_dim_season(min_season: int = 2004, max_season: int = 2026) -> pd.DataFrame:
    rows = []
    for season in range(min_season, max_season + 1):
        if season <= TRAIN_SEASON_MAX:
            split_role = "train"
        elif season == VALID_SEASON:
            split_role = "validation"
        elif season == TEST_SEASON:
            split_role = "test"
        else:
            split_role = "holdout"
        rows.append(
            {
                "season": season,
                "season_label": season_label(season),
                "split_role": split_role,
                "start_date": date(season, 7, 1),
                "end_date": date(season + 1, 6, 30),
                "is_train": season <= TRAIN_SEASON_MAX,
                "is_validation": season == VALID_SEASON,
                "is_test": season == TEST_SEASON,
                "is_incomplete_snapshot": season >= 2026,
                "snapshot_cutoff_label": SNAPSHOT_CUTOFF["label"],
            }
        )
    return pd.DataFrame(rows)


def build_dim_date(start: date = date(2003, 1, 1), end: date = date(2032, 12, 31)) -> pd.DataFrame:
    rows = []
    current = start
    while current <= end:
        season = current.year if current.month >= 7 else current.year - 1
        rows.append(
            {
                "date_key": int(current.strftime("%Y%m%d")),
                "date": current,
                "year": current.year,
                "month": current.month,
                "month_name": current.strftime("%B"),
                "day": current.day,
                "quarter": (current.month - 1) // 3 + 1,
                "week": int(current.strftime("%V")),
                "day_of_week": current.strftime("%A"),
                "is_weekend": current.weekday() >= 5,
                "season": season,
                "season_label": season_label(season),
            }
        )
        current += timedelta(days=1)
    return pd.DataFrame(rows)


def build_dim_player(players: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "player_id",
        "name",
        "first_name",
        "last_name",
        "player_code",
        "date_of_birth",
        "position",
        "sub_position",
        "foot",
        "height_in_cm",
        "country_of_citizenship",
        "country_of_birth",
        "city_of_birth",
        "international_caps",
        "international_goals",
        "current_national_team_id",
        "current_club_id",
        "current_club_name",
        "current_club_domestic_competition_id",
        "market_value_in_eur",
        "highest_market_value_in_eur",
        "contract_expiration_date",
        "last_season",
        "image_url",
        "url",
    ]
    present = [c for c in cols if c in players.columns]
    out = players[present].drop_duplicates("player_id").copy()
    out["league_name"] = out.get(
        "current_club_domestic_competition_id", pd.Series(index=out.index, dtype="object")
    ).map(TOP5_LEAGUES)
    return out


def build_dim_club(clubs: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "club_id",
        "name",
        "club_code",
        "domestic_competition_id",
        "stadium_name",
        "stadium_seats",
        "squad_size",
        "national_team_players",
        "average_age",
        "net_transfer_record",
        "last_season",
        "url",
    ]
    present = [c for c in cols if c in clubs.columns]
    out = clubs[present].drop_duplicates("club_id").copy()
    out["league_name"] = out.get(
        "domestic_competition_id", pd.Series(index=out.index, dtype="object")
    ).map(TOP5_LEAGUES)
    out["is_top5_club"] = out["domestic_competition_id"].isin(TOP5_COMPETITION_IDS)
    if "is_stub_club" not in out.columns:
        out["is_stub_club"] = False
    return out


def build_dim_competition(competitions: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "competition_id",
        "name",
        "competition_code",
        "country_id",
        "country_name",
        "confederation",
        "type",
        "sub_type",
        "total_clubs",
        "url",
        "is_top5_domestic",
        "league_name",
    ]
    present = [c for c in cols if c in competitions.columns]
    return competitions[present].drop_duplicates("competition_id").copy()


def build_fact_player_valuation(valuations: pd.DataFrame) -> pd.DataFrame:
    out = valuations.copy()
    out["date_key"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y%m%d")
    out["date_key"] = pd.to_numeric(out["date_key"], errors="coerce").astype("Int64")
    out["club_id"] = out.get("current_club_id")
    out["competition_id"] = out.get("player_club_domestic_competition_id")
    keep = [
        "player_id",
        "date",
        "date_key",
        "season",
        "season_label",
        "club_id",
        "competition_id",
        "market_value_in_eur",
        "age_at_valuation",
        "position",
        "sub_position",
        "is_top5",
    ]
    return out[[c for c in keep if c in out.columns]].copy()


def build_fact_transfer(transfers: pd.DataFrame) -> pd.DataFrame:
    out = transfers.copy()
    out["date_key"] = pd.to_datetime(out["transfer_date"], errors="coerce").dt.strftime("%Y%m%d")
    out["date_key"] = pd.to_numeric(out["date_key"], errors="coerce").astype("Int64")
    keep = [
        "transfer_id",
        "player_id",
        "player_name",
        "transfer_date",
        "date_key",
        "season",
        "transfer_season",
        "from_club_id",
        "to_club_id",
        "from_club_name",
        "to_club_name",
        "from_competition_id",
        "to_competition_id",
        "transfer_fee",
        "fee_class",
        "is_paid_transfer",
        "is_free_transfer",
        "is_unknown_fee",
        "market_value_in_eur",
        "age_at_transfer",
        "position",
        "is_incomplete_summer_2026",
        "is_post_snapshot_cutoff",
        "is_top5_from",
        "is_top5_to",
        "is_top5_transfer",
    ]
    return out[[c for c in keep if c in out.columns]].copy()


def build_fact_player_season_stats(season_stats: pd.DataFrame) -> pd.DataFrame:
    out = season_stats.copy()
    out["season_label"] = out["season"].map(lambda v: season_label(v) if pd.notna(v) else None)
    keep = [
        "player_id",
        "player_name",
        "season",
        "season_label",
        "competition_id",
        "club_id",
        "appearances",
        "minutes",
        "goals",
        "assists",
        "yellow_cards",
        "red_cards",
        "goals_per90",
        "assists_per90",
        "yellow_cards_per90",
        "red_cards_per90",
        "cards_per90",
        "appearance_share",
        "team_games",
    ]
    return out[[c for c in keep if c in out.columns]].copy()


def _referenced_ids(frame: pd.DataFrame, columns: tuple[str, ...]) -> set:
    ids: set = set()
    for col in columns:
        if col in frame.columns:
            ids.update(pd.to_numeric(frame[col], errors="coerce").dropna().astype("int64").tolist())
    return ids


def _stub_clubs_from_transfers(transfers: pd.DataFrame, existing_ids: set) -> pd.DataFrame:
    """Synthesize dim_club rows for counterpart clubs missing from the clubs extract.

    Transfermarkt's clubs table is a curated subset (~790). Transfers still reference
    thousands of other clubs plus sentinels such as 515 Without Club and 123 Retired.
    """
    parts = []
    for id_col, name_col in (("from_club_id", "from_club_name"), ("to_club_id", "to_club_name")):
        if id_col not in transfers.columns:
            continue
        part = transfers[[id_col]].copy()
        part["club_id"] = pd.to_numeric(part[id_col], errors="coerce")
        part["name"] = transfers[name_col] if name_col in transfers.columns else None
        parts.append(part[["club_id", "name"]])
    if not parts:
        return pd.DataFrame(columns=["club_id", "name", "is_stub_club", "is_top5_club"])
    extra = pd.concat(parts, ignore_index=True).dropna(subset=["club_id"])
    extra["club_id"] = extra["club_id"].astype("int64")
    extra = extra[~extra["club_id"].isin(existing_ids)]
    extra = extra.drop_duplicates("club_id", keep="first")
    extra["is_stub_club"] = True
    extra["is_top5_club"] = False
    extra["domestic_competition_id"] = pd.NA
    extra["league_name"] = pd.NA
    return extra


def build_gold_star_schema(silver: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    dim_date = build_dim_date()
    seasons_present = []
    for key in ("silver_player_valuations", "silver_player_season_stats", "silver_transfers"):
        if key in silver and "season" in silver[key].columns:
            seasons_present.extend(pd.to_numeric(silver[key]["season"], errors="coerce").dropna().tolist())
    min_season = int(min(seasons_present)) if seasons_present else 2004
    max_season = int(max(seasons_present)) if seasons_present else 2026

    fact_valuation = build_fact_player_valuation(silver["silver_player_valuations"])
    fact_transfer = build_fact_transfer(silver["silver_transfers"])
    fact_stats = build_fact_player_season_stats(silver["silver_player_season_stats"])

    # Include counterpart clubs on Top-5 transfers (e.g. Championship → Premier League)
    # plus stub rows for IDs that are not in the curated clubs extract.
    clubs_source = silver.get("silver_clubs_all", silver["silver_clubs"])
    dim_club = build_dim_club(clubs_source)
    needed_clubs = (
        _referenced_ids(fact_valuation, ("club_id",))
        | _referenced_ids(fact_stats, ("club_id",))
        | _referenced_ids(fact_transfer, ("from_club_id", "to_club_id"))
    )
    existing_ids = set(
        pd.to_numeric(dim_club["club_id"], errors="coerce").dropna().astype("int64")
    )
    stubs = _stub_clubs_from_transfers(fact_transfer, existing_ids)
    if not stubs.empty:
        dim_club = pd.concat([dim_club, stubs], ignore_index=True, sort=False)
    if needed_clubs:
        dim_club = dim_club[
            dim_club["club_id"].isin(needed_clubs) | dim_club["is_top5_club"].fillna(False)
        ].copy()
    dim_club = dim_club.drop_duplicates("club_id", keep="first")

    competitions_source = silver.get("silver_competitions_all", silver["silver_competitions"])
    dim_competition = build_dim_competition(competitions_source)
    needed_comps = set(fact_valuation["competition_id"].dropna().astype(str)) | set(
        fact_stats["competition_id"].dropna().astype(str)
    )
    if "from_competition_id" in fact_transfer.columns:
        needed_comps |= set(fact_transfer["from_competition_id"].dropna().astype(str))
    if "to_competition_id" in fact_transfer.columns:
        needed_comps |= set(fact_transfer["to_competition_id"].dropna().astype(str))
    if needed_comps:
        dim_competition = dim_competition[dim_competition["competition_id"].isin(needed_comps)].copy()

    return {
        "dim_player": build_dim_player(silver["silver_players"]),
        "dim_club": dim_club,
        "dim_competition": dim_competition,
        "dim_season": build_dim_season(min_season=min(2004, min_season), max_season=max(2026, max_season)),
        "dim_date": dim_date,
        "fact_player_valuation": fact_valuation,
        "fact_transfer": fact_transfer,
        "fact_player_season_stats": fact_stats,
    }


def v_order_write_options() -> dict[str, str]:
    """Spark DataFrameWriter options for Fabric V-Order / optimize-write."""
    return {
        "delta.autoOptimize.optimizeWrite": "true",
        "delta.autoOptimize.autoCompact": "true",
        "overwriteSchema": "true",
    }


GOLD_ZORDER: dict[str, tuple[str, ...]] = {
    "fact_player_valuation": ("player_id", "season"),
    "fact_transfer": ("player_id", "season"),
    "fact_player_season_stats": ("player_id", "season"),
    "fact_player_fair_value": ("player_id", "season"),
    "fact_player_valuation_history": ("player_id", "season"),
    "fact_transfers_roi": ("player_id", "season"),
    "fact_player_career": ("player_id", "season"),
    "fact_player_similarity": ("target_player_id",),
    "dim_player": ("player_id",),
    "dim_club": ("club_id",),
    "dim_date": ("date_key",),
}
