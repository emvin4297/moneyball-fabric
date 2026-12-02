import numpy as np

from moneyball_fabric.ols import train_ols
from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VALID, temporal_split
from tests.conftest import make_ols_population


def test_ols_recovers_quadratic_age_and_league_premiums():
    population = make_ols_population(n_per_season=220, noise=0.05, seed=7)
    splits = temporal_split(population)
    result = train_ols(splits[SPLIT_TRAIN])

    assert result.n_obs == len(splits[SPLIT_TRAIN].dropna(subset=["log_market_value"]))
    assert result.peak_age is not None
    assert abs(result.peak_age - 27.5) < 1.5  # 0.22 / (2 * 0.004) = 27.5

    params = result.model.params
    assert params["age"] > 0
    assert params["age_sq"] < 0

    premiums = result.league_premiums.set_index("league")["coefficient"]
    assert premiums["GB1"] == 0.0
    assert premiums["FR1"] < premiums["GB1"]
    assert premiums["L1"] < 0

    pred = result.predict_eur(splits[SPLIT_VALID])
    assert len(pred) == len(splits[SPLIT_VALID])
    assert np.all(pred > 0)


def test_ols_predict_matches_exp_log():
    population = make_ols_population(n_per_season=80, noise=0.02, seed=1)
    train = temporal_split(population)[SPLIT_TRAIN]
    result = train_ols(train)
    sample = train.head(10)
    np.testing.assert_allclose(result.predict_eur(sample), np.exp(result.predict_log(sample)))


def test_splits_cover_train_valid_test():
    population = make_ols_population()
    splits = temporal_split(population)
    assert not splits[SPLIT_TRAIN].empty
    assert not splits[SPLIT_VALID].empty
    assert not splits[SPLIT_TEST].empty
    assert splits[SPLIT_TRAIN]["season"].max() == 2023
    assert set(splits[SPLIT_VALID]["season"].unique()) == {2024}
    assert set(splits[SPLIT_TEST]["season"].unique()) == {2025}
