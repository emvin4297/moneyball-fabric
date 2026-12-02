import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NOTEBOOKS = [
    "01_bronze_ingest.ipynb",
    "02_silver_transform.ipynb",
    "03_gold_star_schema.ipynb",
    "04_ml_fair_value_models.ipynb",
    "05_sempy_labs_governance.ipynb",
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
    code = _notebook_code("01_bronze_ingest.ipynb")
    assert 'Path("/lakehouse/default/Files")' in code
    assert '_dest / "src" / "moneyball_fabric"' in code
    assert "https://github.com/emvin4297/moneyball-fabric/archive/refs/heads/main.zip" in code
    assert "extractall" in code
    assert "read_spark_table_as_pandas" in code
    assert "((not _pkg.exists()) or _stale)" in code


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
    ):
        code = _notebook_code(name)
        assert "read_spark_table_as_pandas" in code, name
        assert ".toPandas()" not in code, name
        assert "spark.table(" not in code, name
        assert "((not _pkg.exists()) or _stale)" in code, name
