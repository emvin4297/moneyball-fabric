"""Non-linear fair-value model: LightGBM with XGBoost / HGB fallback + SHAP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    r2_score,
)

from moneyball_fabric.features import design_matrix

BACKEND_LIGHTGBM = "lightgbm"
BACKEND_XGBOOST = "xgboost"
BACKEND_HGB = "hist_gradient_boosting"


def _fit_backend(x: pd.DataFrame, y: pd.Series, random_state: int = 42) -> tuple[Any, str]:
    try:
        import lightgbm as lgb

        model = lgb.LGBMRegressor(
            n_estimators=400,
            learning_rate=0.05,
            num_leaves=31,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=random_state,
            verbosity=-1,
        )
        model.fit(x, y)
        return model, BACKEND_LIGHTGBM
    except Exception:
        pass
    try:
        from xgboost import XGBRegressor

        model = XGBRegressor(
            n_estimators=400,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=random_state,
            n_jobs=1,
            verbosity=0,
        )
        model.fit(x, y)
        return model, BACKEND_XGBOOST
    except Exception:
        from sklearn.ensemble import HistGradientBoostingRegressor

        model = HistGradientBoostingRegressor(
            max_depth=6,
            learning_rate=0.05,
            max_iter=300,
            random_state=random_state,
        )
        model.fit(x, y)
        return model, BACKEND_HGB


def _shap_values(model: Any, backend: str, x: pd.DataFrame) -> np.ndarray | None:
    try:
        import shap
    except ImportError:
        return None
    try:
        if backend in {BACKEND_LIGHTGBM, BACKEND_XGBOOST}:
            explainer = shap.TreeExplainer(model)
            values = explainer.shap_values(x)
        else:
            explainer = shap.Explainer(model.predict, x)
            explanation = explainer(x)
            values = explanation.values
        values = np.asarray(values)
        if values.ndim == 3:
            values = values[:, :, 0]
        return values
    except Exception:
        return None


def top_shap_drivers(
    shap_values: np.ndarray,
    feature_names: list[str],
    k: int = 3,
) -> pd.DataFrame:
    """Return per-row top-k SHAP feature names and signed contributions."""
    n, p = shap_values.shape
    k = min(k, p)
    order = np.argsort(-np.abs(shap_values), axis=1)[:, :k]
    records = {}
    for rank in range(k):
        idx = order[:, rank]
        records[f"shap_driver_{rank + 1}"] = [feature_names[i] for i in idx]
        records[f"shap_driver_{rank + 1}_value"] = shap_values[np.arange(n), idx]
    return pd.DataFrame(records)


@dataclass
class TreeResult:
    model: Any
    backend: str
    feature_names: list[str]
    dummy_columns: list[str]
    include_interactions: bool

    def predict_log(self, frame: pd.DataFrame) -> np.ndarray:
        x, _, _ = design_matrix(
            frame,
            dummy_columns=self.dummy_columns,
            include_interactions=self.include_interactions,
        )
        x = x[self.feature_names]
        return np.asarray(self.model.predict(x), dtype="float64")

    def predict_eur(self, frame: pd.DataFrame) -> np.ndarray:
        return np.exp(self.predict_log(frame))

    def explain(self, frame: pd.DataFrame, k: int = 3) -> pd.DataFrame:
        x, _, _ = design_matrix(
            frame,
            dummy_columns=self.dummy_columns,
            include_interactions=self.include_interactions,
        )
        x = x[self.feature_names]
        values = _shap_values(self.model, self.backend, x)
        if values is None:
            empty = {f"shap_driver_{i}": [None] * len(frame) for i in range(1, k + 1)}
            empty.update({f"shap_driver_{i}_value": [np.nan] * len(frame) for i in range(1, k + 1)})
            return pd.DataFrame(empty, index=frame.index)
        drivers = top_shap_drivers(values, self.feature_names, k=k)
        drivers.index = frame.index
        return drivers


def train_tree(
    train: pd.DataFrame,
    *,
    include_interactions: bool = True,
    random_state: int = 42,
) -> TreeResult:
    x, y, dummy_columns = design_matrix(train, include_interactions=include_interactions)
    mask = y.notna()
    x, y = x.loc[mask].reset_index(drop=True), y.loc[mask].reset_index(drop=True)
    if x.empty:
        raise ValueError("Tree train frame is empty after dropping NA targets")
    model, backend = _fit_backend(x, y, random_state=random_state)
    return TreeResult(
        model=model,
        backend=backend,
        feature_names=list(x.columns),
        dummy_columns=dummy_columns,
        include_interactions=include_interactions,
    )


def log_split_metrics(y_log_true: np.ndarray, y_log_pred: np.ndarray) -> dict[str, float]:
    y_log_true = np.asarray(y_log_true, dtype="float64")
    y_log_pred = np.asarray(y_log_pred, dtype="float64")
    mask = np.isfinite(y_log_true) & np.isfinite(y_log_pred)
    y_log_true, y_log_pred = y_log_true[mask], y_log_pred[mask]
    y_true_eur = np.exp(y_log_true)
    y_pred_eur = np.exp(y_log_pred)
    return {
        "n_rows": float(len(y_log_true)),
        "r2_log": float(r2_score(y_log_true, y_log_pred)),
        "rmse_log": float(np.sqrt(mean_squared_error(y_log_true, y_log_pred))),
        "mae_eur": float(mean_absolute_error(y_true_eur, y_pred_eur)),
        "medae_eur": float(median_absolute_error(y_true_eur, y_pred_eur)),
    }
