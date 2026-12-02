"""Orchestrate extended Silver → Gold tables (scouting leagues, ROI, age curves)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from moneyball_fabric.age_curve import (
    age_curve_points,
    attach_age_curve_residual,
    empirical_age_medians,
    fit_position_age_curves,
)
from moneyball_fabric.career import attach_career_to_valuations, build_player_career_features
from moneyball_fabric.config import ANALYTICAL_COMPETITION_IDS
from moneyball_fabric.gold import build_gold_star_schema
from moneyball_fabric.history import build_fact_player_valuation_history
from moneyball_fabric.leagues import attach_league_strength, build_dim_league_tier, compute_league_strength
from moneyball_fabric.roi import build_transfers_roi, roi_summary
from moneyball_fabric.silver import build_silver_tables


def build_extended_silver(
    bronze: dict[str, pd.DataFrame],
    *,
    competition_ids: tuple[str, ...] = ANALYTICAL_COMPETITION_IDS,
) -> dict[str, pd.DataFrame]:
    return build_silver_tables(bronze, top5_only=False, competition_ids=competition_ids)


def build_extended_gold(silver: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Gold tables that sit alongside the Top-5 star schema."""
    valuations = silver["silver_player_valuations"]
    transfers = silver["silver_transfers"]
    competitions = silver.get("silver_competitions_all", silver["silver_competitions"])
    season_stats = silver["silver_player_season_stats"]

    dim_league_tier = build_dim_league_tier(competitions, valuations)
    strength = compute_league_strength(valuations)
    dim_age_curve = fit_position_age_curves(valuations)
    fact_age_curve_point = age_curve_points(dim_age_curve)
    empirical = empirical_age_medians(valuations)
    if not empirical.empty and not fact_age_curve_point.empty:
        fact_age_curve_point = fact_age_curve_point.merge(
            empirical.rename(columns={"n_obs": "n_empirical"}),
            on=["position", "age"],
            how="left",
        )

    fact_history = build_fact_player_valuation_history(valuations)
    fact_roi = build_transfers_roi(transfers, valuations)
    fact_career = build_player_career_features(season_stats)

    valued = attach_age_curve_residual(valuations, dim_age_curve, age_col="age_at_valuation")
    valued = attach_league_strength(valued, strength, league_col="league")
    valued = attach_career_to_valuations(valued, fact_career)

    gold = {
        "dim_league_tier": dim_league_tier,
        "dim_age_curve": dim_age_curve,
        "fact_age_curve_point": fact_age_curve_point,
        "fact_player_valuation_history": fact_history,
        "fact_transfers_roi": fact_roi,
        "fact_player_career": fact_career,
        "silver_valuations_enriched": valued,
    }
    return gold


def build_extended_pipeline(
    bronze: dict[str, pd.DataFrame],
    *,
    competition_ids: tuple[str, ...] = ANALYTICAL_COMPETITION_IDS,
    include_top5_star: bool = False,
) -> dict[str, Any]:
    silver = build_extended_silver(bronze, competition_ids=competition_ids)
    gold = build_extended_gold(silver)
    payload: dict[str, Any] = {"silver": silver, "gold": gold, "roi_summary": roi_summary(gold["fact_transfers_roi"])}
    if include_top5_star:
        payload["star"] = build_gold_star_schema(silver)
    return payload
