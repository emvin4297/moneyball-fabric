import json
from pathlib import Path

from moneyball_fabric.config import SHOWCASE_REPORT_PAGES, THEME_REQUIRED_HEX
from moneyball_fabric.dax import ALL_MEASURES, CORE_MEASURES, SPRINT_MEASURES
from moneyball_fabric.report import (
    apply_dark_first_theme,
    build_showcase_report,
    dark_first_theme,
    load_dark_first_theme,
    validate_report_json,
)

REPO = Path(__file__).resolve().parents[1]


def test_report_json_has_eight_named_pages_and_valid_visuals():
    report = build_showcase_report()
    validate_report_json(report)
    assert [s["displayName"] for s in report["sections"]] == list(SHOWCASE_REPORT_PAGES)
    allowed = {"card", "tableEx", "clusteredBarChart", "lineChart", "scatterChart", "slicer"}
    types = set()
    for section in report["sections"]:
        assert section["width"] == 1280
        assert section["height"] == 720
        assert section["visualContainers"]
        for visual in section["visualContainers"]:
            cfg = json.loads(visual["config"])
            json.loads(visual["filters"])
            types.add(cfg["singleVisual"]["visualType"])
    assert types <= allowed
    assert "card" in types and "tableEx" in types and "slicer" in types
    blob = json.dumps(report)
    assert "fact_player_fair_value.Market Value EUR" in blob
    assert "_Measures.Market Value EUR" not in blob


def test_theme_json_contains_required_colors():
    theme_path = REPO / "powerbi" / "theme" / "emil-dark-first-theme.json"
    payload = json.loads(theme_path.read_text(encoding="utf-8"))
    blob = json.dumps(payload)
    for color in THEME_REQUIRED_HEX:
        assert color in blob, color
    generated = json.dumps(dark_first_theme())
    for color in ("#112A46", "#008080", "#FF6F59", "#FFC857", "#0C1D31"):
        assert color in generated
    loaded, path = load_dark_first_theme(REPO)
    assert path == theme_path
    assert loaded["name"] == "Emil Dark First"
    assert loaded["background"] == "#112A46"


def test_apply_dark_first_theme_tries_file_path_then_json():
    calls = []

    class Report:
        def apply_report_theme(self, **kwargs):
            calls.append(kwargs)
            if "theme_file_path" not in kwargs:
                raise TypeError("unexpected")
            return True

    theme, path = load_dark_first_theme(REPO)
    out = apply_dark_first_theme(
        Report(),
        report="Moneyball Fair Value Showcase",
        workspace="ws",
        theme=theme,
        theme_path=path,
    )
    assert out["theme_applied"] is True
    assert calls and "theme_file_path" in calls[0]


def test_dax_measure_contract():
    names = [m[0] for m in ALL_MEASURES]
    for required in (
        "YoY Valuation Growth",
        "Transfer ROI %",
        "Undervaluation Index",
        "Age-Adjusted Fair Value",
        "Dynamic Top-N Rank",
        "Peer Similarity Score",
    ):
        assert required in names
    assert len(CORE_MEASURES) == 13
    assert len(SPRINT_MEASURES) == 12
    text = (REPO / "powerbi" / "semantic_model" / "definition" / "tables" / "_Measures.tmdl").read_text()
    for name in names:
        assert f"measure '{name}'" in text
    assert '"lightgbm"' in text
    assert '"xgboost"' in text
    assert '"catboost"' in text
