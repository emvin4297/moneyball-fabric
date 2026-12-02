"""League-tier dimension and league-strength index (relative to Premier League)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from moneyball_fabric.config import (
    ANALYTICAL_LEAGUES,
    LEAGUE_COUNTRY,
    LEAGUE_TIER_GROUP,
    OLS_REFERENCE_LEAGUE,
    TOP5_COMPETITION_IDS,
)


def build_dim_league_tier(
    competitions: pd.DataFrame,
    valuations: pd.DataFrame | None = None,
    *,
    reference_league: str = OLS_REFERENCE_LEAGUE,
) -> pd.DataFrame:
    """One row per analytical domestic league with a data-driven strength index.

    Strength = median log(market value) in the league divided by the same
    quantity in ``reference_league`` (Premier League). Computed only from
    rows that are actually present — never invented.
    """
    rows = []
    for competition_id, name in ANALYTICAL_LEAGUES.items():
        rows.append(
            {
                "competition_id": competition_id,
                "league_name": name,
                "country_name": LEAGUE_COUNTRY.get(competition_id),
                "tier": 1,
                "tier_label": "first_tier",
                "tier_group": LEAGUE_TIER_GROUP.get(competition_id, "other"),
                "is_top5": competition_id in TOP5_COMPETITION_IDS,
                "is_scouting_scope": True,
            }
        )
    out = pd.DataFrame(rows)

    if competitions is not None and "competition_id" in competitions.columns:
        extra = [
            c
            for c in ("name", "country_name", "total_clubs", "url", "type", "sub_type")
            if c in competitions.columns
        ]
        if extra:
            dim_extra = competitions[["competition_id", *extra]].drop_duplicates("competition_id")
            out = out.merge(dim_extra, on="competition_id", how="left", suffixes=("", "_src"))
            if "country_name_src" in out.columns:
                out["country_name"] = out["country_name"].fillna(out["country_name_src"])
                out = out.drop(columns=["country_name_src"])

    strength = compute_league_strength(valuations, reference_league=reference_league)
    if not strength.empty:
        out = out.merge(strength, on="competition_id", how="left")
    else:
        out["median_log_mv"] = np.nan
        out["league_strength_index"] = np.nan
        out["n_valuations"] = 0
    return out


def compute_league_strength(
    valuations: pd.DataFrame | None,
    *,
    league_col: str = "player_club_domestic_competition_id",
    value_col: str = "market_value_in_eur",
    reference_league: str = OLS_REFERENCE_LEAGUE,
) -> pd.DataFrame:
    if valuations is None or valuations.empty:
        return pd.DataFrame(
            columns=["competition_id", "median_log_mv", "league_strength_index", "n_valuations"]
        )
    work = valuations.copy()
    if league_col not in work.columns and "league" in work.columns:
        league_col = "league"
    if league_col not in work.columns and "competition_id" in work.columns:
        league_col = "competition_id"
    mv = pd.to_numeric(work[value_col], errors="coerce")
    work = work.loc[mv > 0].copy()
    work["log_mv"] = np.log(pd.to_numeric(work[value_col], errors="coerce"))
    grouped = (
        work.groupby(league_col, dropna=False, as_index=False)
        .agg(median_log_mv=("log_mv", "median"), n_valuations=("log_mv", "size"))
        .rename(columns={league_col: "competition_id"})
    )
    ref = grouped.loc[grouped["competition_id"] == reference_league, "median_log_mv"]
    ref_value = float(ref.iloc[0]) if not ref.empty and np.isfinite(ref.iloc[0]) else np.nan
    grouped["league_strength_index"] = np.where(
        np.isfinite(ref_value) and ref_value != 0,
        grouped["median_log_mv"] / ref_value,
        np.nan,
    )
    return grouped


def attach_league_strength(
    frame: pd.DataFrame,
    strength: pd.DataFrame,
    *,
    league_col: str = "league",
) -> pd.DataFrame:
    out = frame.copy()
    if league_col not in out.columns and "competition_id" in out.columns:
        league_col = "competition_id"
    slim = strength[["competition_id", "league_strength_index"]].drop_duplicates("competition_id")
    out = out.merge(slim, left_on=league_col, right_on="competition_id", how="left", suffixes=("", "_str"))
    if "competition_id_str" in out.columns:
        out = out.drop(columns=["competition_id_str"])
    out["league_strength_index"] = pd.to_numeric(out["league_strength_index"], errors="coerce").fillna(1.0)
    return out
