from moneyball_fabric.advanced_ml import available_regressors, compare_regressors
from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VALID, temporal_split
from tests.conftest import make_ols_population


def test_compare_regressors_scores_each_split():
    population = make_ols_population(n_per_season=80, noise=0.1, seed=4)
    splits = temporal_split(population)
    backends = [name for name in available_regressors() if name != "catboost"][:2] or available_regressors()[:1]
    comparison, fitted = compare_regressors(
        splits[SPLIT_TRAIN],
        {SPLIT_VALID: splits[SPLIT_VALID], SPLIT_TEST: splits[SPLIT_TEST]},
        backends=backends,
        n_estimators=40,
        random_state=4,
        model_version="adv-test",
    )
    assert not comparison.empty
    assert set(comparison["split_name"]) >= {SPLIT_VALID, SPLIT_TEST, "train"}
    assert "model_version" in comparison.columns
    assert (comparison["model_version"] == "adv-test").all()
    assert "paid_transfer_mae_eur" in comparison.columns
    assert "paid_transfer_n" in comparison.columns
    assert fitted
    ok = comparison[comparison["status"] == "ok"]
    assert not ok.empty
    assert ok["r2_log"].notna().any()

    unlabeled, _ = compare_regressors(
        splits[SPLIT_TRAIN],
        {SPLIT_TEST: splits[SPLIT_TEST]},
        backends=backends[:1],
        n_estimators=20,
        random_state=4,
    )
    assert "model_version" in unlabeled.columns
