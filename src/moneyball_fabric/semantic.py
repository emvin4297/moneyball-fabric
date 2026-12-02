"""Direct Lake / TOM helpers used by notebook 09. No invented BPA or VertiPaq numbers."""

from __future__ import annotations

import json
from typing import Any, Iterable

from moneyball_fabric.dax import ALL_GOLD_TABLES, ALL_MEASURES, STAR_RELATIONSHIPS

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
    indexed = {measure.Name: table for table, measure in iter_measures(tom)}
    for name, _, _, _ in ALL_MEASURES:
        if name in indexed and indexed[name]:
            return indexed[name]
    return resolve_table_name(tom, default) or default


def upsert_measures(
    tom: Any,
    measures: Iterable[tuple[str, str, str, str]] = ALL_MEASURES,
    *,
    default_table: str = LIVE_MEASURE_HOME_DEFAULT,
) -> dict[str, Any]:
    """Update existing measures wherever they live; add missing ones on the live home table."""
    indexed = {measure.Name: (table, measure) for table, measure in iter_measures(tom)}
    home = measure_home_table(tom, default=default_table)
    created = updated = 0
    skipped: list[str] = []
    for name, expression, fmt, folder in measures:
        hit = indexed.get(name)
        if hit is not None:
            table, measure = hit
            try:
                measure.Expression = expression
                measure.FormatString = fmt
                measure.DisplayFolder = folder
                updated += 1
            except Exception as exc:
                skipped.append(f"{name}@{table}: {exc}")
            continue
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
    return {
        "home_table": home,
        "measures_added": created,
        "measures_updated": updated,
        "measures_skipped": skipped,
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


def apply_relationships(
    tom: Any, relationships: Iterable[tuple[str, str, str, str, bool]] = STAR_RELATIONSHIPS
) -> dict[str, Any]:
    existing = {relationship_tuple(rel) for rel in tom.model.Relationships}
    added = 0
    already = 0
    skipped_missing: list[str] = []
    errors: list[str] = []
    for from_table, from_col, to_table, to_col, active in relationships:
        left = resolve_table_name(tom, from_table)
        right = resolve_table_name(tom, to_table)
        if left is None or right is None:
            skipped_missing.append(f"{from_table}[{from_col}] -> {to_table}[{to_col}]")
            continue
        key = (logical_table_name(left), from_col, logical_table_name(right), to_col)
        if key in existing:
            already += 1
            continue
        try:
            tom.add_relationship(
                from_table=left,
                from_column=from_col,
                to_table=right,
                to_column=to_col,
                from_cardinality="Many",
                to_cardinality="One",
                is_active=active,
            )
            added += 1
            existing.add(key)
        except Exception as exc:
            errors.append(f"{key}: {exc}")
    return {
        "relationships_added": added,
        "relationships_already_present": already,
        "relationships_skipped_missing_tables": skipped_missing,
        "relationships_errors": errors,
        "relationships_in_model": len(existing),
    }


def add_entity_table(tom: Any, logical_name: str, *, schema_name: str = "dbo") -> str:
    """Add a Direct Lake entity table if missing. Returns present|added|error:..."""
    if resolve_table_name(tom, logical_name) is not None:
        return "present"
    try:
        if hasattr(tom, "add_table"):
            tom.add_table(name=logical_name)
        else:
            raise AttributeError("tom.add_table is not available")
        if hasattr(tom, "add_entity_partition"):
            try:
                tom.add_entity_partition(
                    table_name=logical_name,
                    entity_name=logical_name,
                    schema_name=schema_name,
                )
            except TypeError:
                tom.add_entity_partition(logical_name, logical_name, schema_name)
        return "added"
    except Exception as exc:
        return f"error: {exc}"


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
        size_col = next(
            (
                c
                for c in frame.columns
                if "total size" in str(c).lower()
                or str(c).lower() in {"size", "bytes", "total_size", "cardinality size"}
                or "byte" in str(c).lower()
            ),
            None,
        )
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
