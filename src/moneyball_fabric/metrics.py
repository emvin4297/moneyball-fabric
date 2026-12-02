"""Sprint metric JSON helpers written to gold_sprint_metrics."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, int)):
        return str(value)
    if isinstance(value, float):
        if value != value:  # NaN
            return ""
        return repr(value)
    return str(value)


def flatten_metrics(metrics: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for key, value in metrics.items():
        name = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            rows.extend(flatten_metrics(value, name))
        elif isinstance(value, (list, tuple)):
            rows.append((name, _scalar(value)))
        else:
            rows.append((name, _scalar(value)))
    return rows


def sprint_metrics_frame(
    notebook: str,
    metrics: dict[str, Any],
    *,
    run_ts: str | None = None,
) -> pd.DataFrame:
    ts = run_ts or utc_now()
    records = [
        {"notebook": notebook, "metric": name, "value": value, "run_ts": ts}
        for name, value in flatten_metrics(metrics)
    ]
    return pd.DataFrame.from_records(records)


def json_safe(value: Any) -> Any:
    import numpy as np

    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, (np.integer, int)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return None if number != number else number
    if isinstance(value, np.bool_):
        return bool(value)
    if hasattr(value, "item"):
        try:
            return json_safe(value.item())
        except Exception:
            return str(value)
    return str(value)
