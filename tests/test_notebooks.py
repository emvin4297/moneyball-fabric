import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NOTEBOOKS = [
    "01_bronze_ingest.ipynb",
    "02_silver_transform.ipynb",
    "03_gold_star_schema.ipynb",
    "04_ml_fair_value_models.ipynb",
    "05_sempy_labs_governance.ipynb",
    "06_extended_data.ipynb",
    "07_advanced_ml.ipynb",
    "08_data_quality.ipynb",
    "09_semantic_model_expansion.ipynb",
]


def test_all_notebooks_are_valid_nbformat_v4():
    for name in NOTEBOOKS:
        path = REPO / "notebooks" / name
        assert path.exists(), f"Missing notebook {name}"
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["nbformat"] == 4
        assert "cells" in payload and isinstance(payload["cells"], list)
        assert payload["cells"], f"{name} has no cells"
        for index, cell in enumerate(payload["cells"]):
            assert cell["cell_type"] in {"markdown", "code", "raw"}
            assert "source" in cell
            source = cell["source"]
            assert isinstance(source, (list, str)), f"{name} cell {index} source must be str or list"
            if isinstance(source, list):
                assert all(isinstance(line, str) for line in source)


def _notebook_code(name: str) -> str:
    path = REPO / "notebooks" / name
    payload = json.loads(path.read_text(encoding="utf-8"))
    return "\n".join(
        "".join(cell["source"]) if isinstance(cell["source"], list) else cell["source"]
        for cell in payload["cells"]
        if cell["cell_type"] == "code"
    )


def test_notebooks_import_package_and_stay_orchestration():
    for name in NOTEBOOKS:
        code = _notebook_code(name)
        assert "moneyball_fabric" in code, f"{name} should import moneyball_fabric"


def test_bronze_notebook_uses_relative_onelake_spark_path():
    code = _notebook_code("01_bronze_ingest.ipynb")
    assert (
        'spark_path = dest.as_posix().removeprefix("/lakehouse/default/") if is_fabric() else dest.as_posix()'
        in code
    )


def test_bronze_notebook_bootstraps_repo_into_lakehouse_files():
    from moneyball_fabric._build import BUILD_ID, REQUIRED_MODULE_FILES

    code = _notebook_code("01_bronze_ingest.ipynb")
    assert 'Path("/lakehouse/default/Files")' in code
    assert '_dest / "src" / "moneyball_fabric"' in code
    assert "https://github.com/emvin4297/moneyball-fabric/archive/refs/heads/main.zip" in code
    assert "extractall" in code
    assert "((not _pkg.exists()) or _stale)" in code
    assert f'_EXPECTED_BUILD_ID = "{BUILD_ID}"' in code or f"_EXPECTED_BUILD_ID = '{BUILD_ID}'" in code
    assert "_read_build_id" in code
    for name in REQUIRED_MODULE_FILES:
        assert repr(name) in code, name


def test_bronze_notebook_casts_void_columns_before_delta_write():
    code = _notebook_code("01_bronze_ingest.ipynb")
    assert "cast_spark_nulltypes_to_string" in code


def test_ml_notebook_installs_shap_immediately_after_title():
    path = REPO / "notebooks" / "04_ml_fair_value_models.ipynb"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["cells"][0]["cell_type"] == "markdown"
    pip_src = "".join(payload["cells"][1]["source"]).strip()
    assert pip_src == "%pip install -q shap"


def test_governance_notebook_targets_live_fabric_workspace():
    code = _notebook_code("05_sempy_labs_governance.ipynb")
    assert "Moneyball-Fabric-Showcase" in code
    assert "lh_moneyball" in code
    assert "Moneyball Fair Value" in code
    assert "Moneyball Fair Value Showcase" in code
    assert "Players Evaluated" in code
    assert "is_latest_snapshot" in code
    assert "International Caps" in code
    assert "Minutes Played (Prev. Season)" in code
    assert "run_model_bpa" in code
    assert "check_fallback_reason" in code
    assert "❌" in code and "🔴" in code
    assert "⚠" in code and "🟡" in code
    assert "ℹ" in code and "🔵" in code
    assert "BPA_BASELINE_WARNINGS = 179" in code


def test_docs_assets_contain_live_report_screenshots():
    assets = REPO / "docs" / "assets"
    for name in (
        "report-p1-executive-overview.png",
        "report-p2-undervalued-scouting.png",
        "report-p3-model-explainability.png",
        "report-p4-club-transfer-efficiency.png",
        "direct-lake-star-schema.png",
    ):
        path = assets / name
        assert path.exists(), f"missing {name}"
        assert path.stat().st_size > 10_000, f"{name} looks empty"


def test_spark_notebooks_use_nulltype_safe_pandas_reader():
    for name in (
        "02_silver_transform.ipynb",
        "03_gold_star_schema.ipynb",
        "04_ml_fair_value_models.ipynb",
        "06_extended_data.ipynb",
        "07_advanced_ml.ipynb",
        "08_data_quality.ipynb",
    ):
        code = _notebook_code(name)
        assert "read_spark_table_as_pandas" in code, name
        assert ".toPandas()" not in code, name
        assert "spark.table(" not in code, name
        assert "((not _pkg.exists()) or _stale)" in code, name
        assert "_EXPECTED_BUILD_ID" in code, name


def test_every_notebook_prints_sprint_metrics_json():
    for index, name in enumerate(NOTEBOOKS, start=1):
        code = _notebook_code(name)
        token = f"SPRINT_METRICS_{index:02d}"
        assert token in code, f"{name} missing {token}"
        assert "gold_sprint_metrics" in code, name


def test_every_notebook_bootstraps_on_build_id_mismatch():
    from moneyball_fabric._build import BUILD_ID, REQUIRED_MODULE_FILES

    for name in NOTEBOOKS:
        code = _notebook_code(name)
        assert (
            f'_EXPECTED_BUILD_ID = "{BUILD_ID}"' in code
            or f"_EXPECTED_BUILD_ID = '{BUILD_ID}'" in code
        ), name
        assert "((not _pkg.exists()) or _stale)" in code, name
        assert "_found_id != _EXPECTED_BUILD_ID" in code, name
        for module in REQUIRED_MODULE_FILES:
            assert repr(module) in code, f"{name} missing required {module}"


def test_extended_and_ml_notebooks_cover_sprint_scope():
    code06 = _notebook_code("06_extended_data.ipynb")
    assert "ANALYTICAL_COMPETITION_IDS" in code06
    assert "fact_transfers_roi" in code06
    assert "dim_age_curve" in code06
    assert "EXTENDED_BRONZE_TABLES" in code06
    assert "land_bronze_from_r2" in code06
    assert "ingest_table" in code06
    assert "club_games" in code06
    code07 = _notebook_code("07_advanced_ml.ipynb")
    assert "%pip install -q xgboost catboost shap" in code07
    assert "fact_player_similarity" in code07
    assert "gold_model_diagnostics" in code07
    assert "fact_model_diagnostics" in code07
    assert "model_version=MODEL_VERSION" in code07
    assert "attach_paid_transfer_diagnostics" in code07
    assert "align_frame_to_existing_table" in code07
    assert "paid_transfer_mae_eur" in code07 or "FACT_MODEL_DIAGNOSTICS_COLUMNS" in code07
    code09 = _notebook_code("09_semantic_model_expansion.ipynb")
    assert "Metric Switcher" in code09
    assert "build_showcase_report" in code09
    assert "upsert_calculation_group" in code09
    assert "reconcile_delta_to_tom" in code09
    assert "DELTA RECONCILE" in code09
    assert "reframe_unframed_entity_tables" in code09
    assert "REFRAME BEFORE REFRESH" in code09
    assert "ensure_tom_columns_from_delta" in code09
    assert "TOM COLUMNS FROM DELTA" in code09
    assert "ensure_age_adjusted_fair_value_column" in code09
    assert "AGE ADJUSTED COLUMN" in code09
    assert "ensure_similarity_names_from_players" in code09
    assert "SIMILARITY NAMES" in code09
    assert "load_dark_first_theme" in code09
    assert "apply_dark_first_theme" in code09
    assert "attach_theme_to_reportjson" in code09
    assert "upsert_measures" in code09
    assert "all_measures" in code09 or "upsert_measures" in code09
    assert "wait_for_model_refresh" in code09
    assert "harden_model" in code09
    assert "measure_vertipaq_size" in code09
    assert "run_bpa_counts" in code09
    assert "bpa_warnings_before" in code09
    assert "RELATIONSHIPS ADDED" in code09
    assert "SPRINT_METRICS_09" in code09
    assert "REQUIRED_DIRECT_LAKE_TABLES" in code09
    assert "raise RuntimeError" in code09 or "raise" in code09
    assert "CELL5 CORE ERROR" in code09
    assert "REPORT PAGES" in code09
