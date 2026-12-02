from moneyball_fabric.config import TOP5_COMPETITION_IDS
from moneyball_fabric.gold import build_gold_star_schema
from moneyball_fabric.quality import assert_bronze_not_filtered, assert_top5_scope
from moneyball_fabric.silver import build_silver_tables


def test_bronze_keeps_non_top5_silver_filters(bronze):
    silver = build_silver_tables(bronze, top5_only=True)
    assert_bronze_not_filtered(bronze["player_valuations"], silver["silver_player_valuations"])
    assert_bronze_not_filtered(bronze["games"], silver["silver_games"])
    assert bronze["games"]["competition_id"].isin(["A1"]).any()
    assert not silver["silver_games"]["competition_id"].isin(["A1"]).any()
    assert_top5_scope(silver["silver_games"], "competition_id")
    assert_top5_scope(silver["silver_appearances"], "competition_id")
    assert set(silver["silver_competitions"]["competition_id"]) <= set(TOP5_COMPETITION_IDS)


def test_gold_star_schema_tables(bronze):
    silver = build_silver_tables(bronze, top5_only=True)
    gold = build_gold_star_schema(silver)
    expected = {
        "dim_player",
        "dim_club",
        "dim_competition",
        "dim_season",
        "dim_date",
        "fact_player_valuation",
        "fact_transfer",
        "fact_player_season_stats",
    }
    assert expected <= set(gold)
    assert gold["dim_player"]["player_id"].is_unique
    assert gold["dim_club"]["club_id"].is_unique
    assert "is_incomplete_summer_2026" in gold["fact_transfer"].columns
    assert gold["fact_player_season_stats"]["goals_per90"].notna().any()
    from_ids = set(gold["fact_transfer"]["from_club_id"].dropna().astype("int64"))
    to_ids = set(gold["fact_transfer"]["to_club_id"].dropna().astype("int64"))
    club_ids = set(gold["dim_club"]["club_id"].dropna().astype("int64"))
    assert from_ids <= club_ids
    assert to_ids <= club_ids
