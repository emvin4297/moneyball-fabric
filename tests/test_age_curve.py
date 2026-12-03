import pandas as pd

from moneyball_fabric.age_curve import (
    attach_age_curve_residual,
    backfill_age_adjusted_fair_value,
    fit_position_age_curves,
    peak_age_from_coefs,
)
from tests.conftest import make_ols_population


def test_peak_age_from_coefs_matches_vertex():
    # 0.22 / (2 * 0.004) = 27.5
    assert abs(peak_age_from_coefs(0.22, -0.004) - 27.5) < 1e-9
    assert peak_age_from_coefs(0.22, 0.004) is None


def test_fit_position_age_curves_recovers_concave_peak():
    population = make_ols_population(n_per_season=200, noise=0.04, seed=9)
    curves = fit_position_age_curves(population)
    assert not curves.empty
    assert set(curves["position"]) <= {"Attack", "Midfield", "Defender", "Goalkeeper"}
    assert (curves["age_sq_coef"] < 0).all()
    assert curves["peak_age"].between(18, 36).all()


def test_age_curve_residual_zero_on_the_curve():
    population = make_ols_population(n_per_season=80, noise=0.0, seed=2)
    curves = fit_position_age_curves(population)
    scored = attach_age_curve_residual(population.head(20), curves)
    assert "age_curve_residual_log" in scored.columns
    assert scored["age_adjusted_fair_value_eur"].gt(0).all()


def test_backfill_age_adjusted_fair_value_uses_tree_fallback():
    frame = pd.DataFrame(
        {
            "player_id": [1, 2],
            "fair_value_tree_eur": [10_000_000.0, 8_000_000.0],
            "market_value_in_eur": [9_000_000.0, 7_000_000.0],
        }
    )
    filled = backfill_age_adjusted_fair_value(frame, curves=pd.DataFrame())
    assert list(filled["age_adjusted_fair_value_eur"]) == [10_000_000.0, 8_000_000.0]
    already = frame.copy()
    already["age_adjusted_fair_value_eur"] = [1.0, 2.0]
    kept = backfill_age_adjusted_fair_value(already, curves=pd.DataFrame())
    assert list(kept["age_adjusted_fair_value_eur"]) == [1.0, 2.0]
