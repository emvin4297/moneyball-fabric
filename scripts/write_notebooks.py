"""Generate valid Fabric-ready notebooks (nbformat 4 JSON)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = ROOT / "notebooks"

KERNEL = {
    "kernelspec": {
        "display_name": "Synapse PySpark",
        "language": "python",
        "name": "synapse_pyspark",
    },
    "language_info": {"name": "python"},
}


def src(text: str) -> list[str]:
    if not text.endswith("\n"):
        text += "\n"
    return [line + "\n" for line in text.split("\n")[:-1]] + (
        [text.split("\n")[-1] + "\n"] if text.split("\n")[-1] == "" else []
    )
    # simpler:
    # keep Jupyter list-of-lines convention


def lines(text: str) -> list[str]:
    text = text.strip("\n") + "\n"
    parts = text.splitlines(keepends=True)
    return parts


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": lines(text)}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": lines(text),
    }


def notebook(cells: list[dict]) -> dict:
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": KERNEL, "cells": cells}


def write(name: str, cells: list[dict]) -> None:
    path = NOTEBOOK_DIR / name
    path.write_text(json.dumps(notebook(cells), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path}")


BOOTSTRAP_CODE = """from pathlib import Path
import io
import shutil
import zipfile
import urllib.request

_files = Path("/lakehouse/default/Files")
_dest = _files / "moneyball-fabric"
_pkg = _dest / "src" / "moneyball_fabric"
_lakehouse_py = _pkg / "lakehouse.py"
_marker = "read_spark_table_as_pandas"
_stale = _lakehouse_py.exists() and _marker not in _lakehouse_py.read_text(encoding="utf-8", errors="ignore")
if _files.exists() and ((not _pkg.exists()) or _stale):
    url = "https://github.com/emvin4297/moneyball-fabric/archive/refs/heads/main.zip"
    print(f"Bootstrapping {_dest} from {url} (stale={_stale})")
    extracted = _files / "moneyball-fabric-main"
    if extracted.exists():
        shutil.rmtree(extracted)
    with urllib.request.urlopen(url) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    archive.extractall(_files)
    if extracted.exists():
        if _dest.exists():
            shutil.rmtree(_dest)
        extracted.rename(_dest)
    print(f"bootstrap complete: {_pkg.exists()}")
"""


NB01 = [
    md(
        """# 01 — Bronze ingest

Download the public [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) snapshot from Cloudflare R2 (**no authentication**), persist raw Delta tables `bronze_*`, and log ingest metadata (`source_url`, `etag`, `last_modified`, `row_count`, `snapshot_cutoff`).

Bronze keeps the **full** extract. Top-5 league filters are applied in Silver/Gold only.

**Snapshot cut-off (upstream freeze):** `games.date` ≤ 2026-07-06, `player_valuations.date` ≤ 2026-06-12, `players.last_season` max 2025. The 2026 summer transfer window is incomplete."""
    ),
    md("## Runtime setup"),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import sys

def _repo_root() -> Path:
    lakehouse_clone = Path("/lakehouse/default/Files/moneyball-fabric")
    if lakehouse_clone.exists():
        return lakehouse_clone
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "src" / "moneyball_fabric").exists():
            return candidate
    return cwd

REPO_ROOT = _repo_root()
sys.path.insert(0, str(REPO_ROOT / "src"))

from moneyball_fabric.config import BRONZE_TABLES, R2_BASE_URL, SNAPSHOT_CUTOFF
from moneyball_fabric.ingest import stage_table, table_url
from moneyball_fabric.lakehouse import cast_spark_nulltypes_to_string, write_delta_table
from moneyball_fabric.runtime import get_spark, is_fabric, landing_dir

spark = get_spark()
try:
    spark  # noqa: B018  # Fabric notebooks inject `spark`
except NameError:
    spark = get_spark()

LANDING = landing_dir(REPO_ROOT)
LANDING.mkdir(parents=True, exist_ok=True)
print(f"repo={REPO_ROOT}")
print(f"landing={LANDING}")
print(f"fabric={is_fabric()} spark={spark is not None}")
print(f"R2={R2_BASE_URL}")
print(f"snapshot_cutoff={SNAPSHOT_CUTOFF}")"""
    ),
    md("## Stage `.csv.gz` files and write `bronze_*` Delta tables"),
    code(
        """from datetime import datetime, timezone
import gzip

import pandas as pd

ingest_rows = []

for table_name in BRONZE_TABLES:
    dest, http_meta = stage_table(table_name, LANDING)
    source_url = table_url(table_name)

    if spark is not None:
        spark_path = dest.as_posix().removeprefix("/lakehouse/default/") if is_fabric() else dest.as_posix()
        sdf = (
            spark.read.format("csv")
            .option("header", True)
            .option("inferSchema", True)
            .option("multiLine", False)
            .load(spark_path)
        )
        sdf = cast_spark_nulltypes_to_string(sdf)
        row_count = sdf.count()
        (
            sdf.write.format("delta")
            .mode("overwrite")
            .option("overwriteSchema", "true")
            .option("delta.autoOptimize.optimizeWrite", "true")
            .saveAsTable(f"bronze_{table_name}")
        )
    else:
        with gzip.open(dest, "rt", encoding="utf-8") as handle:
            frame = pd.read_csv(handle)
        row_count = int(len(frame))
        write_delta_table(frame, f"bronze_{table_name}", local_dir=REPO_ROOT / "data" / "bronze")

    ingest_rows.append(
        {
            "table_name": table_name,
            "source_url": source_url,
            "etag": http_meta.get("etag"),
            "last_modified": http_meta.get("last_modified"),
            "content_length": http_meta.get("content_length"),
            "row_count": int(row_count),
            "snapshot_cutoff": SNAPSHOT_CUTOFF["label"],
            "games_date_max_documented": str(SNAPSHOT_CUTOFF["games_date_max"]),
            "valuations_date_max_documented": str(SNAPSHOT_CUTOFF["player_valuations_date_max"]),
            "ingested_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "status_code": http_meta.get("status_code"),
        }
    )
    print(f"bronze_{table_name}: rows={row_count} etag={http_meta.get('etag')}")

bronze_ingest_meta = pd.DataFrame(ingest_rows)
display(bronze_ingest_meta) if "display" in dir() else print(bronze_ingest_meta)

if spark is not None:
    (
        cast_spark_nulltypes_to_string(spark.createDataFrame(bronze_ingest_meta))
        .write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable("bronze_ingest_meta")
    )
else:
    write_delta_table(bronze_ingest_meta, "bronze_ingest_meta", local_dir=REPO_ROOT / "data" / "bronze")"""
    ),
    md(
        """Spark writes CSV→Delta on the executors so large tables (`appearances`, `game_lineups`) are not collected to the driver. Row counts, ETags and timestamps are **observed at runtime** and must not be copied into documentation as static benchmarks."""
    ),
]

NB02 = [
    md(
        """# 02 — Silver transform

Clean types, compute age at valuation/transfer, distinguish `transfer_fee` **null / 0 / >0**, flag incomplete **summer 2026** transfers, aggregate per-season performance (minutes, goals, assists, cards, appearances, per-90), and apply the Top-5 scope (`L1`, `GB1`, `ES1`, `IT1`, `FR1`).

Bronze remains the full snapshot. Analytical `silver_*` tables are Top-5 filtered."""
    ),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import sys

def _repo_root() -> Path:
    lakehouse_clone = Path("/lakehouse/default/Files/moneyball-fabric")
    if lakehouse_clone.exists():
        return lakehouse_clone
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "src" / "moneyball_fabric").exists():
            return candidate
    return cwd

REPO_ROOT = _repo_root()
sys.path.insert(0, str(REPO_ROOT / "src"))

import pandas as pd

from moneyball_fabric.config import TOP5_COMPETITION_IDS, TOP5_LEAGUES
from moneyball_fabric.lakehouse import read_spark_table_as_pandas, write_delta_table
from moneyball_fabric.quality import assert_fee_coding, assert_top5_scope
from moneyball_fabric.runtime import get_spark
from moneyball_fabric.silver import build_silver_tables

spark = get_spark()
print("Top-5 leagues:", TOP5_LEAGUES)
print("competition_id filter:", TOP5_COMPETITION_IDS)"""
    ),
    md("## Load Bronze (Spark table or local parquet)"),
    code(
        """def load_bronze(name: str) -> pd.DataFrame:
    table = f"bronze_{name}"
    if spark is not None:
        return read_spark_table_as_pandas(spark, table)
    path = REPO_ROOT / "data" / "bronze" / f"{table}.parquet"
    return pd.read_parquet(path)

bronze = {
    "competitions": load_bronze("competitions"),
    "clubs": load_bronze("clubs"),
    "players": load_bronze("players"),
    "player_valuations": load_bronze("player_valuations"),
    "transfers": load_bronze("transfers"),
    "appearances": load_bronze("appearances"),
    "games": load_bronze("games"),
}
{k: v.shape for k, v in bronze.items()}"""
    ),
    md("## Transform and assert data quality"),
    code(
        """silver = build_silver_tables(bronze, top5_only=True)

assert_fee_coding(silver["silver_transfers"])
assert_top5_scope(silver["silver_games"], "competition_id")
assert_top5_scope(silver["silver_appearances"], "competition_id")
assert_top5_scope(silver["silver_player_valuations"], "player_club_domestic_competition_id")

summer_flagged = int(silver["silver_transfers"]["is_incomplete_summer_2026"].sum())
print(f"incomplete summer 2026 transfers (flag only, still loaded): {summer_flagged}")
print("fee_class counts:")
print(silver["silver_transfers"]["fee_class"].value_counts(dropna=False))"""
    ),
    md("## Write `silver_*` Delta tables"),
    code(
        """analytical = [
    "silver_competitions",
    "silver_clubs",
    "silver_players",
    "silver_player_valuations",
    "silver_transfers",
    "silver_games",
    "silver_appearances",
    "silver_player_season_stats",
]
local_dir = None if spark is not None else REPO_ROOT / "data" / "silver"
for name in analytical:
    target = name
    path = write_delta_table(silver[name], target, spark=spark, local_dir=local_dir)
    print(name, silver[name].shape, path)"""
    ),
]

NB03 = [
    md(
        """# 03 — Gold star schema (Direct Lake)

Build the Gold star schema consumed by the Direct Lake semantic model:

| Table | Grain |
| --- | --- |
| `dim_player` | player |
| `dim_club` | club |
| `dim_competition` | competition |
| `dim_season` | European season start year |
| `dim_date` | calendar day |
| `fact_player_valuation` | player × valuation date |
| `fact_transfer` | player × transfer |
| `fact_player_season_stats` | player × season × club × competition |

Writes use Fabric **V-Order** + `OPTIMIZE … ZORDER` when Spark is available."""
    ),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import sys

def _repo_root() -> Path:
    lakehouse_clone = Path("/lakehouse/default/Files/moneyball-fabric")
    if lakehouse_clone.exists():
        return lakehouse_clone
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "src" / "moneyball_fabric").exists():
            return candidate
    return cwd

REPO_ROOT = _repo_root()
sys.path.insert(0, str(REPO_ROOT / "src"))

import pandas as pd

from moneyball_fabric.gold import GOLD_ZORDER, build_gold_star_schema
from moneyball_fabric.lakehouse import enable_vorder, read_spark_table_as_pandas, write_delta_table
from moneyball_fabric.runtime import get_spark

spark = get_spark()
if spark is not None:
    enable_vorder(spark)"""
    ),
    code(
        """def load_silver(name: str) -> pd.DataFrame:
    if spark is not None:
        return read_spark_table_as_pandas(spark, name)
    return pd.read_parquet(REPO_ROOT / "data" / "silver" / f"{name}.parquet")

silver = {
    "silver_competitions": load_silver("silver_competitions"),
    "silver_clubs": load_silver("silver_clubs"),
    "silver_players": load_silver("silver_players"),
    "silver_player_valuations": load_silver("silver_player_valuations"),
    "silver_transfers": load_silver("silver_transfers"),
    "silver_player_season_stats": load_silver("silver_player_season_stats"),
}

gold = build_gold_star_schema(silver)
{k: v.shape for k, v in gold.items()}"""
    ),
    code(
        """local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
for name, frame in gold.items():
    table = name  # Direct Lake entity names match TMDL sourceColumn tables
    zorder = GOLD_ZORDER.get(name)
    path = write_delta_table(frame, table, spark=spark, local_dir=local_dir, zorder_cols=zorder)
    print(table, frame.shape, path)

print("fact_transfer incompleteness flags:")
print(gold["fact_transfer"][["is_incomplete_summer_2026", "is_post_snapshot_cutoff"]].sum())"""
    ),
]

NB04 = [
    md(
        """# 04 — Fair-value models (OLS + LightGBM/SHAP, MLflow)

Strict temporal split, **no leakage**:

| Split | Season | Label |
| --- | --- | --- |
| Train | ≤ 2023 | 2023/24 and earlier |
| Validation | 2024 | 2024/25 |
| Test | 2025 | 2025/26 |

- **Model 1 — econometric baseline:** `log(market_value_in_eur)` OLS with `age + age²`, position & league fixed effects, lagged season performance, international caps/goals.
- **Model 2 — non-linear ML:** LightGBM (XGBoost / HistGradientBoosting fallback) on the same features plus interactions, with **SHAP** drivers.

Writes `fact_player_fair_value` and `fact_model_diagnostics`. Metrics are **computed in this run** — they are not documented as static benchmarks.

Lagged performance is always the **previous** season relative to the valuation season. `international_caps` / `international_goals` are current-profile attributes on the players snapshot (not historically versioned)."""
    ),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import sys
from datetime import datetime, timezone

def _repo_root() -> Path:
    lakehouse_clone = Path("/lakehouse/default/Files/moneyball-fabric")
    if lakehouse_clone.exists():
        return lakehouse_clone
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "src" / "moneyball_fabric").exists():
            return candidate
    return cwd

REPO_ROOT = _repo_root()
sys.path.insert(0, str(REPO_ROOT / "src"))

import pandas as pd

from moneyball_fabric.features import add_lagged_season_features, model_ready_frame
from moneyball_fabric.gold import GOLD_ZORDER
from moneyball_fabric.lakehouse import read_spark_table_as_pandas, write_delta_table
from moneyball_fabric.ols import ols_mlflow_payload, train_ols
from moneyball_fabric.runtime import get_spark
from moneyball_fabric.splits import (
    SPLIT_TEST,
    SPLIT_TRAIN,
    SPLIT_VALID,
    assert_no_temporal_leakage,
    temporal_split,
)
from moneyball_fabric.trees import train_tree
from moneyball_fabric.valuation import (
    build_fair_value_table,
    diagnostics_rows,
    evaluate_paid_transfers,
    residual_log_std,
)

spark = get_spark()
MODEL_VERSION = datetime.now(timezone.utc).strftime("fv-%Y%m%dT%H%M%SZ")
print("model_version", MODEL_VERSION)"""
    ),
    code(
        """def load_table(name: str, folder: str) -> pd.DataFrame:
    if spark is not None:
        return read_spark_table_as_pandas(spark, name)
    return pd.read_parquet(REPO_ROOT / "data" / folder / f"{name}.parquet")

valuations = load_table("silver_player_valuations", "silver")
season_stats = load_table("silver_player_season_stats", "silver")
players = load_table("silver_players", "silver")
transfers = load_table("fact_transfer", "gold") if spark is not None or (REPO_ROOT / "data" / "gold" / "fact_transfer.parquet").exists() else load_table("silver_transfers", "silver")

featured = add_lagged_season_features(valuations, season_stats)
player_attrs = players[["player_id", "international_caps", "international_goals"]].drop_duplicates("player_id")
featured = featured.drop(columns=["international_caps", "international_goals"], errors="ignore").merge(
    player_attrs, on="player_id", how="left"
)
ready = model_ready_frame(featured)
splits = temporal_split(ready)
assert_no_temporal_leakage(splits)
{k: v.shape for k, v in splits.items()}"""
    ),
    md("## Model 1 — OLS baseline"),
    code(
        """ols_result = train_ols(splits[SPLIT_TRAIN])
print("OLS n_obs", ols_result.n_obs)
print("OLS R2 (train log, this run)", ols_result.r2)
print("peak age (years, this run)", ols_result.peak_age)
display(ols_result.coefficients.head(20)) if "display" in dir() else print(ols_result.coefficients.head(20))
display(ols_result.league_premiums) if "display" in dir() else print(ols_result.league_premiums)"""
    ),
    md("## Model 2 — LightGBM / fallback + SHAP"),
    code(
        """tree_result = train_tree(splits[SPLIT_TRAIN], include_interactions=True, random_state=42)
print("tree backend", tree_result.backend)
print("features", len(tree_result.feature_names))"""
    ),
    md("## Score Gold facts + paid-transfer evaluation"),
    code(
        """ols_std = residual_log_std(
    splits[SPLIT_TRAIN]["log_market_value"].to_numpy(),
    ols_result.predict_log(splits[SPLIT_TRAIN]),
)
tree_std = residual_log_std(
    splits[SPLIT_TRAIN]["log_market_value"].to_numpy(),
    tree_result.predict_log(splits[SPLIT_TRAIN]),
)

scored_parts = []
diag_rows = []
for split_name, part in splits.items():
    if part.empty:
        continue
    table = build_fair_value_table(
        part,
        ols_result,
        tree_result,
        ols_log_std=ols_std,
        tree_log_std=tree_std,
        model_version=MODEL_VERSION,
    )
    scored_parts.append(table)
    for model_name, pred in (
        ("ols", ols_result.predict_log(part)),
        (f"tree_{tree_result.backend}", tree_result.predict_log(part)),
    ):
        diag_rows.append(
            diagnostics_rows(
                model_name=model_name,
                model_version=MODEL_VERSION,
                split_name=split_name,
                y_log_true=part["log_market_value"].to_numpy(),
                y_log_pred=pred,
            )
        )

fact_player_fair_value = pd.concat(scored_parts, ignore_index=True)
fact_model_diagnostics = pd.DataFrame(diag_rows)

paid = evaluate_paid_transfers(transfers, fact_player_fair_value)
if not paid.empty:
    fact_model_diagnostics.loc[
        fact_model_diagnostics["model_name"].str.startswith("tree")
        & (fact_model_diagnostics["split_name"] == SPLIT_TEST),
        "paid_transfer_mae_eur",
    ] = float(paid["abs_error_eur"].mean())
    fact_model_diagnostics.loc[
        fact_model_diagnostics["model_name"].str.startswith("tree")
        & (fact_model_diagnostics["split_name"] == SPLIT_TEST),
        "paid_transfer_n",
    ] = int(len(paid))

print("fair value rows", fact_player_fair_value.shape)
print("diagnostics (this run):")
print(fact_model_diagnostics)
print("paid transfers evaluated", 0 if paid.empty else len(paid))"""
    ),
    md("## MLflow tracking (Fabric Data Science)"),
    code(
        """try:
    import mlflow

    mlflow.set_experiment("moneyball-fair-value")
    payload = ols_mlflow_payload(ols_result)
    with mlflow.start_run(run_name=f"ols-{MODEL_VERSION}"):
        mlflow.log_params(payload["params"])
        mlflow.log_metrics({k: v for k, v in payload["metrics"].items() if v == v})
        for split_row in diag_rows:
            if split_row["model_name"] == "ols":
                mlflow.log_metrics(
                    {
                        f"{split_row['split_name']}_mae_eur": split_row["mae_eur"],
                        f"{split_row['split_name']}_r2_log": split_row["r2_log"],
                    }
                )
    with mlflow.start_run(run_name=f"tree-{tree_result.backend}-{MODEL_VERSION}"):
        mlflow.log_params({"model_family": "tree", "backend": tree_result.backend, "model_version": MODEL_VERSION})
        for split_row in diag_rows:
            if str(split_row["model_name"]).startswith("tree"):
                mlflow.log_metrics(
                    {
                        f"{split_row['split_name']}_mae_eur": split_row["mae_eur"],
                        f"{split_row['split_name']}_r2_log": split_row["r2_log"],
                    }
                )
    print("MLflow runs logged")
except Exception as exc:
    print(f"MLflow not available in this runtime ({exc}). Metrics remain in fact_model_diagnostics.")"""
    ),
    code(
        """local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
write_delta_table(
    fact_player_fair_value,
    "fact_player_fair_value",
    spark=spark,
    local_dir=local_dir,
    zorder_cols=GOLD_ZORDER.get("fact_player_fair_value"),
)
write_delta_table(fact_model_diagnostics, "fact_model_diagnostics", spark=spark, local_dir=local_dir)
if not paid.empty:
    write_delta_table(paid, "fact_paid_transfer_eval", spark=spark, local_dir=local_dir)
print("Gold ML tables written", MODEL_VERSION)"""
    ),
]

NB05 = [
    md(
        """# 05 — Semantic model governance (`sempy_labs`)

Run Best Practice Analyzer (BPA) and VertiPaq / Direct Lake framing checks against the published semantic model. Persist a health snapshot to `gold_model_health`.

This notebook is a **Fabric-only** governance step. Outside Fabric, `sempy` / `sempy_labs` are unavailable and the cell writes a skipped-run row instead of inventing scores."""
    ),
    code(
        """from pathlib import Path
import sys
from datetime import datetime, timezone

def _repo_root() -> Path:
    lakehouse_clone = Path("/lakehouse/default/Files/moneyball-fabric")
    if lakehouse_clone.exists():
        return lakehouse_clone
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "src" / "moneyball_fabric").exists():
            return candidate
    return cwd

REPO_ROOT = _repo_root()
sys.path.insert(0, str(REPO_ROOT / "src"))

import pandas as pd

from moneyball_fabric.lakehouse import write_delta_table
from moneyball_fabric.runtime import get_spark, is_fabric

spark = get_spark()

# Replace with the workspace + semantic model published from powerbi/semantic_model
WORKSPACE = "Moneyball"
DATASET = "Moneyball Fair Value"
CHECKED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()"""
    ),
    code(
        """health = {
    "checked_at": CHECKED_AT,
    "workspace": WORKSPACE,
    "dataset": DATASET,
    "bpa_errors": None,
    "bpa_warnings": None,
    "bpa_info": None,
    "vertipaq_total_size_bytes": None,
    "direct_lake_fallback_tables": None,
    "status": "skipped_not_fabric",
    "notes": "sempy_labs is not available outside Microsoft Fabric; no health metrics were invented.",
}

if is_fabric() or spark is not None:
    try:
        import sempy_labs as labs

        bpa = None
        try:
            bpa = labs.run_model_bpa(dataset=DATASET, workspace=WORKSPACE, return_results=True)
        except TypeError:
            bpa = labs.run_model_bpa(dataset=DATASET, workspace=WORKSPACE)

        if bpa is not None and hasattr(bpa, "columns"):
            severity_col = "Severity" if "Severity" in bpa.columns else ("severity" if "severity" in bpa.columns else None)
            if severity_col:
                counts = bpa[severity_col].astype(str).str.lower().value_counts()
                health["bpa_errors"] = int(counts.get("error", 0) + counts.get("errors", 0))
                health["bpa_warnings"] = int(counts.get("warning", 0) + counts.get("warnings", 0))
                health["bpa_info"] = int(counts.get("info", 0) + counts.get("information", 0))
            health["bpa_rule_rows"] = int(len(bpa))

        try:
            vp = labs.vertipaq_analyzer(dataset=DATASET, workspace=WORKSPACE)
            if isinstance(vp, dict):
                tables = vp.get("Tables")
                if tables is not None and hasattr(tables, "columns"):
                    size_col = next((c for c in tables.columns if "size" in c.lower()), None)
                    if size_col:
                        health["vertipaq_total_size_bytes"] = int(pd.to_numeric(tables[size_col], errors="coerce").fillna(0).sum())
        except Exception as exc:
            health["notes"] = f"VertiPaq analyzer: {exc}"

        try:
            from sempy_labs.directlake import check_fallback_reason

            fallback = check_fallback_reason(dataset=DATASET, workspace=WORKSPACE)
            if fallback is not None and hasattr(fallback, "__len__"):
                health["direct_lake_fallback_tables"] = int(len(fallback))
        except Exception as exc:
            extra = f"Direct Lake framing: {exc}"
            health["notes"] = extra if health["notes"] is None else f"{health['notes']}; {extra}"

        health["status"] = "completed"
        if health["notes"] and "invented" in str(health["notes"]):
            health["notes"] = None
        if health["status"] == "completed" and (health["notes"] is None or "not available" in str(health["notes"])):
            health["notes"] = "BPA / VertiPaq / Direct Lake checks executed in Fabric; values are from this run."
    except Exception as exc:
        health["status"] = "error"
        health["notes"] = str(exc)

gold_model_health = pd.DataFrame([health])
display(gold_model_health) if "display" in dir() else print(gold_model_health)

local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
write_delta_table(gold_model_health, "gold_model_health", spark=spark, local_dir=local_dir)"""
    ),
]


def main() -> None:
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    write("01_bronze_ingest.ipynb", NB01)
    write("02_silver_transform.ipynb", NB02)
    write("03_gold_star_schema.ipynb", NB03)
    write("04_ml_fair_value_models.ipynb", NB04)
    write("05_sempy_labs_governance.ipynb", NB05)


if __name__ == "__main__":
    main()
