"""Model comparison (LightGBM / XGBoost / CatBoost), residuals, breakout classifier."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    log_loss,
    mean_absolute_error,
    roc_auc_score,
)

from moneyball_fabric.features import design_matrix
from moneyball_fabric.trees import BACKEND_HGB, BACKEND_LIGHTGBM, BACKEND_XGBOOST, log_split_metrics

BACKEND_CATBOOST = "catboost"

AGE_BINS = (0, 21, 24, 28, 32, 99)
AGE_LABELS = ("U21", "21-24", "24-28", "28-32", "32+")


def fit_named_regressor(name: str, x: pd.DataFrame, y: pd.Series, *, random_state: int = 42, n_estimators: int = 200):
    name = name.lower()
    if name == BACKEND_LIGHTGBM:
        import lightgbm as lgb

        model = lgb.LGBMRegressor(
            n_estimators=n_estimators,
            learning_rate=0.05,
            num_leaves=31,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=random_state,
            verbosity=-1,
        )
        model.fit(x, y)
        return model, BACKEND_LIGHTGBM
    if name == BACKEND_XGBOOST:
        from xgboost import XGBRegressor

        model = XGBRegressor(
            n_estimators=n_estimators,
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
    if name == BACKEND_CATBOOST:
        try:
            from catboost import CatBoostRegressor
        except ImportError as exc:
            raise ImportError("catboost is not installed") from exc
        model = CatBoostRegressor(
            iterations=n_estimators,
            learning_rate=0.05,
            depth=6,
            random_seed=random_state,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x, y)
        return model, BACKEND_CATBOOST
    from sklearn.ensemble import HistGradientBoostingRegressor

    model = HistGradientBoostingRegressor(
        max_depth=6,
        learning_rate=0.05,
        max_iter=n_estimators,
        random_state=random_state,
    )
    model.fit(x, y)
    return model, BACKEND_HGB


def available_regressors() -> list[str]:
    names = []
    try:
        import lightgbm  # noqa: F401

        names.append(BACKEND_LIGHTGBM)
    except ImportError:
        pass
    try:
        import xgboost  # noqa: F401

        names.append(BACKEND_XGBOOST)
    except ImportError:
        pass
    try:
        import catboost  # noqa: F401

        names.append(BACKEND_CATBOOST)
    except ImportError:
        pass
    if not names:
        names.append(BACKEND_HGB)
    return names


def time_folds(frame: pd.DataFrame, season_col: str = "season") -> list[tuple[str, pd.DataFrame, pd.DataFrame]]:
    """Expanding-window folds that never use a later season to train an earlier one."""
    seasons = sorted(pd.to_numeric(frame[season_col], errors="coerce").dropna().unique().astype(int))
    folds = []
    for valid_season in seasons:
        train_part = frame[frame[season_col] < valid_season]
        valid_part = frame[frame[season_col] == valid_season]
        if train_part.empty or valid_part.empty:
            continue
        folds.append((f"valid_{valid_season}", train_part, valid_part))
    return folds


def _comparison_row(
    *,
    model_name: str,
    split_name: str,
    status: str,
    model_version: str | None,
    metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One fact_model_diagnostics row. Always includes Direct Lake sourceColumns."""
    row: dict[str, Any] = {
        "model_name": model_name,
        "model_version": model_version,
        "split_name": split_name,
        "status": status,
        "paid_transfer_mae_eur": np.nan,
        "paid_transfer_n": np.nan,
    }
    if metrics:
        row.update(metrics)
    else:
        row.update(
            {
                "n_rows": 0,
                "r2_log": np.nan,
                "rmse_log": np.nan,
                "mae_eur": np.nan,
                "medae_eur": np.nan,
            }
        )
    return row


def compare_regressors(
    train: pd.DataFrame,
    holdouts: dict[str, pd.DataFrame],
    *,
    backends: list[str] | None = None,
    n_estimators: int = 200,
    random_state: int = 42,
    model_version: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fit each backend on train; score every named holdout split.

    ``model_version`` is written onto every row so overwriting
    ``fact_model_diagnostics`` stays compatible with the TMDL / Direct Lake
    columns (notebook 04's ``diagnostics_rows`` already includes it).
    """
    backends = backends or available_regressors()
    x_train, y_train, dummy_columns = design_matrix(train, include_interactions=True)
    mask = y_train.notna()
    x_train, y_train = x_train.loc[mask].reset_index(drop=True), y_train.loc[mask].reset_index(drop=True)
    fitted: dict[str, Any] = {}
    rows = []
    for name in backends:
        try:
            model, backend = fit_named_regressor(
                name, x_train, y_train, random_state=random_state, n_estimators=n_estimators
            )
        except Exception as exc:
            rows.append(
                _comparison_row(
                    model_name=name,
                    split_name="train",
                    status=f"error:{exc}",
                    model_version=model_version,
                )
            )
            continue
        fitted[backend] = {"model": model, "dummy_columns": dummy_columns, "feature_names": list(x_train.columns)}
        pred_train = np.asarray(model.predict(x_train), dtype="float64")
        metrics = log_split_metrics(y_train.to_numpy(), pred_train)
        rows.append(
            _comparison_row(
                model_name=backend,
                split_name="train",
                status="ok",
                model_version=model_version,
                metrics=metrics,
            )
        )
        for split_name, part in holdouts.items():
            if part is None or part.empty:
                continue
            x_part, y_part, _ = design_matrix(
                part, dummy_columns=dummy_columns, include_interactions=True
            )
            x_part = x_part[list(x_train.columns)]
            pred = np.asarray(model.predict(x_part), dtype="float64")
            metrics = log_split_metrics(y_part.to_numpy(), pred)
            rows.append(
                _comparison_row(
                    model_name=backend,
                    split_name=split_name,
                    status="ok",
                    model_version=model_version,
                    metrics=metrics,
                )
            )
    return pd.DataFrame(rows), fitted


def residual_calibration_table(
    frame: pd.DataFrame,
    y_log_true: np.ndarray,
    y_log_pred: np.ndarray,
    *,
    model_name: str,
    split_name: str,
) -> pd.DataFrame:
    work = frame.copy().reset_index(drop=True)
    work["residual_log"] = np.asarray(y_log_true, dtype="float64") - np.asarray(y_log_pred, dtype="float64")
    work["abs_error_eur"] = np.abs(np.exp(y_log_true) - np.exp(y_log_pred))
    work["pred_eur"] = np.exp(y_log_pred)
    work["actual_eur"] = np.exp(y_log_true)
    age = pd.to_numeric(work.get("age"), errors="coerce")
    work["age_group"] = pd.cut(age, bins=list(AGE_BINS), labels=list(AGE_LABELS), right=False)

    rows = []
    for group_type, col in (("position", "position"), ("age_group", "age_group"), ("league", "league")):
        if col not in work.columns:
            continue
        for key, part in work.groupby(col, dropna=False, observed=False):
            if part.empty:
                continue
            actual = part["actual_eur"].to_numpy()
            pred = part["pred_eur"].to_numpy()
            slope = np.nan
            if len(part) >= 8 and np.std(pred) > 0:
                slope = float(np.polyfit(pred, actual, 1)[0])
            rows.append(
                {
                    "model_name": model_name,
                    "split_name": split_name,
                    "group_type": group_type,
                    "group_value": str(key),
                    "n_rows": int(len(part)),
                    "mean_residual_log": float(part["residual_log"].mean()),
                    "mae_eur": float(mean_absolute_error(actual, pred)),
                    "calibration_slope": slope,
                    "mean_actual_eur": float(np.mean(actual)),
                    "mean_pred_eur": float(np.mean(pred)),
                }
            )
    return pd.DataFrame(rows)


def breakout_labels(
    valuations: pd.DataFrame,
    *,
    horizon_years: int = 1,
    multiple: float = 1.5,
    max_age: float = 23.0,
) -> pd.DataFrame:
    """Label a breakout when MV at +12 months is ≥ ``multiple`` × current MV."""
    work = valuations.copy()
    work["date"] = pd.to_datetime(work["date"], errors="coerce")
    work["player_id"] = pd.to_numeric(work["player_id"], errors="coerce")
    work["market_value_in_eur"] = pd.to_numeric(work["market_value_in_eur"], errors="coerce")
    work = work.dropna(subset=["player_id", "date", "market_value_in_eur"])
    work["player_id"] = work["player_id"].astype("int64")
    work = work.reset_index(drop=True)
    work["_row"] = np.arange(len(work))
    work["horizon_date"] = work["date"] + pd.DateOffset(years=horizon_years)
    future = work[["player_id", "date", "market_value_in_eur"]].rename(
        columns={"date": "future_date", "market_value_in_eur": "mv_future"}
    ).sort_values("future_date", kind="mergesort")
    look = work[["player_id", "horizon_date", "_row"]].sort_values("horizon_date", kind="mergesort")
    asof = pd.merge_asof(
        look,
        future,
        left_on="horizon_date",
        right_on="future_date",
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    ).sort_values("_row")
    work["mv_future"] = asof["mv_future"].to_numpy()
    work["future_date"] = asof["future_date"].to_numpy()
    after = pd.to_datetime(work["future_date"], errors="coerce") > work["date"]
    work.loc[~after, ["mv_future", "future_date"]] = np.nan
    work["breakout"] = (
        (work["mv_future"] >= multiple * work["market_value_in_eur"])
        & work["mv_future"].notna()
    ).astype(int)
    if "age" in work.columns or "age_at_valuation" in work.columns:
        age = pd.to_numeric(work.get("age", work.get("age_at_valuation")), errors="coerce")
        work = work.loc[age.fillna(99) <= max_age].copy()
    work = work.dropna(subset=["mv_future"])
    return work.drop(columns=["_row"], errors="ignore")


def train_breakout_classifier(
    train: pd.DataFrame,
    test: pd.DataFrame,
    *,
    feature_cols: tuple[str, ...] = (
        "age",
        "minutes_lag",
        "goals_per90_lag",
        "assists_per90_lag",
        "appearance_share_lag",
        "international_caps",
        "league_strength_index",
        "age_vs_peak",
    ),
    random_state: int = 42,
) -> tuple[Any, dict[str, float], pd.DataFrame]:
    def _x(frame: pd.DataFrame) -> pd.DataFrame:
        data = {}
        for col in feature_cols:
            data[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0) if col in frame.columns else 0.0
        return pd.DataFrame(data, index=frame.index)

    x_train, y_train = _x(train), train["breakout"].astype(int)
    x_test, y_test = _x(test), test["breakout"].astype(int)
    try:
        import lightgbm as lgb

        model = lgb.LGBMClassifier(
            n_estimators=200,
            learning_rate=0.05,
            num_leaves=31,
            random_state=random_state,
            verbosity=-1,
        )
        model.fit(x_train, y_train)
        backend = "lightgbm"
    except Exception:
        from sklearn.ensemble import HistGradientBoostingClassifier

        model = HistGradientBoostingClassifier(max_depth=6, random_state=random_state)
        model.fit(x_train, y_train)
        backend = "hist_gradient_boosting"

    proba = np.asarray(model.predict_proba(x_test)[:, 1], dtype="float64")
    pred = (proba >= 0.5).astype(int)
    metrics = {
        "backend": backend,
        "n_train": float(len(train)),
        "n_test": float(len(test)),
        "positive_rate_train": float(y_train.mean()),
        "positive_rate_test": float(y_test.mean()),
        "accuracy": float(accuracy_score(y_test, pred)),
        "brier": float(brier_score_loss(y_test, proba)),
    }
    try:
        metrics["roc_auc"] = float(roc_auc_score(y_test, proba))
    except ValueError:
        metrics["roc_auc"] = float("nan")
    try:
        metrics["log_loss"] = float(log_loss(y_test, proba, labels=[0, 1]))
    except ValueError:
        metrics["log_loss"] = float("nan")
    scored = test.copy()
    scored["breakout_proba"] = proba
    scored["breakout_pred"] = pred
    return model, metrics, scored
