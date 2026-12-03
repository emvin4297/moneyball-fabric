import json
from pathlib import Path

import pandas as pd

from moneyball_fabric.config import SHOWCASE_REPORT_PAGES, THEME_REQUIRED_HEX
from moneyball_fabric.dax import ALL_MEASURES, CORE_MEASURES, SPRINT_MEASURES
from moneyball_fabric.report import (
    apply_dark_first_theme,
    attach_theme_to_reportjson,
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


def test_attach_theme_to_reportjson_sets_custom_theme():
    report = build_showcase_report()
    theme, _ = load_dark_first_theme(REPO)
    stamped = attach_theme_to_reportjson(report, theme)
    cfg = json.loads(stamped["config"])
    assert cfg["themeCollection"]["customTheme"]["name"] == "emil-dark-first-theme.json"
    blob = json.dumps(stamped)
    assert "RegisteredResources" in blob
    assert "RegisteredResources/RegisteredResources" not in blob
    items = []
    for package in stamped["resourcePackages"]:
        resource = package["resourcePackage"]
        if resource["name"] == "RegisteredResources":
            items = resource["items"]
    assert items
    assert items[0]["path"] == "emil-dark-first-theme.json"
    assert items[0]["name"] == "emil-dark-first-theme.json"
    assert "#112A46" in json.dumps(theme)


def test_attach_theme_rewrites_doubled_registered_resources_path():
    report = build_showcase_report()
    report["resourcePackages"].append(
        {
            "resourcePackage": {
                "disabled": False,
                "items": [
                    {
                        "name": "emil-dark-first-theme.json",
                        "path": "RegisteredResources/emil-dark-first-theme.json",
                        "type": 201,
                    }
                ],
                "name": "RegisteredResources",
                "type": 1,
            }
        }
    )
    theme, _ = load_dark_first_theme(REPO)
    stamped = attach_theme_to_reportjson(report, theme)
    blob = json.dumps(stamped)
    assert "RegisteredResources/RegisteredResources" not in blob
    resource = next(
        pkg["resourcePackage"]
        for pkg in stamped["resourcePackages"]
        if pkg["resourcePackage"]["name"] == "RegisteredResources"
    )
    assert {item["path"] for item in resource["items"]} == {"emil-dark-first-theme.json"}


def test_apply_dark_first_theme_without_apply_report_theme_uses_definition():
    calls = []

    class Report:
        def __init__(self):
            self.parts = [
                {
                    "path": "report.json",
                    "payload": "e30=",
                    "payloadType": "InlineBase64",
                }
            ]

        def get_report_definition(self, **kwargs):
            calls.append(("get", kwargs))
            return {"definition": {"parts": list(self.parts)}}

        def update_report_definition(self, **kwargs):
            calls.append(("update", kwargs))
            self.parts = list(kwargs["definition"]["parts"])
            return True

    theme, path = load_dark_first_theme(REPO)
    out = apply_dark_first_theme(
        Report(),
        report="Moneyball Fair Value Showcase",
        workspace="ws",
        theme=theme,
        theme_path=path,
        report_json=build_showcase_report(),
        dataset="Moneyball Fair Value",
    )
    assert out["theme_applied"] is True
    assert out["theme_method"] == "report_definition"
    update_kwargs = next(kwargs for name, kwargs in calls if name == "update")
    parts = update_kwargs["definition"]["parts"]
    paths = {part["path"] for part in parts}
    assert "StaticResources/RegisteredResources/emil-dark-first-theme.json" in paths
    assert not any("RegisteredResources/RegisteredResources" in item for item in paths)


def test_apply_dark_first_theme_uses_fabric_rest_definition():
    theme, path = load_dark_first_theme(REPO)
    store = {
        "parts": [
            {
                "path": "report.json",
                "payload": "e30=",
                "payloadType": "InlineBase64",
            }
        ]
    }

    class Response:
        def __init__(self, payload, status_code=200):
            self._payload = payload
            self.status_code = status_code
            self.ok = status_code < 400

        def json(self):
            return self._payload

    class Fabric:
        class FabricRestClient:
            def post(self, url, json=None, lro_wait=False):
                if "getDefinition" in url:
                    return Response({"definition": {"parts": list(store["parts"])}})
                if "updateDefinition" in url:
                    store["parts"] = list(json["definition"]["parts"])
                    return Response({})
                raise AssertionError(url)

        def resolve_workspace_id(self, workspace):
            return "ws-id"

        def list_reports(self, workspace=None):
            return pd.DataFrame(
                [
                    {
                        "Name": "Moneyball Fair Value Showcase",
                        "Id": "3b8cd181-2e04-4451-b842-ce105b73cb06",
                    }
                ]
            )

    out = apply_dark_first_theme(
        type("Report", (), {})(),
        report="Moneyball Fair Value Showcase",
        workspace="ws",
        theme=theme,
        theme_path=path,
        report_json=build_showcase_report(),
        dataset="Moneyball Fair Value",
        fabric=Fabric(),
    )
    assert out["theme_applied"] is True
    assert out["theme_method"] == "report_definition"
    paths = {part["path"] for part in store["parts"]}
    assert "StaticResources/RegisteredResources/emil-dark-first-theme.json" in paths
    assert "report.json" in paths
    assert not any("RegisteredResources/RegisteredResources" in item for item in paths)


def test_apply_dark_first_theme_does_not_trust_reportjson_without_theme_part():
    class Report:
        def update_report_from_reportjson(self, **kwargs):
            return True

        def create_report_from_reportjson(self, **kwargs):
            return True

    theme, path = load_dark_first_theme(REPO)
    out = apply_dark_first_theme(
        Report(),
        report="r",
        workspace="ws",
        theme=theme,
        theme_path=path,
        report_json=build_showcase_report(),
        dataset="ds",
    )
    assert out["theme_applied"] is False


def test_age_curve_and_roi_visuals_use_related_fact_columns():
    blob = json.dumps(build_showcase_report())
    assert "fact_age_curve_point.predicted_mv_eur" in blob
    assert "fact_age_curve_point.Age-Adjusted Fair Value" not in blob
    assert "fact_transfers_roi.roi_12m_pct" in blob
    assert "dim_league_tier.league_name" in blob
    assert "fact_player_similarity.similar_name" in blob
    assert "fact_player_similarity.target_name" in blob


def test_page6_replacement_table_binds_name_columns_not_lookupvalue_measures():
    report = build_showcase_report()
    table = None
    for section in report["sections"]:
        for visual in section["visualContainers"]:
            cfg = json.loads(visual["config"])
            sv = cfg["singleVisual"]
            title = json.dumps(sv.get("vcObjects") or {})
            if sv.get("visualType") == "tableEx" and "Replacement finder" in title:
                table = sv
                break
    assert table is not None
    refs = [item["queryRef"] for item in table["projections"]["Values"]]
    assert "fact_player_similarity.similar_name" in refs
    assert "fact_player_similarity.target_name" in refs
    assert "fact_player_fair_value.Replacement Name" not in refs
    assert "fact_player_fair_value.Target Name" not in refs
    blob = json.dumps(table)
    assert "LOOKUPVALUE" not in blob
    assert "Replacement Name" not in blob
    assert "Target Name" not in blob


def test_report_json_stamps_dark_first_on_sections_and_visuals():
    report = build_showcase_report()
    for section in report["sections"]:
        assert section["config"] != "{}"
        cfg = json.loads(section["config"])
        assert cfg
        blob = json.dumps(cfg)
        assert "#112A46" in blob
        assert "#0C1D31" in blob
        assert "0D" in blob
    for section in report["sections"]:
        for visual in section["visualContainers"]:
            cfg = json.loads(visual["config"])
            sv = cfg["singleVisual"]
            assert sv.get("objects")
            assert sv.get("vcObjects")
            blob = json.dumps(sv)
            assert "#0C1D31" in blob
            assert "#F4F4F6" in blob or "#FFFFFF" in blob or "#9FB1C6" in blob


def test_bar_line_column_y_uses_sum_aggregation():
    report = build_showcase_report()
    found_age = found_roi = False
    for section in report["sections"]:
        for visual in section["visualContainers"]:
            cfg = json.loads(visual["config"])
            sv = cfg["singleVisual"]
            title = json.dumps(sv.get("vcObjects") or {})
            selects = (sv.get("prototypeQuery") or {}).get("Select") or []
            if sv.get("visualType") == "lineChart" and "Position age curves" in title:
                y_sel = next(item for item in selects if "predicted_mv_eur" in json.dumps(item))
                assert y_sel["Aggregation"]["Function"] == 0
                age_sel = next(
                    item
                    for item in selects
                    if item.get("Column", {}).get("Property") == "age"
                )
                assert "Aggregation" not in age_sel
                found_age = True
            if sv.get("visualType") == "clusteredBarChart" and "Transfer ROI by league" in title:
                y_sel = next(item for item in selects if "roi_12m_pct" in json.dumps(item))
                assert y_sel["Aggregation"]["Function"] == 0
                found_roi = True
    assert found_age and found_roi


def test_apply_dark_first_theme_false_when_no_theme_apis():
    class Report:
        pass

    theme, path = load_dark_first_theme(REPO)
    out = apply_dark_first_theme(
        Report(),
        report="r",
        workspace="ws",
        theme=theme,
        theme_path=path,
    )
    assert out["theme_applied"] is False
    assert "apply_report_theme is not available" in out["theme_notes"]
    assert any("not applied" in note.lower() for note in out["theme_notes"])


def test_dax_measure_contract():
    names = [m[0] for m in ALL_MEASURES]
    for required in (
        "YoY Valuation Growth",
        "Transfer ROI %",
        "Undervaluation Index",
        "Age-Adjusted Fair Value",
        "Dynamic Top-N Rank",
        "Peer Similarity Score",
        "Replacement Name",
        "Target Name",
    ):
        assert required in names
    assert len(CORE_MEASURES) == 13
    assert len(SPRINT_MEASURES) == 14
    text = (REPO / "powerbi" / "semantic_model" / "definition" / "tables" / "_Measures.tmdl").read_text()
    for name in names:
        assert f"measure '{name}'" in text
    assert '"lightgbm"' in text
    assert '"xgboost"' in text
    assert '"catboost"' in text
