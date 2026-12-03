"""Direct Lake / TOM helpers used by notebook 09. No invented BPA or VertiPaq numbers."""

from __future__ import annotations

import inspect
import json
import time
from typing import Any, Callable, Iterable

from moneyball_fabric.dax import ALL_GOLD_TABLES, ALL_MEASURES, CALCULATION_GROUP, STAR_RELATIONSHIPS

# Tables notebook 09 must bind into the live Direct Lake model if they exist in the lakehouse.
REQUIRED_DIRECT_LAKE_TABLES: tuple[str, ...] = (
    "dim_league_tier",
    "dim_age_curve",
    "fact_age_curve_point",
    "fact_player_valuation_history",
    "fact_transfers_roi",
    "fact_player_career",
    "fact_player_similarity",
    "fact_model_diagnostics",
    "gold_model_diagnostics",
    "gold_data_quality_results",
    "gold_sprint_metrics",
    "gold_model_health",
)

LIVE_MEASURE_HOME_DEFAULT = "fact_player_fair_value"

HIDE_EXACT = {
    "date_key",
    "club_id",
    "player_id",
    "competition_id",
    "season_id",
    "from_club_id",
    "to_club_id",
    "current_club_id",
    "current_club_domestic_competition_id",
    "target_player_id",
    "similar_player_id",
    "transfer_id",
    "from_competition_id",
    "to_competition_id",
}

PROTECTED_COLS = {
    ("dim_player", "name"),
    ("dim_player", "position"),
    ("dim_club", "name"),
    ("dim_competition", "league_name"),
    ("dim_season", "season_label"),
    ("dim_date", "date"),
    ("dim_league_tier", "league_name"),
    ("dim_league_tier", "tier_group"),
    ("dim_age_curve", "position"),
    ("dim_age_curve", "peak_age"),
    ("dim_age_curve", "r2"),
    ("dim_age_curve", "n_obs"),
    ("fact_player_fair_value", "shap_driver_1_label"),
    ("fact_player_fair_value", "shap_driver_2_label"),
    ("fact_player_fair_value", "shap_driver_3_label"),
    ("fact_player_fair_value", "is_latest_snapshot"),
    ("fact_player_fair_value", "split_name"),
    ("fact_player_valuation_history", "date"),
    ("fact_player_valuation_history", "market_value_in_eur"),
    ("fact_age_curve_point", "age"),
    ("fact_age_curve_point", "position"),
    ("fact_age_curve_point", "predicted_mv_eur"),
    ("fact_player_similarity", "similarity_score"),
    ("fact_player_similarity", "fair_value_gap_eur"),
    ("fact_player_similarity", "target_name"),
    ("fact_player_similarity", "similar_name"),
    ("fact_player_similarity", "rank"),
    ("fact_player_similarity", "market_value_gap_eur"),
    ("fact_transfers_roi", "roi_12m_pct"),
    ("fact_transfers_roi", "transfer_fee"),
}

PROTECTED_TABLES = {
    "gold_model_metrics",
    "fact_model_diagnostics",
    "gold_model_health",
    "gold_model_diagnostics",
    "gold_data_quality_results",
    "gold_sprint_metrics",
}

TABLE_DESC = {
    "dim_player": "Player dimension (Transfermarkt): name, position, nationality, birth date.",
    "dim_club": "Club dimension: club name and domestic competition.",
    "dim_competition": "Competition / league dimension used for league slicers.",
    "dim_season": "Season dimension (season_label such as 2025/26).",
    "dim_date": "Calendar date dimension (marked as date table).",
    "dim_league_tier": "Competition tier / strength grouping for league-arbitrage views.",
    "dim_age_curve": "Position-level quadratic age curve (peak age, R2, observation count).",
    "fact_player_fair_value": "One row per player snapshot: market value, tree/OLS fair value, valuation gap, undervalued z-score and top-3 SHAP drivers. Holds all DAX measures.",
    "fact_player_valuation": "Observed Transfermarkt market-value listings over time.",
    "fact_transfer": "Player transfers incl. fee and paid-transfer flag.",
    "fact_paid_transfer_eval": "Paid transfers evaluated against model fair value (transfer surplus).",
    "fact_model_diagnostics": "OLS vs. LightGBM/XGBoost/CatBoost diagnostics per split (rows, log R2, MAE, MedAE).",
    "fact_player_valuation_history": "Full player valuation history with YoY growth for trajectory visuals.",
    "fact_transfers_roi": "Paid transfers with 12/24-month market-value ROI vs fee.",
    "fact_player_career": "Player x season minutes, availability and per-90 efficiency, plus career-to-date.",
    "fact_player_similarity": "Replacement Finder cosine/kNN peers per target player.",
    "fact_age_curve_point": "Age-curve fitted points used by the Valuation Trajectory page.",
    "gold_model_diagnostics": "Residual/calibration groups plus split-level model comparison.",
    "gold_data_quality_results": "Great-Expectations-style PySpark check results from notebook 08.",
    "gold_sprint_metrics": "Per-notebook sprint metric dump (never invented).",
    "gold_model_health": "Governance run log: BPA, VertiPaq and Direct Lake fallback checks.",
    "gold_model_metrics": "Headline model quality metrics for the showcase.",
}

MEASURE_DESC = {
    "Market Value EUR": "Latest-snapshot market value per player, summed over the current filter context.",
    "Fair Value EUR": "Latest-snapshot LightGBM (tree) fair value per player, summed over the current filter context.",
    "Fair Value OLS EUR": "Latest-snapshot OLS baseline fair value per player, summed over the current filter context.",
    "Valuation Gap EUR": "Fair value minus market value (latest snapshot); positive = undervalued.",
    "Valuation Gap %": "Valuation Gap EUR divided by Market Value EUR.",
    "Observed Market Value (listings) EUR": "Sum of observed Transfermarkt market-value listings.",
    "Undervalued Score": "Average undervalued z-score over latest snapshots; higher = more undervalued.",
    "Players Evaluated": "Distinct players with a model fair value in the current filter context.",
    "Paid Transfer Fee EUR": "Total fees of paid transfers.",
    "Transfer Surplus EUR": "Fair value at transfer minus fee paid, summed over evaluated paid transfers.",
    "Club Transfer Efficiency %": "Transfer Surplus EUR divided by Paid Transfer Fee EUR.",
    "Model MAE EUR": "Mean absolute error (EUR) of the tree model on the test split.",
    "Model R2 Log": "R-squared on log(value) of the tree model on the test split.",
    "YoY Valuation Growth": "Average year-over-year market-value growth from fact_player_valuation_history.",
    "Transfer ROI %": "Average 12-month market-value ROI versus transfer fee.",
    "Transfer ROI 24m %": "Average 24-month market-value ROI versus transfer fee.",
    "Undervaluation Index": "Min-max scaled Undervalued Score in the current filter context.",
    "Age-Adjusted Fair Value": "Fair value after age-curve residual adjustment.",
    "Dynamic Top-N Rank": "Dense rank of Undervalued Score over selected players.",
    "Peer Similarity Score": "Average Replacement Finder cosine similarity.",
    "Peer Fair Value Gap EUR": "Average fair-value gap versus similar players.",
    "Replacement Name": "Similar player name looked up from dim_player via similar_player_id.",
    "Target Name": "Target player name looked up from dim_player via target_player_id.",
    "Direct Lake Fallbacks": "Count of Direct Lake tables that fell back to DirectQuery/import.",
    "BPA Warnings": "Best Practice Analyzer warning count from the latest governance run.",
    "BPA Errors": "Best Practice Analyzer error count from the latest governance run.",
    "VertiPaq Size MB": "Semantic model VertiPaq size in megabytes from the latest governance run.",
}

NUMERIC_TYPES = {"Int64", "Double", "Decimal", "Int32", "Int16", "int64", "float64"}
INT_TYPES = {"Int64", "Int32", "Int16", "int64"}
PLAIN_INT_HINTS = ("year", "season", "rank", "shirt")

_REFRESH_OK = ("complet", "success", "succeed", "finished", "done")
_REFRESH_BAD = ("fail", "cancel", "disabled", "abort")
_REFRESH_BUSY = ("progress", "pending", "running", "queued", "notstarted", "not started", "unknown")


def logical_table_name(name: str | None) -> str:
    token = str(name or "").strip()
    if token.lower().startswith("dbo."):
        return token.split(".", 1)[1]
    return token


def table_name_set(tom: Any) -> set[str]:
    return {str(t.Name) for t in tom.model.Tables}


def resolve_table_name(tom: Any, logical: str) -> str | None:
    names = table_name_set(tom)
    if logical in names:
        return logical
    dbo = f"dbo.{logical}"
    if dbo in names:
        return dbo
    for name in names:
        if logical_table_name(name) == logical:
            return name
    return None


def iter_measures(tom: Any) -> list[tuple[str, Any]]:
    """Yield (table_name, measure) using tom.all_measures() when present."""
    found: list[tuple[str, Any]] = []
    all_fn = getattr(tom, "all_measures", None)
    if callable(all_fn):
        try:
            for measure in all_fn():
                parent = getattr(measure, "Parent", None) or getattr(measure, "Table", None)
                table_name = getattr(parent, "Name", None)
                found.append((str(table_name) if table_name else "", measure))
            if found:
                return found
        except Exception:
            found = []
    for table in tom.model.Tables:
        for measure in getattr(table, "Measures", []) or []:
            found.append((str(table.Name), measure))
    return found


def measure_home_table(tom: Any, default: str = LIVE_MEASURE_HOME_DEFAULT) -> str:
    """Prefer the live 05 home table so the 8-page report can bind sprint measures."""
    resolved = resolve_table_name(tom, default)
    if resolved:
        return resolved
    indexed = {measure.Name: table for table, measure in iter_measures(tom)}
    for name, _, _, _ in ALL_MEASURES:
        if name in indexed and indexed[name]:
            return indexed[name]
    return default


def remove_measure(tom: Any, table_name: str, measure_name: str) -> bool:
    table = next((t for t in tom.model.Tables if t.Name == table_name), None)
    if table is None:
        return False
    measures = getattr(table, "Measures", None)
    if measures is None:
        return False
    if hasattr(measures, "Remove"):
        try:
            measures.Remove(measure_name)
            return True
        except Exception:
            try:
                item = next(m for m in measures if getattr(m, "Name", None) == measure_name)
                measures.Remove(item)
                return True
            except Exception:
                return False
    kept = [m for m in list(measures) if getattr(m, "Name", None) != measure_name]
    if len(kept) == len(list(measures)):
        return False
    table.Measures = kept
    return True


def upsert_measures(
    tom: Any,
    measures: Iterable[tuple[str, str, str, str]] = ALL_MEASURES,
    *,
    default_table: str = LIVE_MEASURE_HOME_DEFAULT,
) -> dict[str, Any]:
    """Update existing measures wherever they live; ensure copies on the live home table."""
    indexed: dict[str, list[tuple[str, Any]]] = {}
    for table, measure in iter_measures(tom):
        indexed.setdefault(measure.Name, []).append((table, measure))
    home = measure_home_table(tom, default=default_table)
    created = updated = relocated = 0
    skipped: list[str] = []
    for name, expression, fmt, folder in measures:
        hits = indexed.get(name, [])
        for table, measure in hits:
            try:
                measure.Expression = expression
                measure.FormatString = fmt
                measure.DisplayFolder = folder
                if not (getattr(measure, "Description", None) or "").strip():
                    measure.Description = MEASURE_DESC.get(name, f"DAX measure ({folder}).")
                updated += 1
            except Exception as exc:
                skipped.append(f"{name}@{table}: {exc}")
        on_home = any(logical_table_name(table) == logical_table_name(home) for table, _ in hits)
        if not on_home:
            try:
                tom.add_measure(
                    table_name=home,
                    measure_name=name,
                    expression=expression,
                    format_string=fmt,
                    display_folder=folder,
                )
                created += 1
            except Exception as exc:
                skipped.append(f"{name}@{home}: {exc}")
        for table, _measure in hits:
            hidden_table = logical_table_name(table).lower() in {"_measures", "measures"}
            if hidden_table and logical_table_name(table) != logical_table_name(home):
                if remove_measure(tom, table, name):
                    relocated += 1
    return {
        "home_table": home,
        "measures_added": created,
        "measures_updated": updated,
        "measures_relocated_from_hidden": relocated,
        "measures_skipped": skipped,
    }


def _already_exists_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "already exists" in text or "duplicate" in text


def _calculation_group_table(tom: Any, name: str) -> Any | None:
    target = str(name or "").strip().lower()
    for table in tom.model.Tables:
        if str(getattr(table, "Name", "")).strip().lower() == target:
            return table
    return None


def _iter_named_collection(collection: Any) -> list[Any]:
    if collection is None:
        return []
    try:
        return list(collection)
    except TypeError:
        try:
            return [collection[i] for i in range(len(collection))]
        except Exception:
            return []


def _calculation_items_by_name(table: Any) -> dict[str, Any]:
    found: dict[str, Any] = {}
    if table is None:
        return found
    collections = []
    calc_group = getattr(table, "CalculationGroup", None)
    if calc_group is not None:
        collections.append(getattr(calc_group, "CalculationItems", None))
    collections.append(getattr(table, "CalculationItems", None))
    for collection in collections:
        for item in _iter_named_collection(collection):
            item_name = getattr(item, "Name", None)
            if item_name:
                found[str(item_name)] = item
    return found


def _add_calculation_group(tom: Any, name: str, precedence: int, description: str) -> None:
    fn = getattr(tom, "add_calculation_group", None)
    if not callable(fn):
        raise AttributeError("tom.add_calculation_group is not available")
    try:
        fn(name=name, description=description, precedence=precedence)
        return
    except TypeError:
        pass
    try:
        fn(name, precedence)
        return
    except TypeError:
        fn(name)


def _add_calculation_item(tom: Any, table_name: str, item_name: str, expression: str) -> None:
    fn = getattr(tom, "add_calculation_item", None)
    if not callable(fn):
        raise AttributeError("tom.add_calculation_item is not available")
    try:
        fn(table_name=table_name, calculation_item_name=item_name, expression=expression)
        return
    except TypeError:
        pass
    try:
        fn(table_name=table_name, name=item_name, expression=expression)
        return
    except TypeError:
        fn(table_name, item_name, expression)


def upsert_calculation_group(
    tom: Any, spec: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Create or refresh the Metric Switcher. Re-apply must not fail if items exist."""
    spec = spec or CALCULATION_GROUP
    name = str(spec["name"])
    items = list(spec.get("items") or [])
    precedence = int(spec.get("precedence") or 10)
    description = str(spec.get("description") or "Primary KPI switcher")
    created = False
    added = 0
    updated = 0
    present = 0
    errors: list[str] = []

    table = _calculation_group_table(tom, name)
    if table is None:
        try:
            _add_calculation_group(tom, name, precedence, description)
            created = True
            table = _calculation_group_table(tom, name)
        except Exception as exc:
            if _already_exists_error(exc):
                table = _calculation_group_table(tom, name)
            else:
                return {
                    "calculation_group": False,
                    "calculation_group_created": False,
                    "calculation_items_added": 0,
                    "calculation_items_updated": 0,
                    "calculation_items_present": 0,
                    "calculation_items_errors": [str(exc)],
                    "calculation_group_error": str(exc),
                }

    existing = _calculation_items_by_name(table)
    for item_name, expression in items:
        hit = existing.get(item_name)
        if hit is not None:
            try:
                if getattr(hit, "Expression", None) != expression:
                    hit.Expression = expression
                updated += 1
                present += 1
            except Exception as exc:
                # Item is already in the model and usable even if expression could not be written.
                present += 1
                errors.append(f"{item_name}: update {exc}")
            continue
        try:
            _add_calculation_item(tom, name, item_name, expression)
            added += 1
            present += 1
            existing[item_name] = object()
        except Exception as exc:
            if _already_exists_error(exc):
                present += 1
                try:
                    existing = _calculation_items_by_name(_calculation_group_table(tom, name) or table)
                    hit = existing.get(item_name)
                    if hit is not None and getattr(hit, "Expression", None) != expression:
                        hit.Expression = expression
                        updated += 1
                except Exception:
                    pass
            else:
                errors.append(f"{item_name}: {exc}")

    usable = table is not None and present >= len(items)
    if not usable and table is not None and present > 0 and not items:
        usable = True
    if not usable and table is not None and len(items) == 0:
        usable = True
    return {
        "calculation_group": bool(usable),
        "calculation_group_created": created,
        "calculation_items_added": added,
        "calculation_items_updated": updated,
        "calculation_items_present": present,
        "calculation_items_errors": errors,
        "calculation_group_error": None if usable else ("; ".join(errors) or "calculation group not present"),
    }


def relationship_tuple(rel: Any) -> tuple[str, str, str, str]:
    from_col = getattr(rel, "FromColumn", None)
    to_col = getattr(rel, "ToColumn", None)
    from_table = getattr(getattr(from_col, "Table", None), "Name", None) or getattr(
        getattr(rel, "FromTable", None), "Name", None
    )
    to_table = getattr(getattr(to_col, "Table", None), "Name", None) or getattr(
        getattr(rel, "ToTable", None), "Name", None
    )
    from_name = getattr(from_col, "Name", None) or getattr(rel, "FromColumnName", None)
    to_name = getattr(to_col, "Name", None) or getattr(rel, "ToColumnName", None)
    return (
        logical_table_name(from_table),
        str(from_name),
        logical_table_name(to_table),
        str(to_name),
    )


def table_column_names(tom: Any, table_name: str) -> set[str]:
    table = next((t for t in tom.model.Tables if t.Name == table_name), None)
    if table is None:
        return set()
    return {str(c.Name) for c in getattr(table, "Columns", []) or []}


def _add_relationship_tom_object(
    tom: Any, left: str, from_col: str, right: str, to_col: str, active: bool
) -> None:
    from_table = next(t for t in tom.model.Tables if t.Name == left)
    to_table = next(t for t in tom.model.Tables if t.Name == right)
    from_column = next(c for c in from_table.Columns if c.Name == from_col)
    to_column = next(c for c in to_table.Columns if c.Name == to_col)
    rels = tom.model.Relationships
    sample = next(iter(rels), None)
    rel: Any
    if sample is not None:
        rel = type(sample)()
    else:
        from Microsoft.AnalysisServices.Tabular import (  # type: ignore
            RelationshipEndCardinality,
            SingleColumnRelationship,
        )

        rel = SingleColumnRelationship()
        rel.FromCardinality = RelationshipEndCardinality.Many
        rel.ToCardinality = RelationshipEndCardinality.One
    rel.FromColumn = from_column
    rel.ToColumn = to_column
    if hasattr(rel, "IsActive"):
        rel.IsActive = bool(active)
    name = f"{logical_table_name(left)}_{from_col}__{logical_table_name(right)}_{to_col}"
    if hasattr(rel, "Name"):
        rel.Name = name[:100]
    if hasattr(rels, "Add"):
        rels.Add(rel)
    else:
        rels.append(rel)


def try_add_relationship(
    tom: Any, left: str, from_col: str, right: str, to_col: str, active: bool
) -> None:
    """Try several sempy_labs / TOM signatures. Raises the last error if all fail."""
    add_fn = getattr(tom, "add_relationship", None)
    attempts: list[str] = []
    kw_attempts: list[dict[str, Any]] = [
        {
            "from_table": left,
            "from_column": from_col,
            "to_table": right,
            "to_column": to_col,
            "from_cardinality": "Many",
            "to_cardinality": "One",
            "is_active": active,
        },
        {
            "from_table": left,
            "from_column": from_col,
            "to_table": right,
            "to_column": to_col,
            "from_cardinality": "many",
            "to_cardinality": "one",
            "is_active": active,
        },
        {
            "from_table": left,
            "from_column": from_col,
            "to_table": right,
            "to_column": to_col,
            "from_cardinality": "One",
            "to_cardinality": "One",
            "is_active": active,
        },
        {
            "from_table": left,
            "from_column": from_col,
            "to_table": right,
            "to_column": to_col,
            "is_active": active,
        },
    ]
    if callable(add_fn):
        for kwargs in kw_attempts:
            try:
                add_fn(**kwargs)
                return
            except TypeError as exc:
                attempts.append(f"kwargs TypeError: {exc}")
                try:
                    add_fn(left, from_col, right, to_col, "Many", "One", active)
                    return
                except Exception as exc2:
                    attempts.append(f"positional: {exc2}")
            except Exception as exc:
                attempts.append(str(exc))
    try:
        _add_relationship_tom_object(tom, left, from_col, right, to_col, active)
        return
    except Exception as exc:
        attempts.append(f"tom_object: {exc}")
    raise RuntimeError("; ".join(attempts[-6:]) or "add_relationship failed")


def apply_relationships(
    tom: Any, relationships: Iterable[tuple[str, str, str, str, bool]] = STAR_RELATIONSHIPS
) -> dict[str, Any]:
    existing = {relationship_tuple(rel) for rel in tom.model.Relationships}
    added = 0
    already = 0
    skipped_missing: list[str] = []
    skipped_columns: list[str] = []
    errors: list[str] = []
    for from_table, from_col, to_table, to_col, active in relationships:
        left = resolve_table_name(tom, from_table)
        right = resolve_table_name(tom, to_table)
        label = f"{from_table}[{from_col}] -> {to_table}[{to_col}]"
        if left is None or right is None:
            skipped_missing.append(label)
            continue
        left_cols = table_column_names(tom, left)
        right_cols = table_column_names(tom, right)
        if from_col not in left_cols or to_col not in right_cols:
            skipped_columns.append(
                f"{label} (have {from_table}={sorted(left_cols)[:12]} {to_table}={sorted(right_cols)[:12]})"
            )
            continue
        key = (logical_table_name(left), from_col, logical_table_name(right), to_col)
        if key in existing:
            already += 1
            continue
        try:
            try_add_relationship(tom, left, from_col, right, to_col, active)
            added += 1
            existing.add(key)
        except Exception as exc:
            errors.append(f"{key}: {exc}")
    return {
        "relationships_added": added,
        "relationships_already_present": already,
        "relationships_skipped_missing_tables": skipped_missing,
        "relationships_skipped_missing_columns": skipped_columns,
        "relationships_errors": errors,
        "relationships_in_model": len(existing),
    }


def add_entity_table(tom: Any, logical_name: str, *, schema_name: str | None = None) -> str:
    """Add a Direct Lake entity table if missing. Returns present|added|error:..."""
    if resolve_table_name(tom, logical_name) is not None:
        return "present"
    try:
        if hasattr(tom, "add_table"):
            tom.add_table(name=logical_name)
        else:
            raise AttributeError("tom.add_table is not available")
        bind_entity_partition(tom, logical_name, schema_name=schema_name)
        return "added"
    except Exception as exc:
        return f"error: {exc}"


def _iter_named_expressions(tom: Any) -> list[Any]:
    exprs = getattr(getattr(tom, "model", None), "Expressions", None)
    if exprs is None:
        return []
    try:
        return list(exprs)
    except TypeError:
        try:
            return [exprs[i] for i in range(len(exprs))]
        except Exception:
            return []


def named_expression_names(tom: Any) -> list[str]:
    names: list[str] = []
    for expr in _iter_named_expressions(tom):
        name = getattr(expr, "Name", None)
        if name:
            names.append(str(name))
    return names


def _get_named_expression(tom: Any, name: str) -> Any | None:
    target = str(name or "").strip().lower()
    for expr in _iter_named_expressions(tom):
        if str(getattr(expr, "Name", "")).strip().lower() == target:
            return expr
    exprs = getattr(getattr(tom, "model", None), "Expressions", None)
    if exprs is None:
        return None
    try:
        return exprs[name]
    except Exception:
        return None


def _partition_expression_source(partition: Any) -> Any | None:
    source = getattr(partition, "Source", None)
    if source is None:
        return None
    for attr in ("ExpressionSource", "expressionSource"):
        value = getattr(source, attr, None)
        if value is not None:
            return value
    return None


def _expression_name_of(obj: Any) -> str | None:
    if obj is None:
        return None
    if isinstance(obj, str):
        token = obj.strip()
        return token or None
    name = getattr(obj, "Name", None)
    if name:
        return str(name)
    token = str(obj).strip()
    if token.startswith("<") or "object at 0x" in token.lower():
        return None
    return token or None


def discover_direct_lake_expression_source(tom: Any) -> dict[str, Any]:
    """Reuse the NamedExpression already-framed Direct Lake tables use.

    Do not assume ``DatabaseQuery`` — Direct Lake on OneLake models often use a
    different shared expression. Create a name only if a framed partition
    references one that is truly missing from model.Expressions.
    """
    collection_names = named_expression_names(tom)
    from_partitions: list[str] = []
    sample_source = None
    sample_partition = None
    sample_schema: Any = None
    sample_entity_name: str | None = None
    for table in getattr(getattr(tom, "model", None), "Tables", []) or []:
        if not table_data_column_names(table):
            continue
        for part in getattr(table, "Partitions", []) or []:
            src = getattr(part, "Source", None)
            expr = _partition_expression_source(part)
            if sample_partition is None and src is not None:
                sample_partition = part
                sample_source = expr
                if hasattr(src, "SchemaName"):
                    sample_schema = getattr(src, "SchemaName")
                sample_entity_name = str(getattr(src, "EntityName", "") or "") or None
            name = _expression_name_of(expr)
            if name:
                from_partitions.append(name)
    chosen = None
    for name in from_partitions:
        if name in collection_names:
            chosen = name
            break
    if chosen is None and from_partitions:
        chosen = from_partitions[0]
    if chosen is None and collection_names:
        chosen = collection_names[0]
    expr_obj = sample_source
    if chosen:
        expr_obj = _get_named_expression(tom, chosen) or sample_source
    return {
        "expression_name": chosen,
        "expression_names": collection_names,
        "partition_expression_names": list(dict.fromkeys(from_partitions)),
        "expression_object": expr_obj,
        "sample_partition": sample_partition,
        "schema_name": "dbo" if sample_schema is None else sample_schema,
        "sample_entity_name": sample_entity_name,
    }


def ensure_named_expression(tom: Any, *, name: str | None, template: Any | None) -> Any | None:
    """Add a NamedExpression only when a framed partition names one that is missing."""
    if not name:
        return template
    existing = _get_named_expression(tom, name)
    if existing is not None:
        return existing
    if template is None:
        return None
    exprs = getattr(getattr(tom, "model", None), "Expressions", None)
    if exprs is not None and hasattr(exprs, "Add"):
        try:
            exprs.Add(template)
            return template
        except Exception:
            pass
    add_fn = getattr(tom, "add_expression", None)
    if callable(add_fn):
        expression = getattr(template, "Expression", None) or getattr(template, "Kind", None)
        try:
            add_fn(name=name, expression=getattr(template, "Expression", "") or "")
        except TypeError:
            try:
                add_fn(name, getattr(template, "Expression", "") or "")
            except Exception:
                return template
        except Exception:
            return template
        return _get_named_expression(tom, name) or template
    if isinstance(exprs, list):
        exprs.append(template)
        return template
    return template


def _set_direct_lake_mode(part: Any, sample: Any | None = None) -> None:
    if sample is not None:
        mode = getattr(sample, "Mode", None)
        if mode is not None:
            try:
                part.Mode = mode
                return
            except Exception:
                pass
    for value in ("DirectLake", "directLake"):
        try:
            part.Mode = value
            return
        except Exception:
            continue
    try:
        from Microsoft.AnalysisServices.Tabular import ModeType  # type: ignore

        part.Mode = ModeType.DirectLake
    except Exception:
        pass


def _is_entity_source(source: Any) -> bool:
    if source is None:
        return False
    cls = type(source).__name__.lower()
    if "entity" in cls:
        return True
    return bool(getattr(source, "EntityName", None))


def _retarget_entity_source(source: Any, entity_name: str, schema_name: str, expr_obj: Any | None) -> None:
    if hasattr(source, "EntityName"):
        source.EntityName = entity_name
    if hasattr(source, "SchemaName"):
        source.SchemaName = schema_name
    if expr_obj is not None and hasattr(source, "ExpressionSource"):
        source.ExpressionSource = expr_obj
    if hasattr(source, "Name"):
        try:
            source.Name = entity_name
        except Exception:
            pass


def _clone_entity_source(sample_source: Any, entity_name: str, schema_name: str, expr_obj: Any | None) -> Any:
    if hasattr(sample_source, "Clone"):
        try:
            cloned = sample_source.Clone()
            _retarget_entity_source(cloned, entity_name, schema_name, expr_obj)
            return cloned
        except Exception:
            pass
    try:
        cloned = type(sample_source)()
        _retarget_entity_source(
            cloned,
            entity_name,
            schema_name,
            expr_obj or getattr(sample_source, "ExpressionSource", None),
        )
        return cloned
    except Exception:
        _retarget_entity_source(sample_source, entity_name, schema_name, expr_obj)
        return sample_source


def _bind_entity_partition_tom(
    table: Any,
    *,
    entity_name: str,
    schema_name: str,
    expr_obj: Any | None,
    sample_partition: Any | None,
) -> str:
    parts = list(getattr(table, "Partitions", []) or [])
    sample_source = getattr(sample_partition, "Source", None) if sample_partition is not None else None
    if parts:
        part = parts[0]
        src = getattr(part, "Source", None)
        if _is_entity_source(src):
            _retarget_entity_source(src, entity_name, schema_name, expr_obj)
            _set_direct_lake_mode(part, sample_partition)
            return "updated"
        if sample_source is not None:
            part.Source = _clone_entity_source(sample_source, entity_name, schema_name, expr_obj)
            _set_direct_lake_mode(part, sample_partition)
            return "updated"
    if sample_partition is not None and hasattr(sample_partition, "Clone"):
        clone = sample_partition.Clone()
        clone.Name = entity_name
        src = getattr(clone, "Source", None)
        if src is not None:
            _retarget_entity_source(src, entity_name, schema_name, expr_obj)
        _set_direct_lake_mode(clone, sample_partition)
        table.Partitions.Add(clone)
        return "cloned"
    if sample_source is not None:
        try:
            part = type(sample_partition)() if sample_partition is not None else None
        except Exception:
            part = None
        if part is None:
            raise RuntimeError("cannot construct Direct Lake partition")
        part.Name = entity_name
        part.Source = _clone_entity_source(sample_source, entity_name, schema_name, expr_obj)
        _set_direct_lake_mode(part, sample_partition)
        table.Partitions.Add(part)
        return "added"
    raise RuntimeError("no sample Direct Lake partition to copy")


def bind_entity_partition(tom: Any, logical_name: str, *, schema_name: str | None = None) -> str:
    """Bind or rebind a Direct Lake entity partition using the live expression source."""
    table_name = resolve_table_name(tom, logical_name) or logical_name
    table = next((t for t in tom.model.Tables if t.Name == table_name), None)
    if table is None:
        return f"error: table {logical_name} not in model"
    discovered = discover_direct_lake_expression_source(tom)
    expr_name = discovered.get("expression_name")
    expr_obj = ensure_named_expression(
        tom, name=expr_name, template=discovered.get("expression_object")
    )
    if schema_name is None:
        schema = discovered.get("schema_name")
        if schema is None:
            schema = "dbo"
    else:
        schema = schema_name
    entity_name = logical_name
    sample_entity = str(discovered.get("sample_entity_name") or "")
    if sample_entity.lower().startswith("dbo.") and not str(logical_name).lower().startswith("dbo."):
        entity_name = f"dbo.{logical_name}"
    notes: list[str] = []
    fn = getattr(tom, "add_entity_partition", None)
    if callable(fn):
        base: dict[str, Any] = {
            "table_name": table_name,
            "entity_name": entity_name,
            "schema_name": schema,
        }
        attempts: list[dict[str, Any]] = []
        if expr_name:
            attempts.append({**base, "expression_source": expr_name})
            attempts.append({**base, "expression_source_name": expr_name})
        attempts.append(base)
        for kwargs in attempts:
            try:
                fn(**kwargs)
                return "bound"
            except TypeError as exc:
                notes.append(f"signature {sorted(kwargs)}: {exc}")
                try:
                    fn(table_name, entity_name, schema)
                    return "bound"
                except TypeError as exc2:
                    notes.append(f"positional: {exc2}")
                except Exception as exc2:
                    if "already" in str(exc2).lower():
                        return "present"
                    notes.append(str(exc2))
            except Exception as exc:
                if "already" in str(exc).lower():
                    return "present"
                notes.append(str(exc))
                if "does not exist" in str(exc).lower():
                    break
    try:
        status = _bind_entity_partition_tom(
            table,
            entity_name=entity_name,
            schema_name=schema,
            expr_obj=expr_obj,
            sample_partition=discovered.get("sample_partition"),
        )
        return status
    except Exception as exc:
        detail = "; ".join(notes + [str(exc)])
        return f"error: {detail}"


def tom_column_is_rownumber(col: Any) -> bool:
    type_name = str(getattr(col, "Type", "") or "")
    name = str(getattr(col, "Name", "") or "")
    return "rownumber" in type_name.lower() or name.lower().replace(" ", "") in {
        "rownumber",
        "rownumber-0",
        "rownumbercolumn",
    }


def tom_source_column(col: Any) -> str | None:
    if tom_column_is_rownumber(col):
        return None
    for attr in ("SourceColumn", "sourceColumn", "source_column"):
        value = getattr(col, attr, None)
        if value:
            return str(value)
    type_name = str(getattr(col, "Type", "Data") or "Data")
    if type_name.lower() in {"data", ""}:
        name = str(getattr(col, "Name", "") or "")
        return name or None
    return None


def tom_column_spark_type(col: Any) -> str:
    dtype = getattr(col, "DataType", None)
    token = str(getattr(dtype, "name", dtype) or "string").lower()
    if token in {"int64", "int64type"} or "int64" in token:
        return "bigint"
    if "int" in token:
        return "int"
    if any(part in token for part in ("double", "decimal", "currency", "float", "real")):
        return "double"
    if "bool" in token:
        return "boolean"
    if "date" in token or "time" in token:
        return "timestamp"
    if "binary" in token:
        return "binary"
    return "string"


def table_data_column_names(table: Any) -> set[str]:
    names: set[str] = set()
    for col in getattr(table, "Columns", []) or []:
        if tom_column_is_rownumber(col):
            continue
        src = tom_source_column(col)
        if src:
            names.add(src)
        name = getattr(col, "Name", None)
        if name:
            names.add(str(name))
    return names


def spark_type_to_tom_datatype(dtype: str) -> str:
    token = str(dtype or "string").lower()
    if token in {"bigint", "long", "int64", "int64type"} or "int64" in token:
        return "Int64"
    if token in {"int", "integer", "int32", "smallint", "tinyint"} or token.endswith("int"):
        return "Int64"
    if any(part in token for part in ("double", "float", "real")):
        return "Double"
    if "decimal" in token or "numeric" in token or "currency" in token:
        return "Decimal"
    if "bool" in token:
        return "Boolean"
    if "date" in token or "time" in token:
        return "DateTime"
    if "binary" in token:
        return "Binary"
    return "String"


def _make_data_column(table: Any, *, column_name: str, source_column: str, data_type: str) -> Any:
    try:
        from Microsoft.AnalysisServices.Tabular import (  # type: ignore
            AggregateFunction,
            DataColumn,
            DataType,
        )

        col = DataColumn()
        col.Name = column_name
        col.SourceColumn = source_column
        try:
            col.DataType = getattr(DataType, data_type)
        except Exception:
            col.DataType = data_type
        try:
            col.SummarizeBy = getattr(AggregateFunction, "None")
        except Exception:
            col.SummarizeBy = "None"
        return col
    except Exception:
        col = type("DataColumn", (), {})()
        col.Name = column_name
        col.SourceColumn = source_column
        col.DataType = data_type
        col.Type = "Data"
        col.SummarizeBy = "None"
        col.Table = table
        col.IsHidden = False
        col.FormatString = ""
        return col


def add_tom_data_column(
    tom: Any,
    table: Any,
    *,
    column_name: str,
    source_column: str,
    data_type: str,
) -> str:
    """Add one Direct Lake data column. Never invents values — metadata only."""
    existing = {str(col.Name).lower() for col in getattr(table, "Columns", []) or []}
    if column_name.lower() in existing:
        return "present"
    fn = getattr(tom, "add_data_column", None)

    def _finish_added() -> str:
        for existing_col in getattr(table, "Columns", []) or []:
            if str(getattr(existing_col, "Name", "")) == column_name:
                try:
                    existing_col.SummarizeBy = "None"
                except Exception:
                    pass
                break
        return "added"

    if callable(fn):
        attempts = [
            {
                "table_name": table.Name,
                "column_name": column_name,
                "source_column": source_column,
                "data_type": data_type,
            },
            {
                "table_name": table.Name,
                "column_name": column_name,
                "source_column": source_column,
                "datatype": data_type,
            },
        ]
        for kwargs in attempts:
            try:
                fn(**kwargs)
                return _finish_added()
            except TypeError:
                continue
            except Exception as exc:
                if "already" in str(exc).lower():
                    return "present"
                break
        try:
            fn(table.Name, column_name, source_column, data_type)
            return _finish_added()
        except Exception as exc:
            if "already" in str(exc).lower():
                return "present"
    col = _make_data_column(
        table, column_name=column_name, source_column=source_column, data_type=data_type
    )
    cols = getattr(table, "Columns", None)
    if cols is None:
        raise RuntimeError(f"table {table.Name} has no Columns collection")
    if hasattr(cols, "Add"):
        cols.Add(col)
    else:
        cols.append(col)
    return "added"


def ensure_tom_columns_from_delta(tom: Any, spark: Any | None = None) -> dict[str, Any]:
    """Copy existing Delta column names into TOM so Direct Lake can frame them.

    Refresh does not invent columns for tables that only expose RowNumber.
    """
    from moneyball_fabric.lakehouse import delta_column_types, table_exists

    added: dict[str, list[str]] = {}
    present: dict[str, int] = {}
    errors: list[str] = []
    skipped: list[str] = []
    for table in getattr(getattr(tom, "model", None), "Tables", []) or []:
        logical = logical_table_name(table.Name)
        if spark is None or not table_exists(spark, logical):
            continue
        try:
            delta_types = delta_column_types(spark, logical)
        except Exception as exc:
            errors.append(f"{logical}: {type(exc).__name__}: {exc}")
            continue
        existing = {name.lower() for name in table_data_column_names(table)}
        missing = [
            name
            for name in delta_types
            if name.lower() != "rownumber" and name.lower() not in existing
        ]
        if not missing:
            present[logical] = len(existing)
            continue
        created: list[str] = []
        for name in missing:
            try:
                status = add_tom_data_column(
                    tom,
                    table,
                    column_name=name,
                    source_column=name,
                    data_type=spark_type_to_tom_datatype(delta_types[name]),
                )
                if status == "added":
                    created.append(name)
            except Exception as exc:
                errors.append(f"{logical}.{name}: {type(exc).__name__}: {exc}")
        if created:
            added[logical] = created
        elif not created and missing:
            skipped.append(logical)
    return {
        "columns_added": added,
        "columns_already_present": present,
        "columns_errors": errors,
        "columns_skipped": skipped,
    }


def collect_tom_required_source_columns(tom: Any) -> dict[str, dict[str, str]]:
    """logical table name -> {sourceColumn: spark type} from the live model."""
    required: dict[str, dict[str, str]] = {}
    for table in tom.model.Tables:
        logical = logical_table_name(table.Name)
        cols: dict[str, str] = {}
        for col in getattr(table, "Columns", []) or []:
            src = tom_source_column(col)
            if not src:
                continue
            cols[src] = tom_column_spark_type(col)
        if cols:
            required[logical] = cols
    return required


def _fill_diagnostics_paid_transfer(spark: Any, frame: "Any") -> "Any":
    from moneyball_fabric.lakehouse import read_spark_table_as_pandas, table_exists
    from moneyball_fabric.valuation import attach_paid_transfer_diagnostics

    paid = None
    if spark is not None and table_exists(spark, "fact_paid_transfer_eval"):
        try:
            paid = read_spark_table_as_pandas(spark, "fact_paid_transfer_eval")
        except Exception:
            paid = None
    return attach_paid_transfer_diagnostics(frame, paid)


def reconcile_delta_to_tom(
    spark: Any,
    tom: Any,
    *,
    extra_required: dict[str, dict[str, str]] | None = None,
    max_overwrite_rows: int = 200_000,
) -> dict[str, Any]:
    """Add any Direct Lake sourceColumn that Delta still lacks, before refresh.

    Computes paid_transfer_* from fact_paid_transfer_eval when possible; otherwise
    writes a typed null. Never invents 0.
    """
    from moneyball_fabric.lakehouse import (
        add_delta_columns,
        align_frame_to_columns,
        delta_column_types,
        read_spark_table_as_pandas,
        table_exists,
        write_delta_table,
    )
    from moneyball_fabric.valuation import FACT_MODEL_DIAGNOSTICS_COLUMNS

    required = collect_tom_required_source_columns(tom)
    extras = extra_required or {"fact_model_diagnostics": FACT_MODEL_DIAGNOSTICS_COLUMNS}
    for table_name, cols in extras.items():
        required[table_name] = {**cols, **required.get(table_name, {})}

    added: dict[str, list[str]] = {}
    computed: dict[str, list[str]] = {}
    skipped: list[str] = []
    errors: list[str] = []
    seen: set[str] = set()
    for table_name, cols in required.items():
        logical = logical_table_name(table_name)
        if logical in seen:
            continue
        seen.add(logical)
        if spark is None or not table_exists(spark, logical):
            skipped.append(logical)
            continue
        existing = delta_column_types(spark, logical)
        missing = {col: dtype for col, dtype in cols.items() if col not in existing}
        if not missing:
            continue
        try:
            n_rows = None
            try:
                n_rows = int(spark.table(logical).count())
            except Exception:
                n_rows = None
            small = logical in {
                "fact_model_diagnostics",
                "gold_model_diagnostics",
                "gold_model_health",
                "gold_sprint_metrics",
                "gold_data_quality_results",
            } or (n_rows is not None and n_rows <= max_overwrite_rows)
            if small:
                frame = read_spark_table_as_pandas(spark, logical)
                computed_cols: list[str] = []
                if logical == "fact_model_diagnostics":
                    before = set(frame.columns)
                    frame = _fill_diagnostics_paid_transfer(spark, frame)
                    computed_cols = [
                        col
                        for col in ("paid_transfer_mae_eur", "paid_transfer_n")
                        if col in missing or col not in before
                    ]
                still_missing = {col: dtype for col, dtype in missing.items() if col not in frame.columns}
                frame = align_frame_to_columns(frame, still_missing)
                write_delta_table(frame, logical, spark=spark)
                added[logical] = sorted(missing)
                if computed_cols:
                    computed[logical] = computed_cols
            else:
                added[logical] = add_delta_columns(spark, logical, missing)
        except Exception as exc:
            errors.append(f"{logical}: {type(exc).__name__}: {exc}")
    return {
        "delta_columns_added": added,
        "delta_columns_computed": computed,
        "delta_tables_skipped": skipped,
        "delta_reconcile_errors": errors,
    }


def reframe_unframed_entity_tables(tom: Any, spark: Any | None = None) -> dict[str, Any]:
    """Rebind entity partitions that still only expose RowNumber after a failed refresh."""
    from moneyball_fabric.lakehouse import delta_column_types, table_exists

    discovered = discover_direct_lake_expression_source(tom)
    rebound: list[str] = []
    still_unframed: list[str] = []
    already_framed: list[str] = []
    bind_status: dict[str, str] = {}
    for table in tom.model.Tables:
        logical = logical_table_name(table.Name)
        data_cols = {name for name in table_data_column_names(table) if name.lower() != "rownumber"}
        if data_cols:
            already_framed.append(logical)
            continue
        if spark is None or not table_exists(spark, logical):
            still_unframed.append(logical)
            continue
        delta_cols = [
            name for name in delta_column_types(spark, logical) if name.lower() != "rownumber"
        ]
        if not delta_cols:
            still_unframed.append(logical)
            continue
        status = bind_entity_partition(tom, logical)
        bind_status[logical] = status
        if status.startswith("error"):
            still_unframed.append(f"{logical}: {status}")
        else:
            rebound.append(logical)
    columns = ensure_tom_columns_from_delta(tom, spark)
    still_unframed = [
        name
        for name in still_unframed
        if logical_table_name(str(name).split(":", 1)[0]) not in columns.get("columns_added", {})
    ]
    for logical, added_cols in (columns.get("columns_added") or {}).items():
        if added_cols and logical not in already_framed and logical not in rebound:
            rebound.append(logical)
    return {
        "rebound_partitions": rebound,
        "still_unframed": still_unframed,
        "already_framed": already_framed,
        "bind_status": bind_status,
        "expression_name": discovered.get("expression_name"),
        "expression_names": discovered.get("expression_names"),
        "partition_expression_names": discovered.get("partition_expression_names"),
        "columns_added": columns.get("columns_added"),
        "columns_errors": columns.get("columns_errors"),
    }


def add_tables_via_labs(
    labs: Any,
    *,
    dataset: str,
    workspace: str,
    lakehouse: str,
    missing: list[str],
) -> dict[str, list[str]]:
    """Try sempy_labs.directlake helpers to bind missing lakehouse tables."""
    added: list[str] = []
    errors: list[str] = []
    dl = getattr(labs, "directlake", labs)
    add_fn = getattr(dl, "add_table_to_direct_lake_semantic_model", None)
    gen_fn = getattr(dl, "generate_direct_lake_semantic_model", None)
    if callable(add_fn):
        for name in missing:
            try:
                add_fn(
                    dataset=dataset,
                    table_name=name,
                    lakehouse=lakehouse,
                    workspace=workspace,
                    refresh=False,
                )
                added.append(name)
            except TypeError:
                try:
                    add_fn(dataset=dataset, tables=[name], source=lakehouse, workspace=workspace)
                    added.append(name)
                except Exception as exc:
                    errors.append(f"{name}: {exc}")
            except Exception as exc:
                errors.append(f"{name}: {exc}")
        return {"added": added, "errors": errors}
    if callable(gen_fn) and missing:
        try:
            gen_fn(
                dataset=dataset,
                tables=[f"dbo.{name}" for name in missing],
                source=lakehouse,
                source_type="Lakehouse",
                source_workspace=workspace,
                workspace=workspace,
                use_sql_endpoint=False,
                overwrite=False,
                refresh=False,
            )
            added.extend(missing)
        except Exception as exc:
            errors.append(f"generate_missing: {exc}")
    return {"added": added, "errors": errors}


def _status_text(row: Any) -> str:
    if row is None:
        return ""
    if isinstance(row, dict):
        for key, value in row.items():
            if "status" in str(key).lower() or "state" in str(key).lower():
                return str(value)
        return " ".join(str(v) for v in row.values())
    return str(row)


def _classify_refresh_status(text: str) -> str:
    lower = str(text or "").lower()
    if any(token in lower for token in _REFRESH_BAD):
        return "failed"
    if any(token in lower for token in _REFRESH_OK):
        return "completed"
    if any(token in lower for token in _REFRESH_BUSY):
        return "in_progress"
    if not lower.strip():
        return "unknown"
    return "unknown"


def _latest_refresh_row(labs: Any, fabric: Any | None, dataset: str, workspace: str) -> Any:
    objects = [obj for obj in (labs, fabric) if obj is not None]
    for obj in objects:
        for name in (
            "get_semantic_model_refresh_history",
            "list_refresh_requests",
            "get_refresh_history",
            "list_semantic_model_refreshes",
        ):
            fn = getattr(obj, name, None)
            if not callable(fn):
                continue
            hist = None
            try:
                hist = fn(dataset=dataset, workspace=workspace)
            except TypeError:
                try:
                    hist = fn(dataset, workspace)
                except Exception:
                    hist = None
            except Exception:
                hist = None
            if hist is None or not hasattr(hist, "iloc") or len(hist) == 0:
                continue
            time_col = next(
                (
                    c
                    for c in hist.columns
                    if any(token in str(c).lower() for token in ("start", "time", "request", "id"))
                ),
                None,
            )
            ordered = hist.sort_values(time_col) if time_col is not None else hist
            return ordered.iloc[-1].to_dict()
    return None


def _engine_ready(fabric: Any | None, dataset: str, workspace: str) -> bool:
    if fabric is None:
        return True
    dax_fn = getattr(fabric, "evaluate_dax", None)
    if not callable(dax_fn):
        return True
    try:
        try:
            dax_fn(dataset=dataset, workspace=workspace, dax_string="EVALUATE { 1 }")
        except TypeError:
            dax_fn(dataset, "EVALUATE { 1 }", workspace)
        return True
    except Exception:
        return False


def wait_for_model_refresh(
    labs: Any,
    fabric: Any | None = None,
    *,
    dataset: str,
    workspace: str,
    timeout_s: float = 1800,
    poll_s: float = 8,
    settle_s: float = 8,
    trigger: bool = True,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Trigger a semantic-model refresh and poll until it is no longer in progress."""
    sleeper = sleep or time.sleep
    started = time.time()
    notes: list[str] = []
    triggered = False
    if trigger:
        fn = getattr(labs, "refresh_semantic_model", None)
        if callable(fn):
            kwargs: dict[str, Any] = {"dataset": dataset, "workspace": workspace}
            try:
                sig = inspect.signature(fn).parameters
            except (TypeError, ValueError):
                sig = {}
            for key, value in {
                "wait_for_completion": True,
                "wait": True,
                "refresh_type": "full",
                "interval": int(poll_s),
                "timeout": int(timeout_s),
            }.items():
                if key in sig:
                    kwargs[key] = value
            try:
                fn(**kwargs)
                triggered = True
                notes.append(f"triggered with {sorted(kwargs)}")
            except Exception as exc:
                notes.append(f"trigger: {type(exc).__name__}: {exc}")
        else:
            notes.append("labs.refresh_semantic_model missing")

    last_raw = ""
    last_class = "unknown"
    while time.time() - started < timeout_s:
        row = _latest_refresh_row(labs, fabric, dataset, workspace)
        last_raw = _status_text(row)
        last_class = _classify_refresh_status(last_raw)
        notes.append(f"poll={last_class}:{last_raw[:80]}")
        if last_class == "failed":
            raise RuntimeError(f"semantic model refresh failed: {last_raw}")
        if last_class == "completed" or (last_class == "unknown" and _engine_ready(fabric, dataset, workspace)):
            if last_class == "unknown" and not last_raw:
                # History API unavailable: require a successful warm-up query.
                if not _engine_ready(fabric, dataset, workspace):
                    sleeper(poll_s)
                    continue
            sleeper(settle_s)
            ready = _engine_ready(fabric, dataset, workspace)
            return {
                "triggered": triggered,
                "status": last_class if last_class != "unknown" else "completed",
                "raw_status": last_raw,
                "engine_ready": ready,
                "elapsed_s": round(time.time() - started, 1),
                "notes": notes[-12:],
            }
        sleeper(poll_s)

    raise RuntimeError(
        f"semantic model refresh still {last_class} after {timeout_s}s ({last_raw}); notes={notes[-8:]}"
    )


def _set_attr(obj: Any, attr: str, value: Any) -> bool:
    try:
        current = getattr(obj, attr, None)
        if current == value:
            return False
        if not isinstance(value, bool) and str(current) == str(value):
            return False
        setattr(obj, attr, value)
        return True
    except Exception:
        return False


def _is_key_name(name: str) -> bool:
    token = name.lower()
    return token in HIDE_EXACT or token.endswith("_id") or token.endswith("_key")


def _set_summarize_none(col: Any) -> bool:
    current = str(getattr(col, "SummarizeBy", "") or "")
    if current.lower() == "none":
        return False
    sb = getattr(col, "SummarizeBy", None)
    none_enum = None
    if sb is not None:
        none_enum = getattr(type(sb), "None", None)
        if none_enum is None:
            none_enum = getattr(type(sb), "none", None)
    try:
        col.SummarizeBy = none_enum if none_enum is not None else "None"
        return True
    except Exception:
        return False


def harden_model(tom: Any) -> dict[str, Any]:
    """Hide FKs, SummarizeBy None on keys, format strings, descriptions. Metadata only."""
    stats = {
        "summarize_none": 0,
        "hidden": 0,
        "mdx_off": 0,
        "format_string": 0,
        "table_desc": 0,
        "measure_desc": 0,
        "errors": 0,
    }
    notes: list[str] = []
    for tbl in tom.model.Tables:
        t = str(tbl.Name)
        logical = logical_table_name(t)
        if not (getattr(tbl, "Description", None) or "").strip():
            desc = TABLE_DESC.get(logical, f"Gold-layer table {logical} from lh_moneyball (Direct Lake on OneLake).")
            if _set_attr(tbl, "Description", desc):
                stats["table_desc"] += 1
        for measure in getattr(tbl, "Measures", []) or []:
            if not (getattr(measure, "Description", None) or "").strip():
                desc = MEASURE_DESC.get(
                    str(measure.Name),
                    f"DAX measure ({getattr(measure, 'DisplayFolder', None) or 'Model'}).",
                )
                if _set_attr(measure, "Description", desc):
                    stats["measure_desc"] += 1
            fmt = None
            for name, _expr, measure_fmt, _folder in ALL_MEASURES:
                if name == measure.Name:
                    fmt = measure_fmt
                    break
            if fmt and not (getattr(measure, "FormatString", None) or "").strip():
                if _set_attr(measure, "FormatString", fmt):
                    stats["format_string"] += 1
        for col in getattr(tbl, "Columns", []) or []:
            if str(getattr(col, "Type", "Data")) not in {"Data", "data"}:
                continue
            c = str(col.Name)
            protected = logical in PROTECTED_TABLES or (logical, c) in PROTECTED_COLS or (t, c) in PROTECTED_COLS
            dtype = str(getattr(col, "DataType", ""))
            is_num = dtype in NUMERIC_TYPES or "int" in dtype.lower() or "double" in dtype.lower() or "decimal" in dtype.lower()
            if _set_summarize_none(col):
                stats["summarize_none"] += 1
            hide = (not protected) and _is_key_name(c)
            if hide and _set_attr(col, "IsHidden", True):
                stats["hidden"] += 1
            if not protected and (hide or getattr(col, "IsHidden", False) or is_num):
                if _set_attr(col, "IsAvailableInMDX", False):
                    stats["mdx_off"] += 1
            if is_num and not (getattr(col, "FormatString", None) or "").strip():
                plain = _is_key_name(c) or any(h in c.lower() for h in PLAIN_INT_HINTS)
                fmt = "0" if (dtype in INT_TYPES and plain) or _is_key_name(c) else ("#,0" if dtype in INT_TYPES else "#,0.00")
                if _set_attr(col, "FormatString", fmt):
                    stats["format_string"] += 1
            elif dtype in {"DateTime", "datetime", "date"} and not (getattr(col, "FormatString", None) or "").strip():
                if _set_attr(col, "FormatString", "yyyy-mm-dd"):
                    stats["format_string"] += 1
    return {"hardening": stats, "hardening_notes": notes}


def count_bpa_by_severity(bpa: Any) -> dict[str, int]:
    if bpa is None or not hasattr(bpa, "columns") or len(bpa) == 0:
        raise RuntimeError(
            "BPA returned empty; refusing to report 0 errors / 0 warnings. "
            "Pass return_dataframe=True to sempy_labs.run_model_bpa."
        )
    sev_col = next((c for c in bpa.columns if "severity" in str(c).lower()), None)
    errors = warnings = info = 0
    if sev_col is not None:
        vals = bpa[sev_col].astype(str)
        for raw in vals:
            lower = raw.lower()
            if "error" in lower or "❌" in raw or "🔴" in raw:
                errors += 1
            elif "warning" in lower or "⚠" in raw or "🟡" in raw:
                warnings += 1
            elif "info" in lower or "ℹ" in raw or "🔵" in raw:
                info += 1
    else:
        for _, row in bpa.iterrows():
            text = " ".join(str(v) for v in row.tolist())
            lower = text.lower()
            if "❌" in text or "🔴" in text or "error" in lower:
                errors += 1
            elif "⚠" in text or "🟡" in text or "warning" in lower:
                warnings += 1
            elif "ℹ" in text or "🔵" in text or "info" in lower:
                info += 1
    return {
        "bpa_errors": int(errors),
        "bpa_warnings": int(warnings),
        "bpa_info": int(info),
        "bpa_rule_rows": int(len(bpa)),
    }


def run_bpa_counts(labs: Any, *, dataset: str, workspace: str) -> dict[str, int]:
    sig = inspect.signature(labs.run_model_bpa).parameters
    kwargs: dict[str, Any] = {"dataset": dataset, "workspace": workspace}
    if "return_dataframe" in sig:
        kwargs["return_dataframe"] = True
    elif "return_results" in sig:
        kwargs["return_results"] = True
    bpa = labs.run_model_bpa(**kwargs)
    if isinstance(bpa, tuple):
        bpa = next((part for part in bpa if hasattr(part, "columns") and len(part) > 0), bpa[0] if bpa else None)
    return count_bpa_by_severity(bpa)


_SIZE_COLUMN_TOKENS = frozenset(
    {
        "usedsize",
        "totalsize",
        "datasize",
        "allocatedsize",
        "size",
        "bytes",
        "usedbytes",
        "totalbytes",
        "cardinalitysize",
        "columnsize",
        "tablesize",
        "dictionarysize",
        "hierarchysize",
        "usedkb",
        "datakb",
    }
)
_SIZE_COLUMN_SKIP = ("id", "count", "number", "ordinal", "index", "rank", "row")
_INFO_VERTIPAQ_FUNCTIONS: tuple[tuple[str, str], ...] = (
    ("evaluate_dax_INFO.STORAGETABLECOLUMNSEGMENTS", "INFO.STORAGETABLECOLUMNSEGMENTS()"),
    ("evaluate_dax_INFO.STORAGETABLES", "INFO.STORAGETABLES()"),
    ("evaluate_dax_INFO.STORAGETABLECOLUMNS", "INFO.STORAGETABLECOLUMNS()"),
)


def _normalize_info_col(name: Any) -> str:
    token = str(name or "")
    if "[" in token:
        token = token.rsplit("[", 1)[-1]
    token = token.replace("]", "")
    return "".join(ch for ch in token.lower() if ch.isalnum())


def _dax_bracket_name(col: Any) -> str:
    token = str(col or "")
    if "[" in token:
        token = token.rsplit("[", 1)[-1]
    token = token.replace("]", "").strip()
    return f"[{token}]"


def _size_column_name(frame: Any) -> str | None:
    """Pick a real VertiPaq size column. Do not fall back to IDs or row counts."""
    if frame is None or not hasattr(frame, "columns"):
        return None
    exact: list[Any] = []
    fuzzy: list[Any] = []
    for col in frame.columns:
        norm = _normalize_info_col(col)
        if not norm:
            continue
        if norm in _SIZE_COLUMN_TOKENS:
            exact.append(col)
            continue
        if "size" in norm or "byte" in norm:
            if any(skip in norm for skip in _SIZE_COLUMN_SKIP):
                continue
            fuzzy.append(col)
    if exact:
        return exact[0]
    if fuzzy:
        return fuzzy[0]
    return None


def _frame_columns(frame: Any) -> list[str]:
    if frame is None or not hasattr(frame, "columns"):
        return []
    return [str(c) for c in list(frame.columns)]


def vertipaq_total_bytes(vp: Any) -> int:
    frames = []
    if isinstance(vp, dict):
        if "Tables" in vp and hasattr(vp["Tables"], "columns"):
            frames.append(vp["Tables"])
        frames.extend([v for k, v in vp.items() if k != "Tables" and hasattr(v, "columns")])
    elif hasattr(vp, "columns"):
        frames.append(vp)
    total = 0
    matched = False
    for frame in frames:
        size_col = _size_column_name(frame)
        if size_col is None:
            continue
        matched = True
        import pandas as pd

        total += int(pd.to_numeric(frame[size_col], errors="coerce").fillna(0).sum())
    if not matched or total <= 0:
        raise RuntimeError(
            f"VertiPaq analyzer returned no usable size (matched={matched}, total={total}); "
            "refusing to report 0 bytes."
        )
    return int(total)


def _sum_size_frame(frame: Any) -> int | None:
    if frame is None or not hasattr(frame, "columns") or len(frame) == 0:
        return None
    import pandas as pd

    size_col = _size_column_name(frame)
    if size_col is None:
        return None
    total = int(pd.to_numeric(frame[size_col], errors="coerce").fillna(0).sum())
    return total if total > 0 else None


def _evaluate_dax(fabric: Any, dataset: str, workspace: str, dax: str) -> Any:
    fn = getattr(fabric, "evaluate_dax", None)
    if not callable(fn):
        raise RuntimeError("evaluate_dax is not available")
    try:
        return fn(dataset=dataset, workspace=workspace, dax_string=dax)
    except TypeError:
        try:
            return fn(dataset=dataset, dax_query=dax, workspace=workspace)
        except TypeError:
            return fn(dataset, dax, workspace)


def _vertipaq_from_info_function(
    fabric: Any, dataset: str, workspace: str, info_fn: str
) -> tuple[int | None, str]:
    """Introspect INFO.* column names, then sum a real size column if one exists."""
    notes: list[str] = []
    preview = None
    full_frame = None
    for dax in (f"EVALUATE TOPN(5, {info_fn})", f"EVALUATE {info_fn}"):
        try:
            preview = _evaluate_dax(fabric, dataset, workspace, dax)
            notes.append(f"{dax} columns={_frame_columns(preview)} rows={len(preview)}")
            if not dax.startswith("EVALUATE TOPN"):
                full_frame = preview
            break
        except Exception as exc:
            notes.append(f"{dax}: {type(exc).__name__}: {exc}")
    if preview is None:
        return None, " | ".join(notes)

    size_col = _size_column_name(preview)
    if size_col is None:
        notes.append("no size column")
        return None, " | ".join(notes)

    dax_col = _dax_bracket_name(size_col)
    for dax in (
        f'EVALUATE ROW("used_size", SUMX({info_fn}, {dax_col}))',
        f"EVALUATE SELECTCOLUMNS({info_fn}, {dax_col})",
        f"EVALUATE {info_fn}",
    ):
        try:
            frame = _evaluate_dax(fabric, dataset, workspace, dax)
            size = _sum_size_frame(frame)
            if size:
                return int(size), f"sum {dax_col}"
            notes.append(f"{dax}: unusable columns={_frame_columns(frame)}")
        except Exception as exc:
            notes.append(f"{dax}: {type(exc).__name__}: {exc}")

    if full_frame is not None:
        size = _sum_size_frame(full_frame)
        if size:
            return int(size), f"full-frame sum {dax_col}"
    return None, " | ".join(notes)


def measure_vertipaq_size(
    labs: Any,
    fabric: Any | None = None,
    *,
    dataset: str,
    workspace: str,
    retries: int = 4,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Retry vertipaq_analyzer, then introspect INFO.* size columns. Never invent 0."""
    sleeper = sleep or time.sleep
    errors: list[str] = []
    for attempt in range(1, retries + 1):
        try:
            vp = labs.vertipaq_analyzer(dataset=dataset, workspace=workspace)
            size = vertipaq_total_bytes(vp)
            return {
                "vertipaq_total_size_bytes": int(size),
                "vertipaq_method": "vertipaq_analyzer",
                "vertipaq_error": None,
                "vertipaq_attempts": attempt,
            }
        except Exception as exc:
            errors.append(f"vertipaq_analyzer[{attempt}]: {type(exc).__name__}: {exc}")
            sleeper(5 * attempt)

    if fabric is not None:
        warmup_queries = (
            "EVALUATE { 1 }",
            "EVALUATE ROW(\"n\", COUNTROWS(dim_player))",
        )
        for dax in warmup_queries:
            try:
                _evaluate_dax(fabric, dataset, workspace, dax)
                break
            except Exception as exc:
                errors.append(f"warmup: {type(exc).__name__}: {exc}")

        info_attempts = max(2, min(retries, 3))
        for attempt in range(1, info_attempts + 1):
            for method, info_fn in _INFO_VERTIPAQ_FUNCTIONS:
                size, note = _vertipaq_from_info_function(fabric, dataset, workspace, info_fn)
                if size:
                    return {
                        "vertipaq_total_size_bytes": int(size),
                        "vertipaq_method": method,
                        "vertipaq_error": None,
                        "vertipaq_attempts": retries + attempt,
                    }
                errors.append(f"{method}[{attempt}]: {note}")
            if attempt < info_attempts:
                sleeper(5 * attempt)

    list_fn = getattr(labs, "list_tables", None)
    if callable(list_fn):
        try:
            try:
                frame = list_fn(dataset=dataset, workspace=workspace, extended=True)
            except TypeError:
                frame = list_fn(dataset=dataset, workspace=workspace)
            size = _sum_size_frame(frame)
            if size:
                return {
                    "vertipaq_total_size_bytes": int(size),
                    "vertipaq_method": "list_tables_extended",
                    "vertipaq_error": None,
                    "vertipaq_attempts": retries,
                }
            errors.append(
                f"list_tables_extended: no size column in {_frame_columns(frame)}"
            )
        except Exception as exc:
            errors.append(f"list_tables_extended: {type(exc).__name__}: {exc}")

    for obj in (labs, fabric):
        if obj is None:
            continue
        for name in ("get_semantic_model_size", "get_model_size"):
            fn = getattr(obj, name, None)
            if not callable(fn):
                continue
            try:
                raw = fn(dataset=dataset, workspace=workspace)
            except TypeError:
                try:
                    raw = fn(dataset)
                except Exception as exc:
                    errors.append(f"{name}: {type(exc).__name__}: {exc}")
                    continue
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
                continue
            try:
                size = int(raw)
            except (TypeError, ValueError):
                size_n = _sum_size_frame(raw)
                size = int(size_n) if size_n else 0
            if size > 0:
                return {
                    "vertipaq_total_size_bytes": int(size),
                    "vertipaq_method": name,
                    "vertipaq_error": None,
                    "vertipaq_attempts": retries,
                }

    return {
        "vertipaq_total_size_bytes": None,
        "vertipaq_method": "failed",
        "vertipaq_error": " | ".join(errors[-12:]),
        "vertipaq_attempts": retries,
    }


def fallback_table_count(frame: Any) -> int:
    if frame is None or not hasattr(frame, "columns") or len(frame) == 0:
        raise RuntimeError("Direct Lake fallback check returned empty; refusing to report 0.")
    import pandas as pd

    id_col = next((c for c in frame.columns if "id" in str(c).lower()), None)
    if id_col is not None:
        ids = pd.to_numeric(frame[id_col], errors="coerce").fillna(0)
        return int((ids != 0).sum())
    reason_col = next(
        (c for c in frame.columns if "reason" in str(c).lower() or "detail" in str(c).lower()),
        None,
    )
    if reason_col is None:
        raise RuntimeError(f"Fallback frame has no id/reason column: {list(frame.columns)}")
    series = frame[reason_col].astype(str).str.strip().str.lower()
    return int((~series.isin(["", "none", "nan", "0"]) & ~series.str.contains("no reason")).sum())


def model_inventory(tom: Any) -> dict[str, Any]:
    tables = sorted(logical_table_name(t.Name) for t in tom.model.Tables)
    measures = {m.Name: table for table, m in iter_measures(tom)}
    rels = [relationship_tuple(rel) for rel in tom.model.Relationships]
    return {
        "table_count": len(tables),
        "tables": tables,
        "measure_count": len(measures),
        "measures": measures,
        "relationship_count": len(rels),
        "relationships": [list(item) for item in rels],
    }


def iter_report_field_refs(report: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(kind, entity, property) from report.json prototype queries."""
    refs: list[tuple[str, str, str]] = []
    for section in report.get("sections") or []:
        for visual in section.get("visualContainers") or []:
            cfg = json.loads(visual["config"]) if isinstance(visual.get("config"), str) else visual.get("config") or {}
            query = ((cfg.get("singleVisual") or {}).get("prototypeQuery")) or {}
            aliases = {item.get("Name"): item.get("Entity") for item in query.get("From") or []}
            for select in query.get("Select") or []:
                if "Measure" in select:
                    expr = select["Measure"]["Expression"]["SourceRef"]
                    entity = expr.get("Entity") or aliases.get(expr.get("Source"))
                    prop = select["Measure"].get("Property")
                    if entity and prop:
                        refs.append(("measure", str(entity), str(prop)))
                elif "Column" in select:
                    expr = select["Column"]["Expression"]["SourceRef"]
                    entity = expr.get("Entity") or aliases.get(expr.get("Source"))
                    prop = select["Column"].get("Property")
                    if entity and prop:
                        refs.append(("column", str(entity), str(prop)))
    return refs


def validate_report_refs(
    report: dict[str, Any],
    *,
    table_columns: dict[str, set[str]],
    table_measures: dict[str, set[str]],
) -> list[str]:
    missing: list[str] = []
    known_tables = {logical_table_name(name) for name in table_columns} | {
        logical_table_name(name) for name in table_measures
    }
    for kind, entity, prop in iter_report_field_refs(report):
        logical = logical_table_name(entity)
        if logical not in known_tables and entity not in known_tables:
            missing.append(f"missing table {entity}.{prop} ({kind})")
            continue
        if kind == "measure":
            home = table_measures.get(entity) or table_measures.get(logical) or set()
            anywhere = {name for names in table_measures.values() for name in names}
            if prop not in home and prop not in anywhere:
                missing.append(f"missing measure {entity}.{prop}")
        else:
            cols = table_columns.get(entity) or table_columns.get(logical) or set()
            if not cols:
                continue
            if prop not in cols:
                missing.append(f"missing column {entity}.{prop}")
    return missing


def required_tables_present(inventory_tables: Iterable[str]) -> list[str]:
    have = {logical_table_name(name) for name in inventory_tables}
    return [name for name in REQUIRED_DIRECT_LAKE_TABLES if name not in have]


def catalog_from_tom(tom: Any) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    columns: dict[str, set[str]] = {}
    measures: dict[str, set[str]] = {}
    for table in tom.model.Tables:
        name = str(table.Name)
        columns[name] = {str(col.Name) for col in getattr(table, "Columns", []) or []}
        columns[logical_table_name(name)] = columns[name]
        measures[name] = {str(m.Name) for m in getattr(table, "Measures", []) or []}
        measures[logical_table_name(name)] = measures[name]
    return columns, measures


# Keep ALL_GOLD_TABLES imported for notebooks that want the full generate list.
DIRECT_LAKE_GENERATE_TABLES: tuple[str, ...] = ALL_GOLD_TABLES
