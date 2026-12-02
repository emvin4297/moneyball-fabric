"""Econometric baseline: log-market-value OLS with quadratic age and fixed effects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from moneyball_fabric.config import (
    MODEL_LOG_TARGET_COL,
    OLS_REFERENCE_LEAGUE,
    OLS_REFERENCE_POSITION,
)


OLS_FORMULA = (
    f"{MODEL_LOG_TARGET_COL} ~ age + age_sq "
    f"+ C(position, Treatment('{OLS_REFERENCE_POSITION}')) "
    f"+ C(league, Treatment('{OLS_REFERENCE_LEAGUE}')) "
    "+ minutes_lag + goals_per90_lag + assists_per90_lag + appearance_share_lag "
    "+ international_caps + international_goals"
)


@dataclass
class OLSResult:
    model: Any
    formula: str
    coefficients: pd.DataFrame
    peak_age: float | None
    league_premiums: pd.DataFrame
    n_obs: int
    r2: float
    r2_adj: float
    position_levels: tuple[str, ...] = ()
    league_levels: tuple[str, ...] = ()

    def _align_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Map unseen position/league levels to the training reference so predict() is defined."""
        out = frame.copy()
        if self.position_levels:
            out["position"] = out["position"].where(
                out["position"].isin(self.position_levels), OLS_REFERENCE_POSITION
            )
        if self.league_levels:
            out["league"] = out["league"].where(
                out["league"].isin(self.league_levels), OLS_REFERENCE_LEAGUE
            )
        out["position"] = out["position"].fillna(OLS_REFERENCE_POSITION)
        out["league"] = out["league"].fillna(OLS_REFERENCE_LEAGUE)
        return out

    def predict_log(self, frame: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model.predict(self._align_frame(frame)), dtype="float64")

    def predict_eur(self, frame: pd.DataFrame) -> np.ndarray:
        return np.exp(self.predict_log(frame))


def _peak_age(params: pd.Series) -> float | None:
    if "age" not in params.index or "age_sq" not in params.index:
        return None
    b1 = float(params["age"])
    b2 = float(params["age_sq"])
    if b2 >= 0 or not np.isfinite(b1) or not np.isfinite(b2):
        return None
    return float(-b1 / (2.0 * b2))


def _coefficient_table(model: Any) -> pd.DataFrame:
    conf = model.conf_int()
    return pd.DataFrame(
        {
            "term": model.params.index,
            "coefficient": model.params.to_numpy(),
            "std_error": model.bse.to_numpy(),
            "t_stat": model.tvalues.to_numpy(),
            "p_value": model.pvalues.to_numpy(),
            "conf_low": conf.iloc[:, 0].to_numpy(),
            "conf_high": conf.iloc[:, 1].to_numpy(),
        }
    )


def _league_premiums(coeff: pd.DataFrame) -> pd.DataFrame:
    mask = coeff["term"].str.contains(r"C\(league", regex=True)
    premiums = coeff.loc[mask].copy()
    premiums["league"] = premiums["term"].str.extract(r"\[T\.(.+?)\]")
    intercept = pd.DataFrame(
        [
            {
                "term": f"C(league, Treatment('{OLS_REFERENCE_LEAGUE}'))[ref]",
                "coefficient": 0.0,
                "std_error": 0.0,
                "t_stat": np.nan,
                "p_value": np.nan,
                "conf_low": 0.0,
                "conf_high": 0.0,
                "league": OLS_REFERENCE_LEAGUE,
            }
        ]
    )
    out = pd.concat([intercept, premiums], ignore_index=True)
    out["premium_vs_premier_league_log"] = out["coefficient"]
    out["premium_vs_premier_league_pct"] = np.exp(out["coefficient"]) - 1.0
    return out


def train_ols(train: pd.DataFrame, formula: str = OLS_FORMULA) -> OLSResult:
    required = [
        MODEL_LOG_TARGET_COL,
        "age",
        "age_sq",
        "position",
        "league",
        "minutes_lag",
        "goals_per90_lag",
        "assists_per90_lag",
        "appearance_share_lag",
        "international_caps",
        "international_goals",
    ]
    work = train.dropna(subset=required).copy()
    if work.empty:
        raise ValueError("OLS train frame is empty after dropping NA features")
    fitted = smf.ols(formula=formula, data=work).fit()
    coeff = _coefficient_table(fitted)
    return OLSResult(
        model=fitted,
        formula=formula,
        coefficients=coeff,
        peak_age=_peak_age(fitted.params),
        league_premiums=_league_premiums(coeff),
        n_obs=int(fitted.nobs),
        r2=float(fitted.rsquared),
        r2_adj=float(fitted.rsquared_adj),
        position_levels=tuple(sorted(work["position"].dropna().astype(str).unique())),
        league_levels=tuple(sorted(work["league"].dropna().astype(str).unique())),
    )


def ols_mlflow_payload(result: OLSResult) -> dict[str, Any]:
    """Serializable params/metrics for the Fabric MLflow run (computed, not invented)."""
    return {
        "params": {
            "model_family": "ols",
            "formula": result.formula,
            "reference_league": OLS_REFERENCE_LEAGUE,
            "reference_position": OLS_REFERENCE_POSITION,
            "n_obs": result.n_obs,
        },
        "metrics": {
            "r2_log_train": result.r2,
            "r2_log_adj_train": result.r2_adj,
            "peak_age": result.peak_age if result.peak_age is not None else float("nan"),
            "age_coefficient": float(result.model.params.get("age", float("nan"))),
            "age_sq_coefficient": float(result.model.params.get("age_sq", float("nan"))),
        },
        "artifacts": {
            "coefficients": result.coefficients,
            "league_premiums": result.league_premiums,
        },
    }
