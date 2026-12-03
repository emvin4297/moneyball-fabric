from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MEASURES = REPO / "powerbi" / "semantic_model" / "definition" / "tables" / "_Measures.tmdl"


def test_measures_tmdl_has_semi_additive_latest_snapshot_and_players_evaluated():
    text = MEASURES.read_text(encoding="utf-8")
    for name in (
        "Market Value EUR",
        "Fair Value EUR",
        "Fair Value OLS EUR",
        "Valuation Gap EUR",
        "Undervalued Score",
    ):
        assert f"measure '{name}'" in text
        # Each of these measures uses the latest-date snapshot pattern.
        block_start = text.index(f"measure '{name}'")
        block_end = text.find("lineageTag:", block_start)
        block = text[block_start:block_end]
        assert "SUMX" in block
        assert "VALUES ( fact_player_fair_value[player_id] )" in block
        assert "VAR _latest = CALCULATE ( MAX ( fact_player_fair_value[date] ) )" in block
        assert "fact_player_fair_value[date] = _latest" in block

    assert "measure 'Players Evaluated'" in text
    assert "DISTINCTCOUNT ( fact_player_fair_value[player_id] )" in text

    assert "displayFolder: Valuation" in text
    assert "displayFolder: Scouting" in text
    assert "displayFolder: Transfers" in text
    assert "displayFolder: Model Quality" in text
    assert "formatString: € #,0" in text
    assert "formatString: 0.0%" in text
    assert "formatString: 0.00" in text
    assert "formatString: 0.000" in text
    assert "formatString: #,0" in text

    measure_count = text.count("\tmeasure ")
    assert measure_count == 27
    assert "LOOKUPVALUE ( dim_player[name], dim_player[player_id], MAX ( fact_player_similarity[similar_player_id] ) )" in text
    assert "LOOKUPVALUE ( dim_player[name], dim_player[player_id], MAX ( fact_player_similarity[target_player_id] ) )" in text
    for extra in (
        "YoY Valuation Growth",
        "Transfer ROI %",
        "Undervaluation Index",
        "Age-Adjusted Fair Value",
        "Dynamic Top-N Rank",
    ):
        assert f"measure '{extra}'" in text
