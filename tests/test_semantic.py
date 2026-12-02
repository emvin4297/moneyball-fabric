from types import SimpleNamespace

import pandas as pd
import pytest

from moneyball_fabric.dax import ALL_MEASURES, CALCULATION_GROUP, STAR_RELATIONSHIPS
from moneyball_fabric.report import build_showcase_report
from moneyball_fabric.semantic import (
    REQUIRED_DIRECT_LAKE_TABLES,
    add_entity_table,
    apply_relationships,
    bind_entity_partition,
    count_bpa_by_severity,
    discover_direct_lake_expression_source,
    ensure_tom_columns_from_delta,
    fallback_table_count,
    harden_model,
    iter_report_field_refs,
    logical_table_name,
    measure_vertipaq_size,
    reconcile_delta_to_tom,
    reframe_unframed_entity_tables,
    upsert_calculation_group,
    upsert_measures,
    validate_report_refs,
    vertipaq_total_bytes,
    wait_for_model_refresh,
)


class _Measure:
    def __init__(self, name, parent):
        self.Name = name
        self.Expression = "old"
        self.FormatString = ""
        self.DisplayFolder = ""
        self.Parent = parent


class _Column:
    def __init__(self, name, table, data_type="Int64", source_column=None, col_type="Data"):
        self.Name = name
        self.Table = table
        self.Type = col_type
        self.DataType = data_type
        self.SourceColumn = source_column if source_column is not None else name
        self.SummarizeBy = "Sum"
        self.IsHidden = False
        self.FormatString = ""
        self.IsAvailableInMDX = True
        self.Description = ""
        self.IsKey = False


class _Rel:
    def __init__(self, frm, fcol, to, tcol):
        self.FromColumn = _Column(fcol, frm)
        self.ToColumn = _Column(tcol, to)


class _CalcItem:
    def __init__(self, name, expression):
        self.Name = name
        self.Expression = expression


class _CalcGroup:
    def __init__(self, items=()):
        self.CalculationItems = list(items)


class _Table:
    def __init__(self, name, measures=(), columns=()):
        self.Name = name
        self.Description = ""
        self.Measures = list(measures)
        self.Columns = [_Column(c, self) for c in columns]
        self.CalculationGroup = None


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
        self.added_calc_groups = []
        self.added_calc_items = []
        self.added_partitions = []
        self.added_columns = []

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
        self.added_partitions.append(kwargs)
        return kwargs

    def add_data_column(self, table_name, column_name, source_column=None, data_type="String", **kwargs):
        table = next(t for t in self.model.Tables if t.Name == table_name)
        col = _Column(column_name, table, data_type=data_type, source_column=source_column or column_name)
        table.Columns.append(col)
        self.added_columns.append(
            {
                "table_name": table_name,
                "column_name": column_name,
                "source_column": source_column or column_name,
                "data_type": data_type,
            }
        )

    def add_calculation_group(self, name, description=None, precedence=None):
        if any(t.Name == name for t in self.model.Tables):
            raise ValueError(f"Item '{name}' already exists in the collection.")
        table = _Table(name)
        table.CalculationGroup = _CalcGroup()
        self.model.Tables.append(table)
        self.added_calc_groups.append(name)

    def add_calculation_item(self, table_name, calculation_item_name, expression):
        table = next(t for t in self.model.Tables if t.Name == table_name)
        if table.CalculationGroup is None:
            table.CalculationGroup = _CalcGroup()
        items = table.CalculationGroup.CalculationItems
        if any(item.Name == calculation_item_name for item in items):
            raise ValueError(f"Item '{calculation_item_name}' already exists in the collection.")
        items.append(_CalcItem(calculation_item_name, expression))
        self.added_calc_items.append(calculation_item_name)


class _Expr:
    def __init__(self, name, expression="let Source = Lakehouse.Contents() in Source"):
        self.Name = name
        self.Expression = expression


class _ExprCollection(list):
    def Add(self, expr):
        self.append(expr)

    def __getitem__(self, key):
        if isinstance(key, int):
            return list.__getitem__(self, key)
        for expr in self:
            if expr.Name == key:
                return expr
        raise ValueError(
            f"An object with name '{key}' does not exist in the collection (Parameter 'name')"
        )


class _EntitySource:
    def __init__(self, entity, expr, schema="dbo"):
        self.EntityName = entity
        self.ExpressionSource = expr
        self.SchemaName = schema
        self.Name = entity

    def Clone(self):
        return _EntitySource(self.EntityName, self.ExpressionSource, self.SchemaName)


class _Partition:
    def __init__(self, name, source, mode="DirectLake"):
        self.Name = name
        self.Source = source
        self.Mode = mode

    def Clone(self):
        src = self.Source.Clone() if hasattr(self.Source, "Clone") else self.Source
        return _Partition(self.Name, src, self.Mode)


class _PartitionCollection(list):
    def Add(self, part):
        self.append(part)


class _TomMissingDatabaseQuery(_Tom):
    def add_entity_partition(
        self,
        table_name,
        entity_name,
        schema_name="dbo",
        expression_source="DatabaseQuery",
        **kwargs,
    ):
        source = kwargs.get("expression_source", expression_source)
        exprs = getattr(self.model, "Expressions", None) or []
        names = [getattr(expr, "Name", None) for expr in exprs]
        if source not in names:
            raise ValueError(
                f"An object with name '{source}' does not exist in the collection (Parameter 'name')"
            )
        self.added_partitions.append(
            {
                "table_name": table_name,
                "entity_name": entity_name,
                "schema_name": schema_name,
                "expression_source": source,
            }
        )


class _TomLabsDefaultDatabaseQuery(_Tom):
    def add_entity_partition(self, table_name, entity_name, schema_name="dbo"):
        raise ValueError(
            "An object with name 'DatabaseQuery' does not exist in the collection (Parameter 'name')"
        )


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


def test_apply_relationships_skips_missing_columns_until_framed():
    dim = _Table("dim_player", columns=("player_id",))
    fact = _Table("fact_player_career")
    tom = _Tom([dim, fact])
    out = apply_relationships(
        tom,
        [("fact_player_career", "player_id", "dim_player", "player_id", True)],
    )
    assert out["relationships_added"] == 0
    assert out["relationships_skipped_missing_columns"]


def test_star_relationships_skip_career_club_id():
    assert ("fact_player_career", "club_id", "dim_club", "club_id", True) not in STAR_RELATIONSHIPS


def test_apply_relationships_adds_when_keys_exist():
    dim = _Table("dim_player", columns=("player_id",))
    season = _Table("dim_season", columns=("season",))
    fact = _Table("fact_player_career", columns=("player_id", "season"))
    tom = _Tom([dim, season, fact])
    out = apply_relationships(
        tom,
        [
            ("fact_player_career", "player_id", "dim_player", "player_id", True),
            ("fact_player_career", "season", "dim_season", "season", True),
        ],
    )
    assert out["relationships_added"] == 2
    assert out["relationships_already_present"] == 0
    assert out["relationships_in_model"] == 2
    assert tom.added_rels[0]["from_cardinality"] == "Many"


def test_upsert_relocates_sprint_measures_onto_fair_value():
    home = _Table("fact_player_fair_value")
    hidden = _Table("_Measures")
    hidden.Measures.append(_Measure("Transfer ROI %", hidden))
    tom = _Tom([home, hidden])
    result = upsert_measures(tom, [("Transfer ROI %", "1", "0.0%", "Transfers")])
    assert result["home_table"] == "fact_player_fair_value"
    assert result["measures_added"] == 1
    assert result["measures_relocated_from_hidden"] == 1
    assert [m.Name for m in hidden.Measures] == []
    assert any(row["measure_name"] == "Transfer ROI %" for row in tom.added_measures)


def test_harden_model_hides_keys_and_sets_summarize_none():
    fact = _Table(
        "fact_transfers_roi",
        columns=("player_id", "to_club_id", "roi_12m_pct", "transfer_fee", "target_name"),
    )
    fact.Columns[2].DataType = "Double"
    fact.Columns[3].DataType = "Double"
    fact.Columns[4].DataType = "String"
    tom = _Tom([fact])
    stats = harden_model(tom)["hardening"]
    assert fact.Columns[0].IsHidden is True
    assert fact.Columns[1].IsHidden is True
    assert fact.Columns[0].SummarizeBy == "None"
    assert fact.Columns[4].SummarizeBy == "None"
    assert fact.Columns[4].IsHidden is False
    assert stats["hidden"] >= 2
    assert stats["summarize_none"] >= 3
    assert fact.Description


def test_wait_for_model_refresh_polls_until_completed():
    class Labs:
        def __init__(self):
            self.history = [
                pd.DataFrame({"Status": ["InProgress"], "StartTime": [1]}),
                pd.DataFrame({"Status": ["Completed"], "StartTime": [2]}),
            ]

        def refresh_semantic_model(self, dataset, workspace, wait_for_completion=False, **kwargs):
            self.waited = wait_for_completion

        def get_semantic_model_refresh_history(self, dataset, workspace):
            return self.history.pop(0)

    labs = Labs()
    slept = []
    out = wait_for_model_refresh(
        labs,
        None,
        dataset="Moneyball Fair Value",
        workspace="ws",
        poll_s=0.01,
        settle_s=0.01,
        sleep=slept.append,
    )
    assert out["status"] == "completed"
    assert labs.waited is True
    assert slept


def test_upsert_calculation_group_is_idempotent():
    tom = _Tom([])
    first = upsert_calculation_group(tom, CALCULATION_GROUP)
    assert first["calculation_group"] is True
    assert first["calculation_group_created"] is True
    assert first["calculation_items_added"] == len(CALCULATION_GROUP["items"])
    second = upsert_calculation_group(tom, CALCULATION_GROUP)
    assert second["calculation_group"] is True
    assert second["calculation_group_created"] is False
    assert second["calculation_items_added"] == 0
    assert second["calculation_items_updated"] == len(CALCULATION_GROUP["items"])
    assert second["calculation_group_error"] is None
    switcher = next(t for t in tom.model.Tables if t.Name == "Metric Switcher")
    names = [item.Name for item in switcher.CalculationGroup.CalculationItems]
    assert names == [item[0] for item in CALCULATION_GROUP["items"]]


def test_upsert_calculation_group_reports_success_when_items_already_exist():
    table = _Table("Metric Switcher")
    table.CalculationGroup = _CalcGroup(
        [_CalcItem(name, "old") for name, _expr in CALCULATION_GROUP["items"]]
    )
    tom = _Tom([table])
    out = upsert_calculation_group(tom, CALCULATION_GROUP)
    assert out["calculation_group"] is True
    assert out["calculation_items_updated"] == len(CALCULATION_GROUP["items"])
    assert table.CalculationGroup.CalculationItems[0].Expression == "[Market Value EUR]"


def test_measure_vertipaq_size_retries_then_uses_dax_fallback():
    class Labs:
        def vertipaq_analyzer(self, dataset, workspace):
            raise RuntimeError("FabricAdomdException")

        def list_tables(self, dataset, workspace, extended=True):
            raise RuntimeError("no list_tables")

    class Fabric:
        def evaluate_dax(self, dataset, workspace, dax_string):
            if "USED_SIZE" in dax_string:
                raise RuntimeError("Column 'USED_SIZE' cannot be found")
            if "STORAGETABLECOLUMNSEGMENTS" in dax_string:
                return pd.DataFrame({"TABLE_ID": [1, 2], "UsedSize": [100, 250]})
            if "STORAGETABLES" in dax_string:
                return pd.DataFrame({"Name": ["a"], "RowCount": [10]})
            return pd.DataFrame({"Value": [1]})

    out = measure_vertipaq_size(
        Labs(),
        Fabric(),
        dataset="ds",
        workspace="ws",
        retries=2,
        sleep=lambda _s: None,
    )
    assert out["vertipaq_total_size_bytes"] == 350
    assert out["vertipaq_method"] == "evaluate_dax_INFO.STORAGETABLECOLUMNSEGMENTS"
    assert out["vertipaq_error"] is None


def test_measure_vertipaq_size_introspects_storagetables_usedsize():
    class Labs:
        def vertipaq_analyzer(self, dataset, workspace):
            raise RuntimeError("An unexpected exception occurred")

        def list_tables(self, dataset, workspace, extended=True):
            raise RuntimeError("no list_tables")

    class Fabric:
        def evaluate_dax(self, dataset, workspace, dax_string):
            if "USED_SIZE" in dax_string:
                raise RuntimeError("Column 'USED_SIZE' cannot be found")
            if "STORAGETABLECOLUMNSEGMENTS" in dax_string:
                raise RuntimeError("STORAGETABLECOLUMNSEGMENTS unavailable")
            if "STORAGETABLECOLUMNS" in dax_string:
                raise RuntimeError("STORAGETABLECOLUMNS unavailable")
            if "STORAGETABLES" in dax_string:
                return pd.DataFrame({"[Name]": ["DimPlayer"], "[UsedSize]": [512]})
            return pd.DataFrame({"Value": [1]})

    out = measure_vertipaq_size(
        Labs(),
        Fabric(),
        dataset="ds",
        workspace="ws",
        retries=1,
        sleep=lambda _s: None,
    )
    assert out["vertipaq_total_size_bytes"] == 512
    assert out["vertipaq_method"] == "evaluate_dax_INFO.STORAGETABLES"


def test_measure_vertipaq_size_never_reports_fake_zero():
    class Labs:
        def vertipaq_analyzer(self, dataset, workspace):
            raise RuntimeError("boom")

        def list_tables(self, dataset, workspace, extended=True):
            return pd.DataFrame({"Name": ["a"], "Total Size": [0]})

    out = measure_vertipaq_size(
        Labs(), None, dataset="ds", workspace="ws", retries=1, sleep=lambda _s: None
    )
    assert out["vertipaq_total_size_bytes"] is None
    assert out["vertipaq_method"] == "failed"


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
            "fact_age_curve_point": {"age", "position", "predicted_mv_eur"},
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


class _DeltaSDF:
    def __init__(self, frame: pd.DataFrame):
        self._frame = frame
        self.columns = list(frame.columns)
        fields = []
        for col in frame.columns:
            simple = "double" if pd.api.types.is_numeric_dtype(frame[col]) else "string"
            fields.append(SimpleNamespace(name=col, dataType=SimpleNamespace(simpleString=lambda s=simple: s)))
        self.schema = SimpleNamespace(fields=fields)

    def count(self):
        return len(self._frame)

    def toPandas(self):
        return self._frame.copy()

    def withColumn(self, name, _expr):
        return self


class _DeltaWriter:
    def __init__(self, spark, frame):
        self._spark = spark
        self._frame = frame

    def format(self, *_args, **_kwargs):
        return self

    def mode(self, *_args, **_kwargs):
        return self

    def option(self, *_args, **_kwargs):
        return self

    def saveAsTable(self, name):
        self._spark.tables[name] = self._frame.copy()
        self._spark.written[name] = self._frame.copy()


class _WriteSDF(_DeltaSDF):
    def __init__(self, spark, frame):
        super().__init__(frame)
        self._spark = spark

    @property
    def write(self):
        return _DeltaWriter(self._spark, self._frame)


class _DeltaSpark:
    def __init__(self, tables):
        self.tables = {k: v.copy() for k, v in tables.items()}
        self.written = {}
        self.conf = SimpleNamespace(set=lambda *a, **k: None)

    def table(self, name):
        if name not in self.tables:
            raise RuntimeError(f"missing {name}")
        return _DeltaSDF(self.tables[name])

    def createDataFrame(self, frame):
        return _WriteSDF(self, frame)


def test_reconcile_delta_adds_paid_transfer_columns_from_eval():
    diag = pd.DataFrame(
        {
            "model_name": ["xgboost", "ols"],
            "model_version": ["adv-1", "adv-1"],
            "split_name": ["test", "test"],
            "mae_eur": [1.0, 2.0],
        }
    )
    paid = pd.DataFrame({"abs_error_eur": [10.0, 30.0]})
    spark = _DeltaSpark({"fact_model_diagnostics": diag, "fact_paid_transfer_eval": paid})
    table = _Table(
        "fact_model_diagnostics",
        columns=("model_name", "model_version", "split_name", "mae_eur", "paid_transfer_mae_eur", "paid_transfer_n"),
    )
    table.Columns[-2].DataType = "Double"
    table.Columns[-1].DataType = "Int64"
    tom = _Tom([table])
    out = reconcile_delta_to_tom(spark, tom)
    written = spark.written["fact_model_diagnostics"]
    assert "paid_transfer_mae_eur" in written.columns
    assert "paid_transfer_n" in written.columns
    tree_row = written[written["model_name"] == "xgboost"].iloc[0]
    assert tree_row["paid_transfer_mae_eur"] == 20.0
    assert tree_row["paid_transfer_n"] == 2
    assert "fact_model_diagnostics" in out["delta_columns_added"]


def test_reframe_rebinds_rownumber_only_tables_when_delta_has_columns():
    table = _Table("fact_player_similarity")
    table.Columns = [_Column("RowNumber", table, col_type="RowNumber", source_column="")]
    tom = _Tom([table])
    spark = _DeltaSpark(
        {"fact_player_similarity": pd.DataFrame({"target_player_id": [1], "similar_player_id": [2]})}
    )
    out = reframe_unframed_entity_tables(tom, spark)
    assert out["rebound_partitions"] == ["fact_player_similarity"]
    assert tom.added_partitions


def _framed_and_unframed(expr_name="DirectLakeOneLake"):
    expr = _Expr(expr_name)
    framed = _Table("fact_player_fair_value", columns=("player_id", "fair_value_eur"))
    framed.Partitions = _PartitionCollection(
        [_Partition("fact_player_fair_value", _EntitySource("fact_player_fair_value", expr))]
    )
    unframed = _Table("fact_player_similarity")
    unframed.Columns = [_Column("RowNumber", unframed, col_type="RowNumber", source_column="")]
    unframed.Partitions = _PartitionCollection()
    return expr, framed, unframed


def test_discover_direct_lake_expression_source_uses_framed_partition_not_databasequery():
    expr, framed, unframed = _framed_and_unframed("LakehouseOneLake")
    tom = _Tom([framed, unframed])
    tom.model.Expressions = _ExprCollection([expr])
    discovered = discover_direct_lake_expression_source(tom)
    assert discovered["expression_name"] == "LakehouseOneLake"
    assert "DatabaseQuery" not in discovered["expression_names"]
    assert discovered["expression_object"] is expr


def test_reframe_reuses_live_expression_source_when_databasequery_missing():
    expr, framed, unframed = _framed_and_unframed("DirectLakeOneLake")
    tom = _TomMissingDatabaseQuery([framed, unframed])
    tom.model.Expressions = _ExprCollection([expr])
    spark = _DeltaSpark(
        {"fact_player_similarity": pd.DataFrame({"target_player_id": [1], "similar_player_id": [2]})}
    )
    out = reframe_unframed_entity_tables(tom, spark)
    assert out["rebound_partitions"] == ["fact_player_similarity"]
    assert out["expression_name"] == "DirectLakeOneLake"
    assert tom.added_partitions
    assert tom.added_partitions[0]["expression_source"] == "DirectLakeOneLake"
    assert bind_entity_partition(tom, "fact_player_similarity") in {"bound", "updated", "cloned", "added", "present"}


def test_reframe_clones_framed_partition_when_labs_requires_missing_databasequery():
    expr, framed, unframed = _framed_and_unframed("Lakehouse")
    gold = _Table("gold_model_health")
    gold.Columns = [_Column("RowNumber-0", gold, col_type="RowNumber", source_column="")]
    gold.Partitions = _PartitionCollection()
    tom = _TomLabsDefaultDatabaseQuery([framed, gold])
    tom.model.Expressions = _ExprCollection([expr])
    spark = _DeltaSpark({"gold_model_health": pd.DataFrame({"status": ["ok"]})})
    out = reframe_unframed_entity_tables(tom, spark)
    assert out["rebound_partitions"] == ["gold_model_health"]
    assert out["still_unframed"] == []
    assert gold.Partitions
    rebound = gold.Partitions[0]
    assert rebound.Source.EntityName == "gold_model_health"
    assert rebound.Source.ExpressionSource is expr
    assert rebound.Mode == "DirectLake"


def test_reframe_adds_delta_columns_so_tom_lists_real_fields():
    table = _Table("fact_player_similarity")
    table.Columns = [_Column("RowNumber-2662979B", table, col_type="RowNumber", source_column="")]
    tom = _Tom([table])
    spark = _DeltaSpark(
        {
            "fact_player_similarity": pd.DataFrame(
                {"target_player_id": [1], "similar_player_id": [2], "similarity_score": [0.9]}
            )
        }
    )
    out = reframe_unframed_entity_tables(tom, spark)
    names = {col.Name for col in table.Columns}
    assert "target_player_id" in names
    assert "similar_player_id" in names
    assert "similarity_score" in names
    assert set(out["columns_added"]["fact_player_similarity"]) == {
        "similar_player_id",
        "similarity_score",
        "target_player_id",
    }
    again = ensure_tom_columns_from_delta(tom, spark)
    assert again["columns_added"] == {}
