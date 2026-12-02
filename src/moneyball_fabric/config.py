"""Shared constants for the Moneyball in Fabric pipeline.

Metrics, coefficients, and model scores are never hard-coded here. They are
produced at runtime by the notebooks and the modeling modules.
"""

from __future__ import annotations

from datetime import date

# ---------------------------------------------------------------------------
# Open data (single source, no login)
# ---------------------------------------------------------------------------
R2_BASE_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/"
DATASET_REPO = "https://github.com/dcaribou/transfermarkt-datasets"
DATASET_LICENSE = "CC0-1.0"
HTTP_USER_AGENT = (
    "moneyball-fabric/0.1 "
    "(Microsoft Fabric showcase; +https://github.com/emvin4297/moneyball-fabric)"
)

BRONZE_TABLES: tuple[str, ...] = (
    "competitions",
    "clubs",
    "players",
    "player_valuations",
    "transfers",
    "appearances",
    "games",
    "club_games",
    "game_events",
    "game_lineups",
    "countries",
    "national_teams",
)

# ---------------------------------------------------------------------------
# Upstream snapshot cut-off (summer 2026 freeze)
# Documented by dcaribou/transfermarkt-datasets. Do not treat later dates in
# transfers as complete observations of the 2026 summer window.
# ---------------------------------------------------------------------------
SNAPSHOT_CUTOFF = {
    "games_date_max": date(2026, 7, 6),
    "appearances_date_max": date(2026, 6, 28),
    "player_valuations_date_max": date(2026, 6, 12),
    "players_last_season_max": 2025,
    "label": "summer-2026-freeze",
}
SNAPSHOT_CUTOFF_DATE = date(2026, 7, 6)
SUMMER_2026_WINDOW_START = date(2026, 6, 1)
SUMMER_2026_WINDOW_END = date(2026, 8, 31)

# ---------------------------------------------------------------------------
# Analytical scope — Top-5 European domestic first-tier leagues
# Bronze keeps the full extract; Silver/Gold apply this filter.
# ---------------------------------------------------------------------------
TOP5_COMPETITION_IDS: tuple[str, ...] = ("L1", "GB1", "ES1", "IT1", "FR1")
TOP5_LEAGUES: dict[str, str] = {
    "L1": "Bundesliga",
    "GB1": "Premier League",
    "ES1": "LaLiga",
    "IT1": "Serie A",
    "FR1": "Ligue 1",
}

# ---------------------------------------------------------------------------
# Temporal ML split (season = European season start year, July–June)
# Train  <= 2023/24 (season <= 2023)
# Valid   = 2024/25 (season == 2024)
# Test    = 2025/26 (season == 2025)
# ---------------------------------------------------------------------------
TRAIN_SEASON_MAX = 2023
VALID_SEASON = 2024
TEST_SEASON = 2025
SEASON_MONTH_START = 7  # July

OLS_REFERENCE_LEAGUE = "GB1"
OLS_REFERENCE_POSITION = "Midfield"

LAG_FEATURE_COLUMNS: tuple[str, ...] = (
    "minutes_lag",
    "goals_per90_lag",
    "assists_per90_lag",
    "appearance_share_lag",
)

NUMERIC_FEATURE_COLUMNS: tuple[str, ...] = (
    "age",
    "age_sq",
    *LAG_FEATURE_COLUMNS,
    "international_caps",
    "international_goals",
)

INTERACTION_FEATURE_COLUMNS: tuple[str, ...] = (
    "age_x_goals_per90_lag",
    "age_x_minutes_lag",
    "appearance_share_x_goals_per90_lag",
)

MODEL_TARGET_COL = "market_value_in_eur"
MODEL_LOG_TARGET_COL = "log_market_value"

# Personal Brand Kit (Power BI theme, SVG, HTML)
BRAND = {
    "background": "#112A46",
    "surface_0": "#0C1D31",
    "surface_1": "#1B3A5C",
    "surface_2": "#2E5078",
    "muted": "#9FB1C6",
    "teal": "#008080",
    "coral": "#FF6F59",
    "gold": "#FFC857",
    "text": "#F4F4F6",
    "white": "#FFFFFF",
    "font_headline": "Space Grotesk",
    "font_headline_alt": "Plus Jakarta Sans",
    "font_body": "Inter",
    "font_code": "JetBrains Mono",
}

LAKEHOUSE_DEFAULT_ABFS = "/lakehouse/default"
LANDING_SUBDIR = "Files/landing/transfermarkt"
REPO_FILES_SUBDIR = "Files/moneyball-fabric"
