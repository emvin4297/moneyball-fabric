"""Delta / V-Order write helpers. Spark is optional; local tests use pandas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from moneyball_fabric.gold import GOLD_ZORDER, v_order_write_options
from moneyball_fabric.runtime import get_spark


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
        sdf = spark.createDataFrame(frame)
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
