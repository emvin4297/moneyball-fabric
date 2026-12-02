"""Fabric vs local runtime helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from moneyball_fabric.config import LAKEHOUSE_DEFAULT_ABFS, LANDING_SUBDIR


def is_fabric() -> bool:
    """Return True when running attached to a Fabric Lakehouse."""
    return Path(LAKEHOUSE_DEFAULT_ABFS).exists()


def get_spark() -> Any | None:
    """Return the active SparkSession if one exists. Never creates a local cluster."""
    try:
        from pyspark.sql import SparkSession
    except ImportError:
        return None
    try:
        return SparkSession.getActiveSession()
    except Exception:
        return None


def landing_dir(local_root: Path | None = None) -> Path:
    if is_fabric():
        return Path(LAKEHOUSE_DEFAULT_ABFS) / LANDING_SUBDIR
    root = local_root or Path.cwd()
    return root / "data" / "landing"


def ensure_src_on_path(repo_root: Path) -> None:
    """Allow `import moneyball_fabric` from a cloned repo (Fabric Files or local)."""
    import sys

    src = repo_root / "src"
    if src.exists() and str(src) not in sys.path:
        sys.path.insert(0, str(src))
