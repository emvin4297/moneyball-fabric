import numpy as np

from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VALID, temporal_split
from moneyball_fabric.trees import train_tree, top_shap_drivers
from tests.conftest import make_ols_population


def test_tree_trains_and_predicts_on_synthetic_data():
    population = make_ols_population(n_per_season=120, noise=0.12, seed=3)
    splits = temporal_split(population)
    result = train_tree(splits[SPLIT_TRAIN], include_interactions=True, random_state=3)
    assert result.backend in {"lightgbm", "xgboost", "hist_gradient_boosting"}
    assert result.feature_names
    assert "age_x_goals_per90_lag" in result.feature_names

    pred_valid = result.predict_eur(splits[SPLIT_VALID])
    pred_test = result.predict_eur(splits[SPLIT_TEST])
    assert len(pred_valid) == len(splits[SPLIT_VALID])
    assert len(pred_test) == len(splits[SPLIT_TEST])
    assert np.all(pred_valid > 0)


def test_tree_explain_returns_three_drivers():
    population = make_ols_population(n_per_season=90, noise=0.1, seed=5)
    train = temporal_split(population)[SPLIT_TRAIN]
    result = train_tree(train, random_state=5)
    sample = train.head(12)
    drivers = result.explain(sample, k=3)
    assert len(drivers) == 12
    assert "shap_driver_1" in drivers.columns
    assert "shap_driver_3_value" in drivers.columns


def test_top_shap_drivers_order_by_abs():
    values = np.array([[0.1, -2.0, 0.5, 0.2], [3.0, 0.1, -0.2, 0.0]])
    names = ["a", "b", "c", "d"]
    out = top_shap_drivers(values, names, k=2)
    assert list(out["shap_driver_1"]) == ["b", "a"]
    assert out["shap_driver_1_value"].iloc[0] == -2.0
    assert out["shap_driver_1_value"].iloc[1] == 3.0
