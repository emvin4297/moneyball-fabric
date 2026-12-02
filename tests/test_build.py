from pathlib import Path

from moneyball_fabric._build import (
    BUILD_ID,
    REQUIRED_MODULE_FILES,
    missing_modules,
    package_is_stale,
    read_build_id,
)


def test_current_package_is_not_stale():
    pkg = Path(__file__).resolve().parents[1] / "src" / "moneyball_fabric"
    assert read_build_id(pkg) == BUILD_ID
    assert missing_modules(pkg) == []
    assert package_is_stale(pkg) is False


def test_missing_build_id_or_module_is_stale(tmp_path: Path):
    pkg = tmp_path / "moneyball_fabric"
    pkg.mkdir()
    (pkg / "lakehouse.py").write_text("def read_spark_table_as_pandas():\n    return None\n")
    assert package_is_stale(pkg) is True
    (pkg / "_build.py").write_text('BUILD_ID = "old-id"\n')
    assert read_build_id(pkg) == "old-id"
    assert package_is_stale(pkg) is True
    (pkg / "_build.py").write_text(f'BUILD_ID = "{BUILD_ID}"\n')
    assert package_is_stale(pkg) is True
    for name in REQUIRED_MODULE_FILES:
        target = pkg / name
        if not target.exists():
            target.write_text("# stub\n")
    assert missing_modules(pkg) == []
    assert package_is_stale(pkg) is False
    (pkg / "extended.py").unlink()
    assert "extended.py" in missing_modules(pkg)
    assert package_is_stale(pkg) is True
