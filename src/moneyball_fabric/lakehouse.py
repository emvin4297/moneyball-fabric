"""Delta / V-Order write helpers. Spark is optional; local tests use pandas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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
        writer = sdf.write.format("delta").mode("overwrite")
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
