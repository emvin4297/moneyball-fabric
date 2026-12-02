"""Full player valuation history with year-over-year growth."""

from __future__ import annotations

import numpy as np
import pandas as pd

from moneyball_fabric.gold import date_key as to_date_key


def build_fact_player_valuation_history(valuations: pd.DataFrame) -> pd.DataFrame:
    """Player × valuation-date grain with YoY market-value growth.

    Previous-year MV is the latest listing on or before date − 365 days for the
    same player (as-of, no future leak).
    """
    out = valuations.copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["player_id"] = pd.to_numeric(out["player_id"], errors="coerce")
    out["market_value_in_eur"] = pd.to_numeric(out["market_value_in_eur"], errors="coerce")
    out = out.dropna(subset=["player_id", "date", "market_value_in_eur"])
    out["player_id"] = out["player_id"].astype("int64")
    out["date_key"] = out["date"].map(to_date_key).astype("Int64")
    if "club_id" not in out.columns:
        out["club_id"] = out.get("current_club_id")
    if "competition_id" not in out.columns:
        out["competition_id"] = out.get("player_club_domestic_competition_id", out.get("league"))

    hist = out.sort_values(["player_id", "date"], kind="mergesort").reset_index(drop=True)
    hist["_row"] = np.arange(len(hist))
    hist["lookback_date"] = hist["date"] - pd.DateOffset(years=1)
    prev = hist[["player_id", "date", "market_value_in_eur"]].rename(
        columns={"date": "prev_date", "market_value_in_eur": "mv_prev_year"}
    )
    prev = prev.sort_values("prev_date", kind="mergesort")
    look = hist[["player_id", "lookback_date", "_row"]].sort_values("lookback_date", kind="mergesort")
    asof = pd.merge_asof(
        look,
        prev,
        left_on="lookback_date",
        right_on="prev_date",
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    ).sort_values("_row")
    hist["mv_prev_year"] = asof["mv_prev_year"].to_numpy()
    hist["prev_valuation_date"] = asof["prev_date"].to_numpy()
    hist = hist.drop(columns=["_row"])
    prev_mv = pd.to_numeric(hist["mv_prev_year"], errors="coerce")
    hist["yoy_growth_pct"] = np.where(prev_mv > 0, (hist["market_value_in_eur"] - prev_mv) / prev_mv, np.nan)
    hist["yoy_growth_eur"] = hist["market_value_in_eur"] - prev_mv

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
        "is_scope",
        "mv_prev_year",
        "prev_valuation_date",
        "yoy_growth_pct",
        "yoy_growth_eur",
        "name",
        "league",
    ]
    return hist[[c for c in keep if c in hist.columns]].copy()
