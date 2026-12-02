import pandas as pd

from moneyball_fabric.config import ANALYTICAL_COMPETITION_IDS, SCOUTING_COMPETITION_IDS
from moneyball_fabric.extended import build_extended_pipeline
from moneyball_fabric.history import build_fact_player_valuation_history
from moneyball_fabric.leagues import build_dim_league_tier


def test_extended_pipeline_builds_new_gold_tables(bronze):
    bronze = dict(bronze)
    bronze["club_games"] = bronze["games"][["game_id"]].assign(
        club_id=281, own_goals=1, opponent_id=27, opponent_goals=0, is_win=1, hosting="Home"
    )
    pipeline = build_extended_pipeline(bronze, competition_ids=ANALYTICAL_COMPETITION_IDS)
    gold = pipeline["gold"]
    for name in (
        "dim_league_tier",
        "dim_age_curve",
        "fact_age_curve_point",
        "fact_player_valuation_history",
        "fact_transfers_roi",
        "fact_player_career",
    ):
        assert name in gold, name
        assert isinstance(gold[name], pd.DataFrame)
    silver_ids = set(pipeline["silver"]["silver_games"]["competition_id"].dropna().astype(str))
    assert silver_ids <= set(ANALYTICAL_COMPETITION_IDS)
    assert "A1" in ANALYTICAL_COMPETITION_IDS
    assert "A1" in SCOUTING_COMPETITION_IDS


def test_valuation_history_yoy(bronze):
    from moneyball_fabric.silver import build_silver_tables

    silver = build_silver_tables(bronze, top5_only=False, competition_ids=ANALYTICAL_COMPETITION_IDS)
    history = build_fact_player_valuation_history(silver["silver_player_valuations"])
    assert "yoy_growth_pct" in history.columns
    assert history["player_id"].notna().all()


def test_dim_league_tier_covers_scouting_ids(bronze):
    dim = build_dim_league_tier(bronze["competitions"], bronze["player_valuations"])
    assert set(SCOUTING_COMPETITION_IDS) <= set(dim["competition_id"])
    assert dim.loc[dim["competition_id"] == "GB1", "is_top5"].iloc[0]
    assert not dim.loc[dim["competition_id"] == "NL1", "is_top5"].iloc[0]
