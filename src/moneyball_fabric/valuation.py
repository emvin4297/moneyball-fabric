"""Valuation gap, undervalued z-score, and paid-transfer evaluation."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from moneyball_fabric.fees import FEE_PAID
from moneyball_fabric.ols import OLSResult
from moneyball_fabric.trees import TreeResult, log_split_metrics


def residual_log_std(y_log_true: np.ndarray, y_log_pred: np.ndarray) -> float:
    resid = np.asarray(y_log_true, dtype="float64") - np.asarray(y_log_pred, dtype="float64")
    resid = resid[np.isfinite(resid)]
    if resid.size < 2:
        return 1.0
    std = float(np.std(resid, ddof=1))
    return std if std > 0 else 1.0


def valuation_gap_eur(market_value: np.ndarray, fair_value: np.ndarray) -> np.ndarray:
    """Positive gap means the player is undervalued relative to the model."""
    return np.asarray(fair_value, dtype="float64") - np.asarray(market_value, dtype="float64")


def valuation_gap_pct(market_value: np.ndarray, fair_value: np.ndarray) -> np.ndarray:
    market = np.asarray(market_value, dtype="float64")
    fair = np.asarray(fair_value, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(market > 0, (fair - market) / market, np.nan)


def undervalued_zscore(
    market_value: np.ndarray,
    fair_value: np.ndarray,
    log_residual_std: float,
) -> np.ndarray:
    """Z-score of log(fair) - log(market). Positive = undervalued."""
    market = np.asarray(market_value, dtype="float64")
    fair = np.asarray(fair_value, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        log_gap = np.where((market > 0) & (fair > 0), np.log(fair) - np.log(market), np.nan)
    denom = log_residual_std if log_residual_std and log_residual_std > 0 else 1.0
    return log_gap / denom


def score_frame(
    frame: pd.DataFrame,
    *,
    market_col: str,
    fair_col: str,
    std: float,
    prefix: str,
) -> pd.DataFrame:
    out = frame.copy()
    market = pd.to_numeric(out[market_col], errors="coerce").to_numpy()
    fair = pd.to_numeric(out[fair_col], errors="coerce").to_numpy()
    out[f"residual_{prefix}_eur"] = market - fair
    out[f"valuation_gap_{prefix}_eur"] = valuation_gap_eur(market, fair)
    out[f"valuation_gap_{prefix}_pct"] = valuation_gap_pct(market, fair)
    out[f"undervalued_zscore_{prefix}"] = undervalued_zscore(market, fair, std)
    return out


def build_fair_value_table(
    featured: pd.DataFrame,
    ols_result: OLSResult,
    tree_result: TreeResult,
    *,
    ols_log_std: float,
    tree_log_std: float,
    model_version: str,
    compute_shap: bool = True,
) -> pd.DataFrame:
    work = featured.copy().reset_index(drop=True)
    work["fair_value_ols_eur"] = ols_result.predict_eur(work)
    work["fair_value_tree_eur"] = tree_result.predict_eur(work)
    work = score_frame(
        work, market_col="market_value_in_eur", fair_col="fair_value_ols_eur", std=ols_log_std, prefix="ols"
    )
    work = score_frame(
        work,
        market_col="market_value_in_eur",
        fair_col="fair_value_tree_eur",
        std=tree_log_std,
        prefix="tree",
    )
    if compute_shap:
        drivers = tree_result.explain(work, k=3).reset_index(drop=True)
        work = pd.concat([work, drivers], axis=1)
    work["undervalued_zscore"] = work["undervalued_zscore_tree"]
    work["model_version"] = model_version
    work["tree_backend"] = tree_result.backend
    keep = [
        "player_id",
        "date",
        "season",
        "season_label",
        "split_name",
        "club_id",
        "competition_id",
        "league",
        "position",
        "age",
        "minutes_lag",
        "goals_per90_lag",
        "name",
        "market_value_in_eur",
        "fair_value_ols_eur",
        "fair_value_tree_eur",
        "residual_ols_eur",
        "residual_tree_eur",
        "valuation_gap_ols_eur",
        "valuation_gap_tree_eur",
        "valuation_gap_ols_pct",
        "valuation_gap_tree_pct",
        "undervalued_zscore_ols",
        "undervalued_zscore_tree",
        "undervalued_zscore",
        "shap_driver_1",
        "shap_driver_1_value",
        "shap_driver_2",
        "shap_driver_2_value",
        "shap_driver_3",
        "shap_driver_3_value",
        "model_version",
        "tree_backend",
    ]
    return work[[c for c in keep if c in work.columns]].copy()


def evaluate_paid_transfers(
    transfers: pd.DataFrame,
    fair_values: pd.DataFrame,
    *,
    fair_col: str = "fair_value_tree_eur",
) -> pd.DataFrame:
    """Compare predicted fair value with actual paid transfer fees.

    Fair value is taken from the latest valuation on or before the transfer date
    (as-of join) so the comparison does not use post-transfer information.
    """
    paid = transfers.copy()
    if "fee_class" in paid.columns:
        paid = paid[paid["fee_class"] == FEE_PAID]
    else:
        paid = paid[pd.to_numeric(paid["transfer_fee"], errors="coerce") > 0]
    paid["transfer_date"] = pd.to_datetime(paid["transfer_date"], errors="coerce").astype(
        "datetime64[ns]"
    )
    paid = paid.dropna(subset=["transfer_date", "player_id"])
    paid["player_id"] = pd.to_numeric(paid["player_id"], errors="coerce")
    paid = paid.dropna(subset=["player_id"])
    paid["player_id"] = paid["player_id"].astype("int64")

    fv = fair_values.copy()
    date_col = "date" if "date" in fv.columns else "valuation_date"
    fv["valuation_date"] = pd.to_datetime(fv[date_col], errors="coerce").astype("datetime64[ns]")
    fv["player_id"] = pd.to_numeric(fv["player_id"], errors="coerce")
    fv = fv.dropna(subset=["player_id", "valuation_date"])
    fv["player_id"] = fv["player_id"].astype("int64")

    keep_fv = ["player_id", "valuation_date", fair_col]
    if "market_value_in_eur" in fv.columns:
        keep_fv.append("market_value_in_eur")
    if "model_version" in fv.columns:
        keep_fv.append("model_version")
    fv_slim = fv[keep_fv].rename(columns={"market_value_in_eur": "market_value_at_model"})
    # pandas 3.x merge_asof requires the on-key to be globally sorted (not only within `by`).
    fv_slim = fv_slim.sort_values("valuation_date", kind="mergesort")
    paid = paid.sort_values("transfer_date", kind="mergesort")
    merged = pd.merge_asof(
        paid,
        fv_slim,
        left_on="transfer_date",
        right_on="valuation_date",
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    )
    merged = merged.dropna(subset=[fair_col, "transfer_fee"])
    merged["date_key"] = pd.to_numeric(
        pd.to_datetime(merged["transfer_date"], errors="coerce").dt.strftime("%Y%m%d"),
        errors="coerce",
    ).astype("Int64")
    merged["transfer_surplus_eur"] = merged[fair_col] - merged["transfer_fee"]
    merged["transfer_surplus_pct"] = np.where(
        merged["transfer_fee"] > 0,
        merged["transfer_surplus_eur"] / merged["transfer_fee"],
        np.nan,
    )
    merged["abs_error_eur"] = (merged[fair_col] - merged["transfer_fee"]).abs()
    return merged


FACT_MODEL_DIAGNOSTICS_COLUMNS: dict[str, str] = {
    "model_name": "string",
    "model_version": "string",
    "split_name": "string",
    "n_rows": "bigint",
    "mae_eur": "double",
    "medae_eur": "double",
    "r2_log": "double",
    "rmse_log": "double",
    "paid_transfer_mae_eur": "double",
    "paid_transfer_n": "bigint",
}

_TREE_MODEL_NAMES = frozenset(
    {"lightgbm", "xgboost", "catboost", "hist_gradient_boosting", "hgb"}
)


def tree_test_diagnostics_mask(frame: pd.DataFrame) -> pd.Series:
    """Notebook 04 attaches paid-transfer MAE to tree models on the test split."""
    names = frame["model_name"].astype(str)
    splits = frame["split_name"].astype(str)
    is_tree = names.str.startswith("tree") | names.str.lower().isin(_TREE_MODEL_NAMES)
    return is_tree & (splits == "test")


def paid_transfer_summary(paid: pd.DataFrame | None) -> tuple[float, int] | None:
    """Return (mae_eur, n) from fact_paid_transfer_eval. None if it cannot be computed."""
    if paid is None or len(paid) == 0:
        return None
    if "abs_error_eur" not in paid.columns:
        return None
    mae = float(pd.to_numeric(paid["abs_error_eur"], errors="coerce").mean())
    return mae, int(len(paid))


def attach_paid_transfer_diagnostics(
    diagnostics: pd.DataFrame, paid: pd.DataFrame | None
) -> pd.DataFrame:
    """Keep paid_transfer_* on fact_model_diagnostics (same rule as notebook 04).

    Values are computed from ``fact_paid_transfer_eval.abs_error_eur`` when present.
    Missing data stays typed null — never a fake 0.
    """
    out = diagnostics.copy()
    if "paid_transfer_mae_eur" not in out.columns:
        out["paid_transfer_mae_eur"] = np.nan
    if "paid_transfer_n" not in out.columns:
        out["paid_transfer_n"] = np.nan
    summary = paid_transfer_summary(paid)
    if summary is None or "model_name" not in out.columns or "split_name" not in out.columns:
        return out
    mae, n_paid = summary
    mask = tree_test_diagnostics_mask(out)
    out.loc[mask, "paid_transfer_mae_eur"] = mae
    out.loc[mask, "paid_transfer_n"] = n_paid
    return out


def diagnostics_rows(
    *,
    model_name: str,
    model_version: str,
    split_name: str,
    y_log_true: np.ndarray,
    y_log_pred: np.ndarray,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    metrics = log_split_metrics(y_log_true, y_log_pred)
    row = {
        "model_name": model_name,
        "model_version": model_version,
        "split_name": split_name,
        "n_rows": int(metrics["n_rows"]),
        "mae_eur": metrics["mae_eur"],
        "medae_eur": metrics["medae_eur"],
        "r2_log": metrics["r2_log"],
        "rmse_log": metrics["rmse_log"],
    }
    if extra:
        row.update(extra)
    return row
