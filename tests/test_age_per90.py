from datetime import date

import numpy as np
import pandas as pd

from moneyball_fabric.dates import age_in_years, is_incomplete_summer_2026, season_start_year
from moneyball_fabric.performance import aggregate_season_stats, per_90
from moneyball_fabric.silver import clean_valuations, clean_transfers


def test_age_uses_365_25_day_year():
    age_decade = age_in_years(date(2000, 1, 1), date(2010, 1, 1))
    assert abs(age_decade - 10.0) < 0.01
    age = age_in_years(date(1998, 7, 1), date(2023, 7, 1))
    assert abs(age - 25.0) < 0.01


def test_age_at_valuation(valuations, players):
    out = clean_valuations(valuations, players, top5_only=False)
    ada = out[(out["player_id"] == 1) & (out["date"] == pd.Timestamp("2023-01-15"))].iloc[0]
    expected = age_in_years(date(1998, 7, 1), date(2023, 1, 15))
    assert abs(ada["age_at_valuation"] - expected) < 1e-9
    assert abs(ada["age_sq"] - expected**2) < 1e-9


def test_season_start_year_july_june():
    assert season_start_year(date(2024, 7, 1)) == 2024
    assert season_start_year(date(2024, 6, 30)) == 2023
    assert season_start_year(date(2025, 1, 15)) == 2024


def test_per90_undefined_when_minutes_not_positive():
    assert np.isnan(per_90(5, 0))
    assert np.isnan(per_90(5, -10))
    assert per_90(5, 90) == 5
    assert per_90(3, 180) == 1.5
    result = per_90(pd.Series([3, 0]), pd.Series([90, 0]))
    assert result[0] == 3
    assert np.isnan(result[1])


def test_season_aggregates_minutes_goals_and_share(appearances, games):
    stats = aggregate_season_stats(appearances, games, top5_only=True)
    assert set(stats["competition_id"].unique()) <= {"GB1", "L1", "ES1", "IT1", "FR1"}
    row = stats[(stats["player_id"] == 1) & (stats["season"] == 2023)].iloc[0]
    assert row["minutes"] == row["appearances"] * 90
    assert abs(row["goals_per90"] - (row["goals"] * 90 / row["minutes"])) < 1e-9
    assert 0 < row["appearance_share"] <= 1
    assert row["team_games"] >= row["appearances"]


def test_summer_2026_flag_on_transfers(transfers, players, clubs):
    out = clean_transfers(transfers, players, clubs, top5_only=True)
    flagged = out[out["is_incomplete_summer_2026"]]
    assert not flagged.empty
    assert (flagged["transfer_date"] >= pd.Timestamp("2026-06-01")).all()
    assert is_incomplete_summer_2026(date(2026, 7, 1))
    assert not is_incomplete_summer_2026(date(2025, 7, 1))
