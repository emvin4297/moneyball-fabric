import pandas as pd
import pytest

from moneyball_fabric.dax import ALL_MEASURES
from moneyball_fabric.report import build_showcase_report
from moneyball_fabric.semantic import (
    REQUIRED_DIRECT_LAKE_TABLES,
    add_entity_table,
    apply_relationships,
    count_bpa_by_severity,
    fallback_table_count,
    iter_report_field_refs,
    logical_table_name,
    upsert_measures,
    validate_report_refs,
    vertipaq_total_bytes,
)


class _Measure:
    def __init__(self, name, parent):
        self.Name = name
        self.Expression = "old"
        self.FormatString = ""
        self.DisplayFolder = ""
        self.Parent = parent


class _Column:
    def __init__(self, name, table):
        self.Name = name
        self.Table = table


class _Rel:
    def __init__(self, frm, fcol, to, tcol):
        self.FromColumn = _Column(fcol, frm)
        self.ToColumn = _Column(tcol, to)


class _Table:
    def __init__(self, name, measures=(), columns=()):
        self.Name = name
        self.Measures = list(measures)
        self.Columns = [_Column(c, self) for c in columns]


class _Model:
    def __init__(self, tables, rels=()):
        self.Tables = tables
        self.Relationships = list(rels)


class _Tom:
    def __init__(self, tables, rels=()):
        self.model = _Model(tables, rels)
        self.added_measures = []
        self.added_rels = []
        self.added_tables = []

    def all_measures(self):
        for table in self.model.Tables:
            yield from table.Measures

    def add_measure(self, **kwargs):
        self.added_measures.append(kwargs)
        table = next(t for t in self.model.Tables if t.Name == kwargs["table_name"])
        measure = _Measure(kwargs["measure_name"], table)
        table.Measures.append(measure)

    def add_relationship(self, **kwargs):
        self.added_rels.append(kwargs)
        left = next(t for t in self.model.Tables if t.Name == kwargs["from_table"])
        right = next(t for t in self.model.Tables if t.Name == kwargs["to_table"])
        self.model.Relationships.append(
            _Rel(left, kwargs["from_column"], right, kwargs["to_column"])
        )

    def add_table(self, name):
        self.added_tables.append(name)
        self.model.Tables.append(_Table(name))

    def add_entity_partition(self, **kwargs):
        return kwargs


def test_upsert_measures_updates_wherever_they_live():
    home = _Table("fact_player_fair_value")
    existing = _Measure("Market Value EUR", home)
    home.Measures.append(existing)
    extra = _Table("_Measures")
    tom = _Tom([home, extra, _Table("dim_player")])
    result = upsert_measures(tom, ALL_MEASURES[:3])
    assert result["home_table"] == "fact_player_fair_value"
    assert result["measures_updated"] == 1
    assert result["measures_added"] == 2
    assert existing.Expression != "old"
    assert {row["measure_name"] for row in tom.added_measures} == {
        "Fair Value EUR",
        "Fair Value OLS EUR",
    }


def test_apply_relationships_counts_present_vs_added():
    dim = _Table("dim_player", columns=("player_id",))
    fact = _Table("fact_player_valuation", columns=("player_id",))
    tom = _Tom([dim, fact], [_Rel(fact, "player_id", dim, "player_id")])
    out = apply_relationships(
        tom,
        [
            ("fact_player_valuation", "player_id", "dim_player", "player_id", True),
            ("fact_player_career", "player_id", "dim_player", "player_id", True),
        ],
    )
    assert out["relationships_already_present"] == 1
    assert out["relationships_added"] == 0
    assert any("fact_player_career" in item for item in out["relationships_skipped_missing_tables"])


def test_add_entity_table_skips_present():
    tom = _Tom([_Table("dim_league_tier")])
    assert add_entity_table(tom, "dim_league_tier") == "present"
    assert add_entity_table(tom, "fact_transfers_roi") == "added"
    assert "fact_transfers_roi" in tom.added_tables


def test_bpa_and_vertipaq_refuse_empty():
    with pytest.raises(RuntimeError, match="refusing to report 0"):
        count_bpa_by_severity(pd.DataFrame())
    bpa = pd.DataFrame(
        {
            "Severity": ["Error", "Warning", "Warning", "Info"],
            "Rule": ["a", "b", "c", "d"],
        }
    )
    counts = count_bpa_by_severity(bpa)
    assert counts == {"bpa_errors": 1, "bpa_warnings": 2, "bpa_info": 1, "bpa_rule_rows": 4}
    with pytest.raises(RuntimeError, match="VertiPaq"):
        vertipaq_total_bytes({"Tables": pd.DataFrame({"Name": ["x"]})})
    assert vertipaq_total_bytes({"Tables": pd.DataFrame({"Total Size": [100, 200]})}) == 300
    with pytest.raises(RuntimeError, match="fallback"):
        fallback_table_count(pd.DataFrame())
    assert fallback_table_count(pd.DataFrame({"FallbackReasonID": [0, 0, 2]})) == 1


def test_report_refs_bind_to_live_measure_table():
    report = build_showcase_report()
    refs = iter_report_field_refs(report)
    measure_entities = {entity for kind, entity, _ in refs if kind == "measure"}
    assert measure_entities == {"fact_player_fair_value"}
    missing = validate_report_refs(
        report,
        table_columns={
            "dim_player": {"name", "position", "player_id", "sub_position"},
            "dim_competition": {"league_name", "competition_id"},
            "dim_season": {"season_label", "season"},
            "dim_club": {"name", "club_id"},
            "dim_league_tier": {"league_name", "tier_group", "competition_id"},
            "dim_age_curve": {"position", "peak_age", "r2", "n_obs"},
            "fact_player_fair_value": {
                "split_name",
                "is_latest_snapshot",
                "date",
                "shap_driver_1",
                "shap_driver_2",
                "shap_driver_3",
            },
            "fact_player_valuation_history": {"date", "market_value_in_eur", "player_id"},
            "fact_age_curve_point": {"age", "position"},
            "fact_player_similarity": {
                "similarity_score",
                "fair_value_gap_eur",
                "target_player_id",
                "similar_player_id",
                "target_name",
                "similar_name",
                "rank",
                "market_value_gap_eur",
            },
            "fact_transfers_roi": {"roi_12m_pct", "transfer_fee"},
            "fact_model_diagnostics": {"model_name", "split_name", "n_rows", "r2_log", "mae_eur", "medae_eur"},
            "gold_model_diagnostics": {
                "model_name",
                "group_type",
                "group_value",
                "mae_eur",
                "calibration_slope",
            },
            "gold_model_health": {
                "checked_at",
                "bpa_errors",
                "bpa_warnings",
                "direct_lake_fallback_tables",
                "vertipaq_total_size_bytes",
                "status",
            },
            "gold_data_quality_results": {"check_name", "success"},
            "fact_player_season_stats": {"minutes", "goals_per90"},
            "fact_transfer": {"transfer_date", "transfer_fee", "is_incomplete_summer_2026"},
            "fact_paid_transfer_eval": {"fair_value_tree_eur"},
        },
        table_measures={"fact_player_fair_value": {m[0] for m in ALL_MEASURES}},
    )
    assert missing == []


def test_required_direct_lake_tables_include_live_diagnostics_name():
    assert "fact_model_diagnostics" in REQUIRED_DIRECT_LAKE_TABLES
    assert "gold_model_diagnostics" in REQUIRED_DIRECT_LAKE_TABLES
    assert logical_table_name("dbo.dim_league_tier") == "dim_league_tier"
