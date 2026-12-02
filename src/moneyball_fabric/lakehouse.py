"""Delta / V-Order write helpers. Spark is optional; local tests use pandas."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from moneyball_fabric.gold import GOLD_ZORDER, v_order_write_options
from moneyball_fabric.runtime import get_spark

# Notebook bootstrap cells look for this symbol to detect a stale Lakehouse clone.
ARROW_NULLTYPE_SAFE = True

_NUMERIC_NAME_HINTS = (
    "value",
    "fee",
    "eur",
    "amount",
    "price",
    "size",
    "seats",
    "count",
    "goals",
    "minutes",
    "age",
    "year",
    "id",
    "caps",
    "height",
    "market",
    "share",
    "rate",
    "pct",
    "percent",
    "number",
    "qty",
    "quantity",
)


def is_spark_nulltype(data_type: Any) -> bool:
    """True for Spark NullType / VoidType (Arrow cannot convert these)."""
    if data_type is None:
        return False
    name = type(data_type).__name__.lower()
    if name in {"nulltype", "voidtype"}:
        return True
    simple = getattr(data_type, "simpleString", None)
    token = simple() if callable(simple) else str(data_type)
    return str(token).lower() in {"null", "void", "nulltype", "voidtype"}


def nulltype_field_names(schema: Any) -> list[str]:
    fields = getattr(schema, "fields", None) or []
    return [
        field.name for field in fields if is_spark_nulltype(getattr(field, "dataType", None))
    ]


def pandas_frame_for_spark(frame: pd.DataFrame) -> pd.DataFrame:
    """Replace all-null object columns so Spark does not infer NullType/void."""
    out = frame.copy()
    for col in out.columns:
        series = out[col]
        if series.dtype != object and str(series.dtype) != "object":
            continue
        if series.notna().any():
            continue
        lower = str(col).lower()
        if any(hint in lower for hint in _NUMERIC_NAME_HINTS):
            out[col] = pd.Series([float("nan")] * len(out), index=out.index, dtype="float64")
        else:
            out[col] = pd.Series([pd.NA] * len(out), index=out.index, dtype="string")
    return out


def _lit_null_string(col: str) -> Any:
    from pyspark.sql import functions as F

    return F.lit(None).cast("string").alias(col)


def cast_spark_nulltypes_to_string(sdf: Any) -> Any:
    """Cast NullType/void columns to nullable string so Arrow toPandas() does not fail."""
    void_cols = nulltype_field_names(getattr(sdf, "schema", None))
    if not void_cols:
        return sdf
    for col in void_cols:
        sdf = sdf.withColumn(col, _lit_null_string(col))
    return sdf


def read_spark_table_as_pandas(spark: Any, table_name: str) -> pd.DataFrame:
    """Load a Spark table to pandas, casting void/NullType columns first."""
    sdf = spark.table(table_name)
    sdf = cast_spark_nulltypes_to_string(sdf)
    return sdf.toPandas()


def enable_vorder(spark: Any) -> None:
    spark.conf.set("spark.sql.parquet.vorder.enabled", "true")
    spark.conf.set("spark.sql.parquet.vorder.default", "true")
    spark.conf.set("spark.microsoft.delta.optimizeWrite.enabled", "true")
    spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")


def write_delta_table(
    frame: pd.DataFrame,
    table_name: str,
    *,
    spark: Any | None = None,
    local_dir: Path | None = None,
    zorder_cols: tuple[str, ...] | None = None,
) -> str:
    """Write a pandas frame to a Fabric Delta table, or parquet locally."""
    spark = spark or get_spark()
    if spark is not None:
        enable_vorder(spark)
        frame = pandas_frame_for_spark(frame)
        sdf = cast_spark_nulltypes_to_string(spark.createDataFrame(frame))
        writer = sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
        for key, value in v_order_write_options().items():
            writer = writer.option(key, value)
        writer.saveAsTable(table_name)
        cols = zorder_cols or GOLD_ZORDER.get(table_name.replace("gold_", ""))
        if cols:
            present = [c for c in cols if c in frame.columns]
            if present:
                spark.sql(f"OPTIMIZE {table_name} ZORDER BY ({', '.join(present)})")
        return f"table:{table_name}"
    if local_dir is None:
        raise RuntimeError("No Spark session and no local_dir for parquet fallback")
    local_dir.mkdir(parents=True, exist_ok=True)
    path = local_dir / f"{table_name}.parquet"
    frame.to_parquet(path, index=False)
    return str(path)


def table_exists(spark: Any, table_name: str) -> bool:
    if spark is None:
        return False
    catalog = getattr(spark, "catalog", None)
    if catalog is not None and hasattr(catalog, "tableExists"):
        try:
            return bool(catalog.tableExists(table_name))
        except Exception:
            pass
    try:
        spark.table(table_name)
        return True
    except Exception:
        return False


def delta_column_types(spark: Any, table_name: str) -> dict[str, str]:
    sdf = spark.table(table_name)
    schema = getattr(sdf, "schema", None)
    fields = getattr(schema, "fields", None) or []
    types: dict[str, str] = {}
    for field in fields:
        data_type = getattr(field, "dataType", None)
        simple = getattr(data_type, "simpleString", None)
        token = simple() if callable(simple) else str(data_type or "string")
        types[str(field.name)] = str(token)
    if types:
        return types
    columns = getattr(sdf, "columns", None)
    if columns:
        return {str(name): "string" for name in columns}
    return {}


def spark_type_sql(dtype: str) -> str:
    token = str(dtype or "string").lower()
    if token in {"bigint", "long", "int64"}:
        return "BIGINT"
    if token in {"int", "integer", "int32", "smallint", "tinyint"}:
        return "INT"
    if "decimal" in token or token in {"double", "float", "real", "currency"}:
        return "DOUBLE"
    if "bool" in token:
        return "BOOLEAN"
    if "timestamp" in token:
        return "TIMESTAMP"
    if token in {"date", "datetime"}:
        return "DATE" if token == "date" else "TIMESTAMP"
    if "binary" in token:
        return "BINARY"
    return "STRING"


def null_series_for_spark_type(dtype: str, index: pd.Index) -> pd.Series:
    token = str(dtype or "string").lower()
    n = len(index)
    if any(part in token for part in ("int", "long", "bigint", "short")):
        return pd.Series([pd.NA] * n, index=index, dtype="Int64")
    if any(part in token for part in ("double", "float", "decimal", "real", "currency")):
        return pd.Series([float("nan")] * n, index=index, dtype="float64")
    if "bool" in token:
        return pd.Series([pd.NA] * n, index=index, dtype="boolean")
    if "date" in token or "timestamp" in token:
        return pd.Series([pd.NaT] * n, index=index)
    return pd.Series([pd.NA] * n, index=index, dtype="string")


def align_frame_to_columns(
    frame: pd.DataFrame,
    required: dict[str, str] | Iterable[str],
    *,
    fillers: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Add missing columns as typed nulls (or provided fillers). Never invent 0."""
    out = frame.copy()
    fillers = fillers or {}
    items = required.items() if isinstance(required, dict) else ((name, "string") for name in required)
    for col, dtype in items:
        if col in out.columns:
            continue
        if col in fillers:
            out[col] = fillers[col]
            continue
        out[col] = null_series_for_spark_type(dtype, out.index)
    return out


def align_frame_to_existing_table(
    frame: pd.DataFrame,
    table_name: str,
    *,
    spark: Any | None = None,
    extra_required: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Keep overwrite frames compatible with the current Delta schema plus extras."""
    spark = spark or get_spark()
    required: dict[str, str] = dict(extra_required or {})
    if spark is not None and table_exists(spark, table_name):
        required = {**delta_column_types(spark, table_name), **required}
    if not required:
        return frame
    return align_frame_to_columns(frame, required)


def add_delta_columns(spark: Any, table_name: str, columns: dict[str, str]) -> list[str]:
    """ALTER TABLE ADD COLUMNS for names the Delta table still lacks."""
    existing = delta_column_types(spark, table_name)
    added: list[str] = []
    for col, dtype in columns.items():
        if col in existing:
            continue
        spark.sql(f"ALTER TABLE {table_name} ADD COLUMNS (`{col}` {spark_type_sql(dtype)})")
        added.append(col)
    return added
