"""Synthetic Transfermarkt-shaped fixtures for unit tests."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(42)


@pytest.fixture
def competitions() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "competition_id": "GB1",
                "competition_code": "premier-league",
                "name": "premier-league",
                "sub_type": "first_tier",
                "type": "domestic_league",
                "country_id": 189,
                "country_name": "England",
                "domestic_league_code": "GB1",
                "confederation": "europa",
                "total_clubs": 20,
                "url": "https://example.test/GB1",
            },
            {
                "competition_id": "L1",
                "competition_code": "bundesliga",
                "name": "bundesliga",
                "sub_type": "first_tier",
                "type": "domestic_league",
                "country_id": 40,
                "country_name": "Germany",
                "domestic_league_code": "L1",
                "confederation": "europa",
                "total_clubs": 18,
                "url": "https://example.test/L1",
            },
            {
                "competition_id": "A1",
                "competition_code": "bundesliga-at",
                "name": "bundesliga",
                "sub_type": "first_tier",
                "type": "domestic_league",
                "country_id": 127,
                "country_name": "Austria",
                "domestic_league_code": "A1",
                "confederation": "europa",
                "total_clubs": 12,
                "url": "https://example.test/A1",
            },
        ]
    )


@pytest.fixture
def clubs() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "club_id": 281,
                "club_code": "manchester-city",
                "name": "Manchester City",
                "domestic_competition_id": "GB1",
                "stadium_name": "Etihad",
                "stadium_seats": 53000,
                "squad_size": 25,
                "national_team_players": 18,
                "last_season": 2025,
                "url": "https://example.test/club/281",
            },
            {
                "club_id": 27,
                "club_code": "bayern-munich",
                "name": "Bayern Munich",
                "domestic_competition_id": "L1",
                "stadium_name": "Allianz Arena",
                "stadium_seats": 75000,
                "squad_size": 26,
                "national_team_players": 16,
                "last_season": 2025,
                "url": "https://example.test/club/27",
            },
            {
                "club_id": 9999,
                "club_code": "austria-club",
                "name": "Non Top5 Club",
                "domestic_competition_id": "A1",
                "stadium_name": "Other",
                "stadium_seats": 10000,
                "squad_size": 22,
                "national_team_players": 2,
                "last_season": 2025,
                "url": "https://example.test/club/9999",
            },
        ]
    )


@pytest.fixture
def players() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "player_id": 1,
                "first_name": "Ada",
                "last_name": "Forward",
                "name": "Ada Forward",
                "date_of_birth": date(1998, 7, 1),
                "position": "Attack",
                "sub_position": "Centre-Forward",
                "current_club_id": 281,
                "current_club_name": "Manchester City",
                "current_club_domestic_competition_id": "GB1",
                "international_caps": 20,
                "international_goals": 8,
                "market_value_in_eur": 40_000_000,
                "highest_market_value_in_eur": 50_000_000,
                "last_season": 2025,
            },
            {
                "player_id": 2,
                "first_name": "Ben",
                "last_name": "Mid",
                "name": "Ben Mid",
                "date_of_birth": date(1995, 1, 15),
                "position": "Midfield",
                "sub_position": "Central Midfield",
                "current_club_id": 27,
                "current_club_name": "Bayern Munich",
                "current_club_domestic_competition_id": "L1",
                "international_caps": 5,
                "international_goals": 0,
                "market_value_in_eur": 12_000_000,
                "highest_market_value_in_eur": 15_000_000,
                "last_season": 2025,
            },
            {
                "player_id": 3,
                "first_name": "Cara",
                "last_name": "Keep",
                "name": "Cara Keep",
                "date_of_birth": date(2000, 6, 30),
                "position": "Goalkeeper",
                "sub_position": "Goalkeeper",
                "current_club_id": 9999,
                "current_club_name": "Non Top5 Club",
                "current_club_domestic_competition_id": "A1",
                "international_caps": 0,
                "international_goals": 0,
                "market_value_in_eur": 500_000,
                "highest_market_value_in_eur": 500_000,
                "last_season": 2025,
            },
        ]
    )


@pytest.fixture
def transfers() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "player_id": 1,
                "transfer_date": date(2023, 7, 1),
                "transfer_season": "23/24",
                "from_club_id": 27,
                "to_club_id": 281,
                "from_club_name": "Bayern Munich",
                "to_club_name": "Manchester City",
                "transfer_fee": 25_000_000.0,
                "market_value_in_eur": 30_000_000.0,
                "player_name": "Ada Forward",
            },
            {
                "player_id": 2,
                "transfer_date": date(2024, 8, 1),
                "transfer_season": "24/25",
                "from_club_id": 281,
                "to_club_id": 27,
                "from_club_name": "Manchester City",
                "to_club_name": "Bayern Munich",
                "transfer_fee": 0.0,
                "market_value_in_eur": 10_000_000.0,
                "player_name": "Ben Mid",
            },
            {
                "player_id": 1,
                "transfer_date": date(2025, 1, 15),
                "transfer_season": "24/25",
                "from_club_id": 281,
                "to_club_id": 27,
                "from_club_name": "Manchester City",
                "to_club_name": "Bayern Munich",
                "transfer_fee": np.nan,
                "market_value_in_eur": 35_000_000.0,
                "player_name": "Ada Forward",
            },
            {
                "player_id": 2,
                "transfer_date": date(2026, 7, 1),
                "transfer_season": "26/27",
                "from_club_id": 27,
                "to_club_id": 281,
                "from_club_name": "Bayern Munich",
                "to_club_name": "Manchester City",
                "transfer_fee": 8_000_000.0,
                "market_value_in_eur": 11_000_000.0,
                "player_name": "Ben Mid",
            },
        ]
    )


def _game(game_id: int, competition_id: str, season: int, match_date: date, home: int, away: int) -> dict:
    return {
        "game_id": game_id,
        "competition_id": competition_id,
        "season": season,
        "round": "1. Matchday",
        "date": match_date,
        "home_club_id": home,
        "away_club_id": away,
        "home_club_goals": 1,
        "away_club_goals": 0,
        "home_club_name": "Home",
        "away_club_name": "Away",
        "competition_type": "domestic_league",
    }


@pytest.fixture
def games() -> pd.DataFrame:
    rows = []
    gid = 1
    for season, start in [(2022, date(2022, 8, 15)), (2023, date(2023, 8, 15)), (2024, date(2024, 8, 15))]:
        for week in range(10):
            d = date(start.year, start.month, min(28, start.day + week))
            rows.append(_game(gid, "GB1", season, d, 281, 27))
            gid += 1
            rows.append(_game(gid, "L1", season, d, 27, 281))
            gid += 1
    rows.append(_game(gid, "A1", 2023, date(2023, 9, 1), 9999, 9999))
    return pd.DataFrame(rows)


@pytest.fixture
def appearances(games: pd.DataFrame) -> pd.DataFrame:
    rows = []
    appearance_id = 1
    for game in games.itertuples():
        if game.competition_id == "A1":
            continue
        player_id = 1 if game.competition_id == "GB1" else 2
        club_id = 281 if player_id == 1 else 27
        rows.append(
            {
                "appearance_id": f"{game.game_id}_{player_id}",
                "game_id": game.game_id,
                "player_id": player_id,
                "player_club_id": club_id,
                "player_current_club_id": club_id,
                "date": game.date,
                "player_name": "Ada Forward" if player_id == 1 else "Ben Mid",
                "competition_id": game.competition_id,
                "yellow_cards": 1 if appearance_id % 7 == 0 else 0,
                "red_cards": 0,
                "goals": 1 if appearance_id % 3 == 0 else 0,
                "assists": 1 if appearance_id % 5 == 0 else 0,
                "minutes_played": 90,
            }
        )
        appearance_id += 1
    return pd.DataFrame(rows)


@pytest.fixture
def valuations() -> pd.DataFrame:
    rows = []
    for player_id, club_id, league in [(1, 281, "GB1"), (2, 27, "L1")]:
        for year, month, day in [
            (2023, 1, 15),
            (2023, 12, 15),
            (2024, 9, 1),
            (2025, 9, 1),
        ]:
            rows.append(
                {
                    "player_id": player_id,
                    "date": date(year, month, day),
                    "market_value_in_eur": 20_000_000 + player_id * 1_000_000 + year * 10,
                    "current_club_name": "Club",
                    "current_club_id": club_id,
                    "player_club_domestic_competition_id": league,
                }
            )
    rows.append(
        {
            "player_id": 3,
            "date": date(2024, 9, 1),
            "market_value_in_eur": 400_000,
            "current_club_name": "Non Top5 Club",
            "current_club_id": 9999,
            "player_club_domestic_competition_id": "A1",
        }
    )
    return pd.DataFrame(rows)


@pytest.fixture
def bronze(
    competitions, clubs, players, valuations, transfers, appearances, games
) -> dict[str, pd.DataFrame]:
    return {
        "competitions": competitions,
        "clubs": clubs,
        "players": players,
        "player_valuations": valuations,
        "transfers": transfers,
        "appearances": appearances,
        "games": games,
    }


def make_ols_population(n_per_season: int = 180, noise: float = 0.08, seed: int = 42) -> pd.DataFrame:
    """Known DGP used to test OLS recovery: log(MV) is quadratic in age with league FE."""
    rng = np.random.default_rng(seed)
    leagues = ["GB1", "L1", "ES1", "IT1", "FR1"]
    positions = ["Attack", "Midfield", "Defender", "Goalkeeper"]
    league_premium = {"GB1": 0.0, "L1": -0.25, "ES1": -0.10, "IT1": -0.15, "FR1": -0.30}
    rows = []
    player_id = 1
    for season in (2022, 2023, 2024, 2025):
        for _ in range(n_per_season):
            age = float(rng.uniform(18, 36))
            league = str(rng.choice(leagues))
            position = str(rng.choice(positions))
            minutes_lag = float(rng.uniform(900, 3000))
            goals_per90_lag = float(rng.uniform(0, 0.8))
            assists_per90_lag = float(rng.uniform(0, 0.5))
            appearance_share_lag = float(rng.uniform(0.3, 1.0))
            caps = float(rng.integers(0, 40))
            ig = float(rng.integers(0, 10))
            log_mv = (
                14.0
                + 0.22 * age
                - 0.004 * age**2
                + league_premium[league]
                + 0.00015 * minutes_lag
                + 0.35 * goals_per90_lag
                + 0.20 * assists_per90_lag
                + 0.40 * appearance_share_lag
                + 0.01 * caps
                + 0.02 * ig
                + rng.normal(0, noise)
            )
            rows.append(
                {
                    "player_id": player_id,
                    "date": date(season + 1, 1, 15),
                    "season": season,
                    "age": age,
                    "age_sq": age**2,
                    "league": league,
                    "position": position,
                    "minutes_lag": minutes_lag,
                    "goals_per90_lag": goals_per90_lag,
                    "assists_per90_lag": assists_per90_lag,
                    "appearance_share_lag": appearance_share_lag,
                    "international_caps": caps,
                    "international_goals": ig,
                    "lag_season": season - 1,
                    "market_value_in_eur": float(np.exp(log_mv)),
                    "log_market_value": float(log_mv),
                    "competition_id": league,
                    "club_id": 100 + (player_id % 10),
                }
            )
            player_id += 1
    return pd.DataFrame(rows)
