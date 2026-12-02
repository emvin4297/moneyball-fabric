"""Docs and generated assets that must stay in lock-step with the sprint."""

import json
from pathlib import Path

from moneyball_fabric.config import SHOWCASE_REPORT_PAGES, THEME_REQUIRED_HEX

REPO = Path(__file__).resolve().parents[1]


def test_local_sprint_metrics_json_is_a_real_cc0_run():
    payload = json.loads((REPO / "docs" / "local_sprint_metrics.json").read_text(encoding="utf-8"))
    assert payload["computed_locally_from"].startswith("CC0")
    assert payload["second_source"] == "none_cc0_transfermarkt_only"
    assert payload["second_tier_competition_ids_present"] == []
    assert payload["bronze_row_counts"]["competitions"] == 65
    assert payload["bronze_row_counts"]["player_valuations"] == 656301
    assert payload["silver_analytical_row_counts"]["silver_competitions"] == 21
    assert payload["gold_extended_row_counts"]["dim_league_tier"] == 21
    assert payload["dq_n_checks"] == 22
    assert payload["dq_n_failed"] == 1
    assert payload["best_test_model"] == "lightgbm"
    assert payload["similarity_rows"] == 5369
    assert {r["model_name"] for r in payload["model_comparison"]} == {"lightgbm", "xgboost", "catboost"}


def test_showcase_has_eight_named_pages():
    assert len(SHOWCASE_REPORT_PAGES) == 8
    assert SHOWCASE_REPORT_PAGES[4] == "Valuation Trajectory & Age Curves"
    assert SHOWCASE_REPORT_PAGES[5] == "Replacement Finder & Player Similarity"
    assert SHOWCASE_REPORT_PAGES[6] == "Transfer Market ROI & League Arbitrage"
    assert SHOWCASE_REPORT_PAGES[7] == "Model Diagnostics & Governance"


def test_generated_dark_first_graphics_exist():
    assets = REPO / "docs" / "assets"
    for name in (
        "architecture.png",
        "architecture.svg",
        "age-curves.png",
        "age-curves.svg",
        "model-comparison.png",
        "league-arbitrage.png",
        "pred-vs-actual.png",
        "pred-vs-actual-labelled.png",
        "shap-importance.png",
        "shap-beeswarm.png",
        "governance-bpa-vertipaq.png",
    ):
        path = assets / name
        assert path.exists(), f"missing {name}"
        assert path.stat().st_size > 2_000, f"{name} looks empty"


def test_fabric_icons_are_vendor_attributed():
    source = (REPO / "docs" / "assets" / "fabric-icons" / "SOURCE.txt").read_text(encoding="utf-8")
    assert "@fabric-msft/svg-icons" in source
    for name in ("Lakehouse20Item.svg", "Notebook20Item.svg", "SemanticModel20Item.svg", "Report20Item.svg"):
        path = REPO / "docs" / "assets" / "fabric-icons" / name
        assert path.exists(), name
        assert "<svg" in path.read_text(encoding="utf-8")


def test_readme_and_docs_mark_live_fabric_placeholders():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "<!-- LIVE_FABRIC:" in readme
    assert "01_bronze_ingest" in readme and "09_semantic_model_expansion" in readme
    for color in THEME_REQUIRED_HEX:
        assert color.lower() in readme.lower() or color in (REPO / "powerbi" / "theme" / "emil-dark-first-theme.json").read_text()
    data_sources = (REPO / "docs" / "data_sources.md").read_text(encoding="utf-8")
    assert "none_cc0_transfermarkt_only" in data_sources or "no second source" in data_sources.lower()
    assert "L2" in data_sources
    blueprint = (REPO / "powerbi" / "report_blueprint.md").read_text(encoding="utf-8")
    assert "Page 8" in blueprint
    assert "Replacement Finder" in blueprint
    assert "Metric Switcher" in blueprint
