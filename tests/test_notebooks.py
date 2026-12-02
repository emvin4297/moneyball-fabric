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


def test_notebooks_import_package_and_stay_orchestration():
    for name in NOTEBOOKS:
        path = REPO / "notebooks" / name
        payload = json.loads(path.read_text(encoding="utf-8"))
        code = "\n".join(
            "".join(cell["source"]) if isinstance(cell["source"], list) else cell["source"]
            for cell in payload["cells"]
            if cell["cell_type"] == "code"
        )
        assert "moneyball_fabric" in code, f"{name} should import moneyball_fabric"
