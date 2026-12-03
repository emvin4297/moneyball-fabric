"""Lakehouse clone freshness. Notebook bootstrap cells embed BUILD_ID literally.

Bump BUILD_ID whenever src/moneyball_fabric gains or changes modules that Fabric
notebooks import. The live lakehouse copy is re-downloaded from main.zip when
this ID differs or a required module file is missing.
"""

from __future__ import annotations

from pathlib import Path

BUILD_ID = "0.2.10-20261203-theme-visuals"

REQUIRED_MODULE_FILES: tuple[str, ...] = (
    "_build.py",
    "lakehouse.py",
    "extended.py",
    "similarity.py",
    "advanced_ml.py",
    "dq.py",
    "dax.py",
    "report.py",
    "semantic.py",
    "age_curve.py",
    "roi.py",
    "career.py",
    "history.py",
    "leagues.py",
    "metrics.py",
)


def read_build_id(pkg: Path) -> str | None:
    path = pkg / "_build.py"
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if stripped.startswith("BUILD_ID"):
            _, _, raw = stripped.partition("=")
            return raw.strip().strip("\"'")
    return None


def missing_modules(
    pkg: Path, required: tuple[str, ...] = REQUIRED_MODULE_FILES
) -> list[str]:
    if not pkg.exists():
        return list(required)
    return [name for name in required if not (pkg / name).exists()]


def package_is_stale(
    pkg: Path,
    expected_build_id: str = BUILD_ID,
    required: tuple[str, ...] = REQUIRED_MODULE_FILES,
) -> bool:
    if not pkg.exists():
        return True
    if read_build_id(pkg) != expected_build_id:
        return True
    return bool(missing_modules(pkg, required))
