"""DAX measure contract for the Direct Lake semantic model (tested, no invented numbers)."""

from __future__ import annotations

LATEST_SNAPSHOT = """SUMX (
    VALUES ( fact_player_fair_value[player_id] ),
    VAR _latest = CALCULATE ( MAX ( fact_player_fair_value[date] ) )
    RETURN
        CALCULATE (
            AVERAGE ( fact_player_fair_value[{column}] ),
            fact_player_fair_value[date] = _latest
        )
)"""


def latest_snapshot_dax(column: str) -> str:
    return LATEST_SNAPSHOT.format(column=column)


CORE_MEASURES: list[tuple[str, str, str, str]] = [
    ("Market Value EUR", latest_snapshot_dax("market_value_in_eur"), "€ #,0", "Valuation"),
    ("Fair Value EUR", latest_snapshot_dax("fair_value_tree_eur"), "€ #,0", "Valuation"),
    ("Fair Value OLS EUR", latest_snapshot_dax("fair_value_ols_eur"), "€ #,0", "Valuation"),
    ("Valuation Gap EUR", latest_snapshot_dax("valuation_gap_tree_eur"), "€ #,0", "Valuation"),
    ("Valuation Gap %", "DIVIDE ( [Valuation Gap EUR], [Market Value EUR] )", "0.0%", "Valuation"),
    ("Undervalued Score", latest_snapshot_dax("undervalued_zscore"), "0.00", "Scouting"),
    (
        "Paid Transfer Fee EUR",
        "CALCULATE ( SUM ( fact_transfer[transfer_fee] ), fact_transfer[is_paid_transfer] = TRUE () )",
        "€ #,0",
        "Transfers",
    ),
    ("Transfer Surplus EUR", "SUM ( fact_paid_transfer_eval[transfer_surplus_eur] )", "€ #,0", "Transfers"),
    (
        "Club Transfer Efficiency %",
        "DIVIDE ( [Transfer Surplus EUR], [Paid Transfer Fee EUR] )",
        "0.0%",
        "Transfers",
    ),
    (
        "Model MAE EUR",
        """CALCULATE (
    AVERAGE ( fact_model_diagnostics[mae_eur] ),
    fact_model_diagnostics[split_name] = "test",
    OR (
        LEFT ( fact_model_diagnostics[model_name], 4 ) = "tree",
        fact_model_diagnostics[model_name] IN { "lightgbm", "xgboost", "catboost" }
    )
)""",
        "€ #,0",
        "Model Quality",
    ),
    (
        "Model R2 Log",
        """CALCULATE (
    AVERAGE ( fact_model_diagnostics[r2_log] ),
    fact_model_diagnostics[split_name] = "test",
    OR (
        LEFT ( fact_model_diagnostics[model_name], 4 ) = "tree",
        fact_model_diagnostics[model_name] IN { "lightgbm", "xgboost", "catboost" }
    )
)""",
        "0.000",
        "Model Quality",
    ),
    (
        "Observed Market Value (listings) EUR",
        "SUM ( fact_player_valuation[market_value_in_eur] )",
        "€ #,0",
        "Valuation",
    ),
    ("Players Evaluated", "DISTINCTCOUNT ( fact_player_fair_value[player_id] )", "#,0", "Valuation"),
]

SPRINT_MEASURES: list[tuple[str, str, str, str]] = [
    (
        "YoY Valuation Growth",
        "AVERAGEX ( VALUES ( fact_player_valuation_history[player_id] ), CALCULATE ( AVERAGE ( fact_player_valuation_history[yoy_growth_pct] ) ) )",
        "0.0%",
        "Valuation",
    ),
    (
        "Transfer ROI %",
        "AVERAGE ( fact_transfers_roi[roi_12m_pct] )",
        "0.0%",
        "Transfers",
    ),
    (
        "Transfer ROI 24m %",
        "AVERAGE ( fact_transfers_roi[roi_24m_pct] )",
        "0.0%",
        "Transfers",
    ),
    (
        "Undervaluation Index",
        "DIVIDE ( [Undervalued Score] - MINX ( ALLSELECTED ( fact_player_fair_value ), [Undervalued Score] ), MAXX ( ALLSELECTED ( fact_player_fair_value ), [Undervalued Score] ) - MINX ( ALLSELECTED ( fact_player_fair_value ), [Undervalued Score] ) )",
        "0.00",
        "Scouting",
    ),
    (
        "Age-Adjusted Fair Value",
        "AVERAGE ( fact_player_fair_value[age_adjusted_fair_value_eur] )",
        "€ #,0",
        "Valuation",
    ),
    (
        "Dynamic Top-N Rank",
        "RANKX ( ALLSELECTED ( dim_player[player_id] ), [Undervalued Score],, DESC, DENSE )",
        "#,0",
        "Scouting",
    ),
    (
        "Peer Similarity Score",
        "AVERAGE ( fact_player_similarity[similarity_score] )",
        "0.000",
        "Scouting",
    ),
    (
        "Peer Fair Value Gap EUR",
        "AVERAGE ( fact_player_similarity[fair_value_gap_eur] )",
        "€ #,0",
        "Scouting",
    ),
    (
        "Replacement Name",
        "LOOKUPVALUE ( dim_player[name], dim_player[player_id], MAX ( fact_player_similarity[similar_player_id] ) )",
        "@",
        "Scouting",
    ),
    (
        "Target Name",
        "LOOKUPVALUE ( dim_player[name], dim_player[player_id], MAX ( fact_player_similarity[target_player_id] ) )",
        "@",
        "Scouting",
    ),
    (
        "Direct Lake Fallbacks",
        "MIN ( gold_model_health[direct_lake_fallback_tables] )",
        "#,0",
        "Model Quality",
    ),
    (
        "BPA Warnings",
        "MIN ( gold_model_health[bpa_warnings] )",
        "#,0",
        "Model Quality",
    ),
    (
        "BPA Errors",
        "MIN ( gold_model_health[bpa_errors] )",
        "#,0",
        "Model Quality",
    ),
    (
        "VertiPaq Size MB",
        "DIVIDE ( MIN ( gold_model_health[vertipaq_total_size_bytes] ), 1048576 )",
        "0.00",
        "Model Quality",
    ),
]

ALL_MEASURES: list[tuple[str, str, str, str]] = [*CORE_MEASURES, *SPRINT_MEASURES]

EXTENDED_TABLES: tuple[str, ...] = (
    "dim_league_tier",
    "dim_age_curve",
    "fact_age_curve_point",
    "fact_player_valuation_history",
    "fact_transfers_roi",
    "fact_player_career",
    "fact_player_similarity",
    "gold_model_diagnostics",
    "gold_data_quality_results",
    "gold_sprint_metrics",
)

CORE_GOLD_TABLES: tuple[str, ...] = (
    "dim_date",
    "dim_season",
    "dim_player",
    "dim_club",
    "dim_competition",
    "fact_player_valuation",
    "fact_player_season_stats",
    "fact_transfer",
    "fact_player_fair_value",
    "fact_paid_transfer_eval",
    "fact_model_diagnostics",
)

ALL_GOLD_TABLES: tuple[str, ...] = CORE_GOLD_TABLES + EXTENDED_TABLES + ("gold_model_health",)

STAR_RELATIONSHIPS: list[tuple[str, str, str, str, bool]] = [
    ("fact_player_valuation", "player_id", "dim_player", "player_id", True),
    ("fact_player_valuation", "club_id", "dim_club", "club_id", True),
    ("fact_player_valuation", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_valuation", "season", "dim_season", "season", True),
    ("fact_player_valuation", "date_key", "dim_date", "date_key", True),
    ("fact_player_fair_value", "player_id", "dim_player", "player_id", True),
    ("fact_player_fair_value", "club_id", "dim_club", "club_id", True),
    ("fact_player_fair_value", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_fair_value", "season", "dim_season", "season", True),
    ("fact_player_season_stats", "player_id", "dim_player", "player_id", True),
    ("fact_player_season_stats", "club_id", "dim_club", "club_id", True),
    ("fact_player_season_stats", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_season_stats", "season", "dim_season", "season", True),
    ("fact_transfer", "player_id", "dim_player", "player_id", True),
    ("fact_transfer", "to_club_id", "dim_club", "club_id", True),
    ("fact_transfer", "from_club_id", "dim_club", "club_id", False),
    ("fact_transfer", "season", "dim_season", "season", True),
    ("fact_transfer", "date_key", "dim_date", "date_key", True),
    ("fact_paid_transfer_eval", "player_id", "dim_player", "player_id", True),
    ("fact_paid_transfer_eval", "to_club_id", "dim_club", "club_id", True),
    ("fact_paid_transfer_eval", "date_key", "dim_date", "date_key", False),
    ("fact_player_valuation_history", "player_id", "dim_player", "player_id", True),
    ("fact_player_valuation_history", "club_id", "dim_club", "club_id", True),
    ("fact_player_valuation_history", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_valuation_history", "date_key", "dim_date", "date_key", True),
    ("fact_transfers_roi", "player_id", "dim_player", "player_id", True),
    ("fact_transfers_roi", "to_club_id", "dim_club", "club_id", True),
    ("fact_transfers_roi", "from_club_id", "dim_club", "club_id", False),
    ("fact_transfers_roi", "to_competition_id", "dim_league_tier", "competition_id", True),
    ("fact_player_similarity", "target_player_id", "dim_player", "player_id", True),
    ("fact_player_similarity", "similar_player_id", "dim_player", "player_id", False),
    ("fact_player_career", "player_id", "dim_player", "player_id", True),
    ("fact_player_career", "season", "dim_season", "season", True),
    ("fact_player_career", "competition_id", "dim_competition", "competition_id", True),
    ("fact_age_curve_point", "position", "dim_age_curve", "position", True),
    ("fact_transfers_roi", "date_key", "dim_date", "date_key", True),
    ("dim_league_tier", "competition_id", "dim_competition", "competition_id", True),
]

CALCULATION_GROUP = {
    "name": "Metric Switcher",
    "precedence": 10,
    "items": [
        ("Market Value", "[Market Value EUR]"),
        ("Fair Value", "[Fair Value EUR]"),
        ("Valuation Gap", "[Valuation Gap EUR]"),
        ("Undervalued Score", "[Undervalued Score]"),
        ("Transfer ROI", "[Transfer ROI %]"),
        ("YoY Growth", "[YoY Valuation Growth]"),
    ],
}

AGE_ADJUSTED_FAIR_VALUE_PREFERRED = (
    "Age-Adjusted Fair Value",
    "AVERAGE ( fact_player_fair_value[age_adjusted_fair_value_eur] )",
    "€ #,0",
    "Valuation",
)
