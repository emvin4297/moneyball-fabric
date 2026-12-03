"""Position age curves fitted from historical market values (quadratic log-MV)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


AGE_CURVE_FORMULA = "log_mv ~ age + age_sq"
MIN_OBS_PER_POSITION = 40
AGE_GRID = tuple(range(16, 41))


def _prepare_valuations(valuations: pd.DataFrame) -> pd.DataFrame:
    work = valuations.copy()
    if "age" not in work.columns:
        if "age_at_valuation" in work.columns:
            work["age"] = pd.to_numeric(work["age_at_valuation"], errors="coerce")
        else:
            raise ValueError("valuations need age or age_at_valuation")
    work["age"] = pd.to_numeric(work["age"], errors="coerce")
    work["age_sq"] = work["age"] ** 2
    mv = pd.to_numeric(work["market_value_in_eur"], errors="coerce")
    work = work.loc[(mv > 0) & work["age"].between(15, 42)].copy()
    work["log_mv"] = np.log(mv.loc[work.index])
    work["position"] = work["position"].fillna("Unknown")
    return work


def peak_age_from_coefs(age_coef: float, age_sq_coef: float) -> float | None:
    if age_sq_coef >= 0 or not np.isfinite(age_coef) or not np.isfinite(age_sq_coef):
        return None
    return float(-age_coef / (2.0 * age_sq_coef))


def fit_position_age_curves(valuations: pd.DataFrame) -> pd.DataFrame:
    """Fit log(MV) ~ age + age² independently per position.

    Peak age is the vertex −β_age / (2 β_age²) when the quadratic is concave.
    """
    work = _prepare_valuations(valuations)
    rows = []
    for position, part in work.groupby("position"):
        if len(part) < MIN_OBS_PER_POSITION:
            continue
        fitted = smf.ols(formula=AGE_CURVE_FORMULA, data=part).fit()
        age_c = float(fitted.params.get("age", np.nan))
        age_sq_c = float(fitted.params.get("age_sq", np.nan))
        peak = peak_age_from_coefs(age_c, age_sq_c)
        rows.append(
            {
                "position": str(position),
                "n_obs": int(fitted.nobs),
                "age_coef": age_c,
                "age_sq_coef": age_sq_c,
                "intercept": float(fitted.params.get("Intercept", np.nan)),
                "r2": float(fitted.rsquared),
                "r2_adj": float(fitted.rsquared_adj),
                "peak_age": peak,
                "formula": AGE_CURVE_FORMULA,
            }
        )
    return pd.DataFrame(rows)


def age_curve_points(curves: pd.DataFrame, ages: tuple[int, ...] = AGE_GRID) -> pd.DataFrame:
    """Predicted log-MV and EUR along an integer age grid (for line charts)."""
    records = []
    for _, row in curves.iterrows():
        intercept = float(row["intercept"])
        age_c = float(row["age_coef"])
        age_sq_c = float(row["age_sq_coef"])
        for age in ages:
            log_mv = intercept + age_c * age + age_sq_c * (age**2)
            records.append(
                {
                    "position": row["position"],
                    "age": int(age),
                    "predicted_log_mv": float(log_mv),
                    "predicted_mv_eur": float(np.exp(log_mv)),
                    "is_peak": bool(
                        row["peak_age"] is not None
                        and np.isfinite(row["peak_age"])
                        and abs(age - float(row["peak_age"])) < 0.5
                    ),
                }
            )
    return pd.DataFrame(records)


def empirical_age_medians(valuations: pd.DataFrame) -> pd.DataFrame:
    work = _prepare_valuations(valuations)
    work["age_int"] = work["age"].round().astype(int)
    return (
        work.groupby(["position", "age_int"], as_index=False)
        .agg(
            n_obs=("log_mv", "size"),
            median_log_mv=("log_mv", "median"),
            median_mv_eur=("market_value_in_eur", "median"),
        )
        .rename(columns={"age_int": "age"})
    )


def attach_age_curve_residual(
    frame: pd.DataFrame,
    curves: pd.DataFrame,
    *,
    age_col: str = "age",
    mv_col: str = "market_value_in_eur",
) -> pd.DataFrame:
    """Add predicted log-MV from the position curve and the residual vs that curve."""
    out = frame.copy()
    if curves is None or curves.empty or "position" not in curves.columns:
        out["age_curve_peak"] = float("nan")
        out["age_vs_peak"] = float("nan")
        out["age_curve_pred_log_mv"] = float("nan")
        out["age_curve_residual_log"] = float("nan")
        out["age_adjusted_fair_value_eur"] = pd.to_numeric(out.get(mv_col), errors="coerce")
        return out
    lookup = curves.set_index("position")
    intercepts, age_cs, age_sq_cs, peaks = [], [], [], []
    for pos in out["position"].fillna("Unknown"):
        if pos in lookup.index:
            row = lookup.loc[pos]
            intercepts.append(float(row["intercept"]))
            age_cs.append(float(row["age_coef"]))
            age_sq_cs.append(float(row["age_sq_coef"]))
            peaks.append(row["peak_age"])
        else:
            intercepts.append(np.nan)
            age_cs.append(np.nan)
            age_sq_cs.append(np.nan)
            peaks.append(np.nan)
    age = pd.to_numeric(out[age_col], errors="coerce")
    out["age_curve_peak"] = peaks
    out["age_vs_peak"] = age - pd.to_numeric(out["age_curve_peak"], errors="coerce")
    predicted = np.array(intercepts) + np.array(age_cs) * age.to_numpy() + np.array(age_sq_cs) * (
        age.to_numpy() ** 2
    )
    out["age_curve_pred_log_mv"] = predicted
    mv = pd.to_numeric(out[mv_col], errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        log_mv = np.where(mv > 0, np.log(mv), np.nan)
    out["age_curve_residual_log"] = log_mv - predicted
    out["age_adjusted_fair_value_eur"] = np.exp(predicted)
    return out


def backfill_age_adjusted_fair_value(
    frame: pd.DataFrame,
    curves: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Fill age_adjusted_fair_value_eur from the age curve, else fair_value_tree_eur.

    Never invents 0. Existing non-null values are kept.
    """
    out = frame.copy()
    current = (
        pd.to_numeric(out["age_adjusted_fair_value_eur"], errors="coerce")
        if "age_adjusted_fair_value_eur" in out.columns
        else pd.Series(pd.NA, index=out.index, dtype="Float64")
    )
    if current.notna().any() and current.notna().all():
        out["age_adjusted_fair_value_eur"] = current
        return out
    filled = current.copy()
    can_curve = (
        curves is not None
        and not curves.empty
        and "position" in out.columns
        and ("age" in out.columns or "age_at_valuation" in out.columns)
    )
    if can_curve:
        mv_col = "fair_value_tree_eur" if "fair_value_tree_eur" in out.columns else "market_value_in_eur"
        if mv_col in out.columns:
            scored = attach_age_curve_residual(out, curves, mv_col=mv_col)
            curve_vals = pd.to_numeric(scored["age_adjusted_fair_value_eur"], errors="coerce")
            filled = filled.where(filled.notna(), curve_vals)
    if "fair_value_tree_eur" in out.columns:
        fallback = pd.to_numeric(out["fair_value_tree_eur"], errors="coerce")
        filled = filled.where(filled.notna(), fallback)
    out["age_adjusted_fair_value_eur"] = filled
    return out


def ensure_age_adjusted_fair_value_column(spark: Any) -> dict[str, Any]:
    """09 helper: add/backfill Gold age_adjusted_fair_value_eur then leave TOM sync to the caller."""
    from moneyball_fabric.lakehouse import (
        add_delta_columns,
        align_frame_to_existing_table,
        read_spark_table_as_pandas,
        table_exists,
        write_delta_table,
    )

    if spark is None or not table_exists(spark, "fact_player_fair_value"):
        return {"status": "skipped", "reason": "fact_player_fair_value unavailable"}
    try:
        added = add_delta_columns(spark, "fact_player_fair_value", {"age_adjusted_fair_value_eur": "double"})
        frame = read_spark_table_as_pandas(spark, "fact_player_fair_value")
        curves = (
            read_spark_table_as_pandas(spark, "dim_age_curve")
            if table_exists(spark, "dim_age_curve")
            else pd.DataFrame()
        )
        filled = backfill_age_adjusted_fair_value(frame, curves)
        before = (
            pd.to_numeric(frame["age_adjusted_fair_value_eur"], errors="coerce")
            if "age_adjusted_fair_value_eur" in frame.columns
            else pd.Series(dtype="float64")
        )
        after = pd.to_numeric(filled["age_adjusted_fair_value_eur"], errors="coerce")
        wrote = bool(added) or int(after.notna().sum()) > int(before.notna().sum())
        if wrote:
            filled = align_frame_to_existing_table(
                filled,
                "fact_player_fair_value",
                spark=spark,
                extra_required={"age_adjusted_fair_value_eur": "double"},
            )
            write_delta_table(filled, "fact_player_fair_value", spark=spark)
        return {
            "status": "updated" if wrote else "present",
            "columns_added": added,
            "non_null": int(after.notna().sum()),
            "rows": int(len(filled)),
        }
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
