"""Generate valid Fabric-ready notebooks (nbformat 4 JSON)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = ROOT / "notebooks"
sys.path.insert(0, str(ROOT / "src"))

from moneyball_fabric._build import BUILD_ID, REQUIRED_MODULE_FILES  # noqa: E402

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


_REQUIRED_LITERAL = ", ".join(repr(name) for name in REQUIRED_MODULE_FILES)

BOOTSTRAP_CODE = f"""from pathlib import Path
import io
import shutil
import zipfile
import urllib.request

_EXPECTED_BUILD_ID = {BUILD_ID!r}
_REQUIRED_MODULES = ({_REQUIRED_LITERAL})
_files = Path("/lakehouse/default/Files")
_dest = _files / "moneyball-fabric"
_pkg = _dest / "src" / "moneyball_fabric"

def _read_build_id(pkg):
    path = pkg / "_build.py"
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if stripped.startswith("BUILD_ID"):
            return stripped.split("=", 1)[1].strip().strip("\\\"'")
    return None

_missing = [name for name in _REQUIRED_MODULES if not (_pkg / name).exists()]
_found_id = _read_build_id(_pkg) if _pkg.exists() else None
_stale = (_found_id != _EXPECTED_BUILD_ID) or bool(_missing)
if _files.exists() and ((not _pkg.exists()) or _stale):
    url = "https://github.com/emvin4297/moneyball-fabric/archive/refs/heads/main.zip"
    print(
        f"Bootstrapping {{_dest}} from {{url}} "
        f"(stale={{_stale}} found_id={{_found_id!r}} expected={{_EXPECTED_BUILD_ID!r}} missing={{_missing}})"
    )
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
    print(
        f"bootstrap complete: exists={{_pkg.exists()}} "
        f"build_id={{_read_build_id(_pkg)!r}} missing={{[n for n in _REQUIRED_MODULES if not (_pkg / n).exists()]}}"
    )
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
    code(
        """import json
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.lakehouse import write_delta_table as _write_metrics

SPRINT_METRICS_01 = json_safe({
    "notebook": "01_bronze_ingest",
    "run_ts": utc_now(),
    "tables": {row["table_name"]: int(row["row_count"]) for row in ingest_rows},
    "snapshot_cutoff": SNAPSHOT_CUTOFF["label"],
})
print("SPRINT_METRICS_01")
print(json.dumps(SPRINT_METRICS_01, indent=2))
_write_metrics(
    sprint_metrics_frame("01_bronze_ingest", SPRINT_METRICS_01),
    "gold_sprint_metrics",
    spark=spark,
    local_dir=None if spark is not None else REPO_ROOT / "data" / "gold",
)"""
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
    code(
        """import json
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.lakehouse import write_delta_table

fee_counts = silver["silver_transfers"]["fee_class"].value_counts(dropna=False).to_dict()
SPRINT_METRICS_02 = json_safe({
    "notebook": "02_silver_transform",
    "run_ts": utc_now(),
    "row_counts": {k: int(len(v)) for k, v in silver.items() if k.startswith("silver_")},
    "fee_class": {str(k): int(v) for k, v in fee_counts.items()},
    "incomplete_summer_2026_transfers": int(silver["silver_transfers"]["is_incomplete_summer_2026"].sum()),
})
print("SPRINT_METRICS_02")
print(json.dumps(SPRINT_METRICS_02, indent=2))
write_delta_table(
    sprint_metrics_frame("02_silver_transform", SPRINT_METRICS_02),
    "gold_sprint_metrics",
    spark=spark,
    local_dir=None if spark is not None else REPO_ROOT / "data" / "gold",
)"""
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
    code(
        """import json
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now

SPRINT_METRICS_03 = json_safe({
    "notebook": "03_gold_star_schema",
    "run_ts": utc_now(),
    "row_counts": {k: int(len(v)) for k, v in gold.items()},
})
print("SPRINT_METRICS_03")
print(json.dumps(SPRINT_METRICS_03, indent=2))
write_delta_table(
    sprint_metrics_frame("03_gold_star_schema", SPRINT_METRICS_03),
    "gold_sprint_metrics",
    spark=spark,
    local_dir=None if spark is not None else REPO_ROOT / "data" / "gold",
)"""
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
    code("%pip install -q shap"),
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
    code(
        """import json
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now

diag_payload = fact_model_diagnostics.to_dict(orient="records")
SPRINT_METRICS_04 = json_safe({
    "notebook": "04_ml_fair_value_models",
    "run_ts": utc_now(),
    "model_version": MODEL_VERSION,
    "tree_backend": tree_result.backend,
    "fair_value_rows": int(len(fact_player_fair_value)),
    "paid_transfers_evaluated": 0 if paid.empty else int(len(paid)),
    "diagnostics": diag_payload,
})
print("SPRINT_METRICS_04")
print(json.dumps(SPRINT_METRICS_04, indent=2))
write_delta_table(
    sprint_metrics_frame("04_ml_fair_value_models", SPRINT_METRICS_04),
    "gold_sprint_metrics",
    spark=spark,
    local_dir=local_dir,
)"""
    ),
]

NB05 = [
    md(
        """# 05 — Semantic model governance (`sempy_labs`)

Create the Direct Lake on OneLake semantic model **Moneyball Fair Value** over Lakehouse `lh_moneyball`, apply star-schema relationships and DAX measures via TOM, then run Best Practice Analyzer (BPA), VertiPaq, and Direct Lake fallback checks. Persist a health snapshot to `gold_model_health`.

This notebook is a **Fabric-only** governance step. Outside Fabric, `sempy` / `sempy_labs` are unavailable and the cell writes a skipped-run row (`skipped_not_fabric`) instead of inventing scores."""
    ),
    code("%pip install -q semantic-link-labs"),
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

from moneyball_fabric.lakehouse import write_delta_table
from moneyball_fabric.runtime import get_spark, is_fabric

spark = get_spark()

WORKSPACE = "Moneyball-Fabric-Showcase"
LAKEHOUSE = "lh_moneyball"
DATASET = "Moneyball Fair Value"
CHECKED_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

GOLD_TABLES = [
    "dim_date",
    "dim_season",
    "dim_player",
    "dim_club",
    "dim_competition",
    "fact_player_valuation",
    "fact_player_season_stats",
    "fact_transfer",
    "fact_player_fair_value",
    "fact_paid_transfer_eval",
    "fact_model_diagnostics",
]

STAR_RELATIONSHIPS = [
    ("fact_player_valuation", "player_id", "dim_player", "player_id", True),
    ("fact_player_valuation", "club_id", "dim_club", "club_id", True),
    ("fact_player_valuation", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_valuation", "season", "dim_season", "season", True),
    ("fact_player_valuation", "date_key", "dim_date", "date_key", True),
    ("fact_player_fair_value", "player_id", "dim_player", "player_id", True),
    ("fact_player_fair_value", "club_id", "dim_club", "club_id", True),
    ("fact_player_fair_value", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_fair_value", "season", "dim_season", "season", True),
    ("fact_player_season_stats", "player_id", "dim_player", "player_id", True),
    ("fact_player_season_stats", "club_id", "dim_club", "club_id", True),
    ("fact_player_season_stats", "competition_id", "dim_competition", "competition_id", True),
    ("fact_player_season_stats", "season", "dim_season", "season", True),
    ("fact_transfer", "player_id", "dim_player", "player_id", True),
    ("fact_transfer", "to_club_id", "dim_club", "club_id", True),
    ("fact_transfer", "from_club_id", "dim_club", "club_id", False),
    ("fact_transfer", "season", "dim_season", "season", True),
    ("fact_transfer", "date_key", "dim_date", "date_key", True),
    ("fact_paid_transfer_eval", "player_id", "dim_player", "player_id", True),
    ("fact_paid_transfer_eval", "to_club_id", "dim_club", "club_id", True),
    ("fact_paid_transfer_eval", "date_key", "dim_date", "date_key", False),
]


def latest_snapshot_dax(column: str) -> str:
    return (
        "SUMX (\\n"
        "    VALUES ( fact_player_fair_value[player_id] ),\\n"
        "    VAR _latest = CALCULATE ( MAX ( fact_player_fair_value[date] ) )\\n"
        "    RETURN\\n"
        "        CALCULATE (\\n"
        f"            AVERAGE ( fact_player_fair_value[{column}] ),\\n"
        "            fact_player_fair_value[date] = _latest\\n"
        "        )\\n"
        ")"
    )


DAX_MEASURES = [
    ("Market Value EUR", latest_snapshot_dax("market_value_in_eur"), "€ #,0", "Valuation"),
    ("Fair Value EUR", latest_snapshot_dax("fair_value_tree_eur"), "€ #,0", "Valuation"),
    ("Fair Value OLS EUR", latest_snapshot_dax("fair_value_ols_eur"), "€ #,0", "Valuation"),
    ("Valuation Gap EUR", latest_snapshot_dax("valuation_gap_tree_eur"), "€ #,0", "Valuation"),
    (
        "Valuation Gap %",
        "DIVIDE ( [Valuation Gap EUR], [Market Value EUR] )",
        "0.0%",
        "Valuation",
    ),
    ("Undervalued Score", latest_snapshot_dax("undervalued_zscore"), "0.00", "Scouting"),
    (
        "Paid Transfer Fee EUR",
        "CALCULATE ( SUM ( fact_transfer[transfer_fee] ), fact_transfer[is_paid_transfer] = TRUE () )",
        "€ #,0",
        "Transfers",
    ),
    (
        "Transfer Surplus EUR",
        "SUM ( fact_paid_transfer_eval[transfer_surplus_eur] )",
        "€ #,0",
        "Transfers",
    ),
    (
        "Club Transfer Efficiency %",
        "DIVIDE ( [Transfer Surplus EUR], [Paid Transfer Fee EUR] )",
        "0.0%",
        "Transfers",
    ),
    (
        "Model MAE EUR",
        'CALCULATE ( AVERAGE ( fact_model_diagnostics[mae_eur] ), fact_model_diagnostics[split_name] = "test", LEFT ( fact_model_diagnostics[model_name], 4 ) = "tree" )',
        "€ #,0",
        "Model Quality",
    ),
    (
        "Model R2 Log",
        'CALCULATE ( AVERAGE ( fact_model_diagnostics[r2_log] ), fact_model_diagnostics[split_name] = "test", LEFT ( fact_model_diagnostics[model_name], 4 ) = "tree" )',
        "0.000",
        "Model Quality",
    ),
    (
        "Observed Market Value (listings) EUR",
        "SUM ( fact_player_valuation[market_value_in_eur] )",
        "€ #,0",
        "Valuation",
    ),
    (
        "Players Evaluated",
        "DISTINCTCOUNT ( fact_player_fair_value[player_id] )",
        "#,0",
        "Valuation",
    ),
]

print(f"workspace={WORKSPACE} lakehouse={LAKEHOUSE} dataset={DATASET}")
print(f"fabric={is_fabric()} spark={spark is not None}")"""
    ),
    md("## Direct Lake on OneLake semantic model + TOM"),
    code(
        """def _table_name(tom, logical: str) -> str:
    names = [t.Name for t in tom.model.Tables]
    if logical in names:
        return logical
    dbo = f"dbo.{logical}"
    if dbo in names:
        return dbo
    return logical


def _ensure_direct_lake_model() -> None:
    from sempy_labs.directlake import generate_direct_lake_semantic_model

    generate_direct_lake_semantic_model(
        dataset=DATASET,
        tables=[f"dbo.{name}" for name in GOLD_TABLES],
        source=LAKEHOUSE,
        source_type="Lakehouse",
        source_workspace=WORKSPACE,
        workspace=WORKSPACE,
        use_sql_endpoint=False,
        overwrite=False,
        refresh=True,
    )


def _apply_tom_star_schema() -> dict[str, int]:
    from sempy_labs.tom import connect_semantic_model

    created_rels = 0
    created_measures = 0
    updated_measures = 0
    with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
        table_names = [t.Name for t in tom.model.Tables]
        if "_Measures" not in table_names:
            tom.add_calculated_table(name="_Measures", expression='ROW ( "Placeholder", 1 )')

        existing = set()
        for rel in tom.model.Relationships:
            existing.add(
                (
                    str(rel.FromColumn.Table.Name),
                    str(rel.FromColumn.Name),
                    str(rel.ToColumn.Table.Name),
                    str(rel.ToColumn.Name),
                )
            )
        for from_table, from_col, to_table, to_col, is_active in STAR_RELATIONSHIPS:
            left = _table_name(tom, from_table)
            right = _table_name(tom, to_table)
            key = (left, from_col, right, to_col)
            if key in existing:
                continue
            tom.add_relationship(
                from_table=left,
                from_column=from_col,
                to_table=right,
                to_column=to_col,
                from_cardinality="Many",
                to_cardinality="One",
                is_active=is_active,
            )
            created_rels += 1

        existing_measures = {m.Name for t in tom.model.Tables for m in t.Measures}
        for name, expression, format_string, folder in DAX_MEASURES:
            if name in existing_measures:
                measure = tom.model.Tables["_Measures"].Measures[name]
                measure.Expression = expression
                measure.FormatString = format_string
                measure.DisplayFolder = folder
                updated_measures += 1
            else:
                tom.add_measure(
                    table_name="_Measures",
                    measure_name=name,
                    expression=expression,
                    format_string=format_string,
                    display_folder=folder,
                )
                created_measures += 1
    return {
        "relationships_added": created_rels,
        "measures_added": created_measures,
        "measures_updated": updated_measures,
        "relationship_contract": len(STAR_RELATIONSHIPS),
        "measure_contract": len(DAX_MEASURES),
    }


tom_summary = {"status": "skipped_not_fabric"}
if is_fabric() or spark is not None:
    try:
        try:
            _ensure_direct_lake_model()
            tom_summary["generate"] = "created_or_present"
        except Exception as exc:
            tom_summary["generate"] = f"exists_or_skipped: {exc}"
        tom_summary.update(_apply_tom_star_schema())
        tom_summary["status"] = "completed"
    except Exception as exc:
        tom_summary["status"] = "error"
        tom_summary["error"] = str(exc)
else:
    tom_summary["notes"] = "Direct Lake model creation skipped outside Fabric."

display(pd.DataFrame([tom_summary])) if "display" in dir() else print(tom_summary)"""
    ),
    md("## BPA, VertiPaq, Direct Lake fallback → `gold_model_health`"),
    code(
        r"""def _bpa_severity_bucket(value) -> str | None:
    text = str(value)
    lower = text.lower()
    if any(token in text for token in ("❌", "🔴")) or lower in {"error", "errors", "1"}:
        return "error"
    if any(token in text for token in ("⚠", "⚠️", "🟡")) or lower in {"warning", "warnings", "2"}:
        return "warning"
    if any(token in text for token in ("ℹ", "ℹ️", "🔵")) or lower in {"info", "information", "3"}:
        return "info"
    return None


def _count_bpa_severities(bpa: pd.DataFrame) -> tuple[int, int, int]:
    errors = warnings = info = 0
    if bpa is None or not hasattr(bpa, "columns"):
        return errors, warnings, info
    columns = [c for c in bpa.columns if bpa[c].dtype == object or str(bpa[c].dtype) == "string"]
    preferred = [c for c in columns if str(c).lower() in {"severity", "category", "level", "icon"}]
    scan = preferred or columns
    for _, row in bpa.iterrows():
        bucket = None
        for col in scan:
            bucket = _bpa_severity_bucket(row[col])
            if bucket:
                break
        if bucket == "error":
            errors += 1
        elif bucket == "warning":
            warnings += 1
        elif bucket == "info":
            info += 1
    return errors, warnings, info


def _vertipaq_bytes(vp) -> int | None:
    frames = []
    if isinstance(vp, dict):
        frames.extend([v for v in vp.values() if hasattr(v, "columns")])
    elif hasattr(vp, "columns"):
        frames.append(vp)
    total = 0
    found = False
    for frame in frames:
        size_col = next((c for c in frame.columns if "size" in str(c).lower() and "byte" in str(c).lower()), None)
        if size_col is None:
            size_col = next((c for c in frame.columns if str(c).lower() in {"size", "cardinalitysize", "total size"}), None)
        if size_col is None:
            continue
        found = True
        total += int(pd.to_numeric(frame[size_col], errors="coerce").fillna(0).sum())
    return int(total) if found else None


def _fallback_nonzero_tables(fallback) -> int | None:
    if fallback is None:
        return None
    if not hasattr(fallback, "columns"):
        return int(len(fallback)) if hasattr(fallback, "__len__") else None
    id_col = next(
        (
            c
            for c in fallback.columns
            if str(c) == "FallbackReasonID"
            or str(c).lower().replace(" ", "") in {"fallbackreasonid", "fallback_reason_id"}
        ),
        None,
    )
    if id_col is None:
        id_col = next((c for c in fallback.columns if "fallback" in str(c).lower() and "id" in str(c).lower()), None)
    if id_col is None:
        return int(len(fallback))
    ids = pd.to_numeric(fallback[id_col], errors="coerce").fillna(0)
    return int((ids != 0).sum())


health = {
    "checked_at": CHECKED_AT,
    "workspace": WORKSPACE,
    "dataset": DATASET,
    "lakehouse": LAKEHOUSE,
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
        from sempy_labs.directlake import check_fallback_reason

        bpa = None
        try:
            bpa = labs.run_model_bpa(dataset=DATASET, workspace=WORKSPACE, return_results=True)
        except TypeError:
            bpa = labs.run_model_bpa(dataset=DATASET, workspace=WORKSPACE)
        if isinstance(bpa, tuple):
            bpa = next((part for part in bpa if hasattr(part, "columns")), bpa[0] if bpa else None)
        errors, warnings, info = _count_bpa_severities(bpa if hasattr(bpa, "columns") else pd.DataFrame())
        health["bpa_errors"] = int(errors)
        health["bpa_warnings"] = int(warnings)
        health["bpa_info"] = int(info)
        if hasattr(bpa, "__len__"):
            health["bpa_rule_rows"] = int(len(bpa))

        try:
            vp = labs.vertipaq_analyzer(dataset=DATASET, workspace=WORKSPACE)
            health["vertipaq_total_size_bytes"] = _vertipaq_bytes(vp)
        except Exception as exc:
            health["notes"] = f"VertiPaq analyzer: {exc}"

        try:
            fallback = check_fallback_reason(dataset=DATASET, workspace=WORKSPACE)
            health["direct_lake_fallback_tables"] = _fallback_nonzero_tables(fallback)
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


NB06 = [
    md(
        """# 06 — Extended data (Bronze → Silver → Gold)

Reuse the CC0 `dcaribou/transfermarkt-datasets` extract already landed by notebook 01. Expand analytical scope from Top-5 to **European first-tier scouting leagues** present in the snapshot (Eredivisie, Liga Portugal, Belgian Pro League, and other first-tier domestic leagues).

**Licensing decision:** no second source is added. Second-tier domestic leagues (2. Bundesliga, Championship, LaLiga2, Serie B, Ligue 2) are **not in this extract** — documented in `docs/data_sources.md`.

New Gold tables: `dim_league_tier`, `dim_age_curve`, `fact_age_curve_point`, `fact_player_valuation_history`, `fact_transfers_roi`, `fact_player_career`."""
    ),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import json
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

from moneyball_fabric.config import ANALYTICAL_COMPETITION_IDS, ANALYTICAL_LEAGUES, ABSENT_SECOND_TIER_IDS, EXTENDED_BRONZE_TABLES
from moneyball_fabric.extended import build_extended_pipeline
from moneyball_fabric.ingest import ingest_table, missing_bronze_tables
from moneyball_fabric.gold import GOLD_ZORDER
from moneyball_fabric.lakehouse import read_spark_table_as_pandas, write_delta_table
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.runtime import get_spark

spark = get_spark()
print("analytical leagues", ANALYTICAL_LEAGUES)
print("absent second-tier ids (not in extract)", ABSENT_SECOND_TIER_IDS)"""
    ),
    code(
        """# All of these were already in the live notebook 01 BRONZE_TABLES list.
# If a table is missing in this lakehouse (older 01), land it from the same R2 URLs.
print("extended bronze required", EXTENDED_BRONZE_TABLES)
assert "club_games" in EXTENDED_BRONZE_TABLES
print("missing bronze", missing_bronze_tables(EXTENDED_BRONZE_TABLES, spark=spark, local_dir=None if spark is not None else REPO_ROOT / "data" / "bronze"))

def land_bronze_from_r2(name: str) -> pd.DataFrame:
    landing = Path("/lakehouse/default/Files/landing/transfermarkt") if spark is not None else REPO_ROOT / "data" / "landing"
    frame, meta = ingest_table(name, dest_dir=landing)
    print(f"landed bronze_{name} from R2 rows={meta.row_count} etag={meta.etag}")
    write_delta_table(
        frame,
        f"bronze_{name}",
        spark=spark,
        local_dir=None if spark is not None else REPO_ROOT / "data" / "bronze",
    )
    return frame

def load_bronze(name: str) -> pd.DataFrame:
    table = f"bronze_{name}"
    if spark is not None:
        try:
            return read_spark_table_as_pandas(spark, table)
        except Exception as exc:
            print(f"{table} not readable ({type(exc).__name__}); landing from R2")
            return land_bronze_from_r2(name)
    path = REPO_ROOT / "data" / "bronze" / f"{table}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    print(f"{table} not on disk; landing from R2")
    return land_bronze_from_r2(name)

bronze = {name: load_bronze(name) for name in EXTENDED_BRONZE_TABLES}
{k: v.shape for k, v in bronze.items()}"""
    ),
    code(
        """pipeline = build_extended_pipeline(bronze, competition_ids=ANALYTICAL_COMPETITION_IDS)
silver = pipeline["silver"]
gold = pipeline["gold"]
local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
print("gold tables", sorted(k for k in gold if not k.startswith("silver_")))
assert "fact_transfers_roi" in gold
assert "dim_age_curve" in gold
assert "fact_player_valuation_history" in gold
written = {}
for name, frame in gold.items():
    if name.startswith("silver_"):
        continue
    path = write_delta_table(frame, name, spark=spark, local_dir=local_dir, zorder_cols=GOLD_ZORDER.get(name))
    written[name] = int(len(frame))
    print(name, frame.shape, path)
print("roi_summary", pipeline["roi_summary"])"""
    ),
    code(
        """SPRINT_METRICS_06 = json_safe({
    "notebook": "06_extended_data",
    "run_ts": utc_now(),
    "analytical_competition_ids": list(ANALYTICAL_COMPETITION_IDS),
    "absent_second_tier_ids": list(ABSENT_SECOND_TIER_IDS),
    "second_source": "none_cc0_transfermarkt_only",
    "silver_row_counts": {k: int(len(v)) for k, v in silver.items() if isinstance(v, pd.DataFrame)},
    "gold_row_counts": written,
    "roi_summary": pipeline["roi_summary"],
    "age_curve_positions": int(len(gold["dim_age_curve"])),
})
print("SPRINT_METRICS_06")
print(json.dumps(SPRINT_METRICS_06, indent=2))
write_delta_table(
    sprint_metrics_frame("06_extended_data", SPRINT_METRICS_06),
    "gold_sprint_metrics",
    spark=spark,
    local_dir=local_dir,
)"""
    ),
]

NB07 = [
    md(
        """# 07 — Advanced ML

Age-curve normalisation, league-strength adjustment, LightGBM vs XGBoost vs CatBoost (time-based holdouts, MLflow `moneyball-fair-value`), residual/calibration table `gold_model_diagnostics`, split-level comparison `fact_model_diagnostics` (same name as notebook 04; live Fabric overwrites it), breakout-probability classifier, and the Moneyball Replacement Finder (`fact_player_similarity`).

In Fabric this notebook reads **Top-5 Silver** written by notebook 02 (`silver_player_valuations`), so the live split matches notebook 04 (train 56,089 / valid 4,889 / test 5,134). The 21-league analytical comparison in `docs/local_sprint_metrics.json` is local-only and is **not** the Fabric-verified result."""
    ),
    code("%pip install -q xgboost catboost shap"),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import json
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

from moneyball_fabric.advanced_ml import (
    available_regressors,
    breakout_labels,
    compare_regressors,
    residual_calibration_table,
    train_breakout_classifier,
)
from moneyball_fabric.features import add_lagged_season_features, model_ready_frame
from moneyball_fabric.age_curve import attach_age_curve_residual
from moneyball_fabric.leagues import attach_league_strength, compute_league_strength
from moneyball_fabric.lakehouse import (
    align_frame_to_existing_table,
    read_spark_table_as_pandas,
    write_delta_table,
)
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.runtime import get_spark
from moneyball_fabric.similarity import find_replacements
from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VALID, assert_no_temporal_leakage, temporal_split
from moneyball_fabric.trees import log_split_metrics
from moneyball_fabric.valuation import (
    FACT_MODEL_DIAGNOSTICS_COLUMNS,
    attach_paid_transfer_diagnostics,
    evaluate_paid_transfers,
)

spark = get_spark()
MODEL_VERSION = datetime.now(timezone.utc).strftime("adv-%Y%m%dT%H%M%SZ")
print("model_version", MODEL_VERSION, "backends", available_regressors())"""
    ),
    code(
        """def load_table(name: str, folder: str) -> pd.DataFrame:
    if spark is not None:
        try:
            return read_spark_table_as_pandas(spark, name)
        except Exception as exc:
            print("spark load failed", name, exc)
    path = REPO_ROOT / "data" / folder / f"{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    raise FileNotFoundError(name)

valuations = load_table("silver_player_valuations", "silver")
season_stats = load_table("silver_player_season_stats", "silver")
players = load_table("silver_players", "silver")
try:
    dim_age_curve = load_table("dim_age_curve", "gold")
except Exception:
    from moneyball_fabric.age_curve import fit_position_age_curves
    dim_age_curve = fit_position_age_curves(valuations)
try:
    strength = load_table("dim_league_tier", "gold")
except Exception:
    strength = compute_league_strength(valuations)

featured = add_lagged_season_features(valuations, season_stats)
player_attrs = players[["player_id"] + [c for c in ("international_caps", "international_goals", "height_in_cm", "name") if c in players.columns]].drop_duplicates("player_id")
featured = featured.drop(columns=["international_caps", "international_goals"], errors="ignore").merge(player_attrs, on="player_id", how="left")
featured = attach_age_curve_residual(featured, dim_age_curve)
featured = attach_league_strength(featured, strength if "league_strength_index" in strength.columns else compute_league_strength(valuations), league_col="league")
ready = model_ready_frame(featured)
splits = temporal_split(ready)
assert_no_temporal_leakage(splits)
{k: v.shape for k, v in splits.items()}"""
    ),
    code(
        """holdouts = {SPLIT_VALID: splits[SPLIT_VALID], SPLIT_TEST: splits[SPLIT_TEST]}
comparison, fitted = compare_regressors(
    splits[SPLIT_TRAIN],
    holdouts,
    n_estimators=200,
    random_state=42,
    model_version=MODEL_VERSION,
)
comparison["model_version"] = MODEL_VERSION
print(comparison)

diag_parts = [comparison.assign(group_type="overall", group_value="all")]
best_name = None
best_r2 = -1e9
for _, row in comparison.iterrows():
    if row.get("split_name") == SPLIT_TEST and pd.notna(row.get("r2_log")) and float(row["r2_log"]) > best_r2:
        best_r2 = float(row["r2_log"])
        best_name = row["model_name"]
print("best_test_model", best_name, best_r2)

if best_name and best_name in fitted:
    pack = fitted[best_name]
    dummy_columns = pack["dummy_columns"]
    from moneyball_fabric.features import design_matrix
    x_test, y_test, _ = design_matrix(splits[SPLIT_TEST], dummy_columns=dummy_columns, include_interactions=True)
    x_test = x_test[pack["feature_names"]]
    pred = pack["model"].predict(x_test)
    resid = residual_calibration_table(splits[SPLIT_TEST], y_test.to_numpy(), pred, model_name=best_name, split_name=SPLIT_TEST)
    diag_parts.append(resid)

gold_model_diagnostics = pd.concat(diag_parts, ignore_index=True, sort=False)
local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
write_delta_table(gold_model_diagnostics, "gold_model_diagnostics", spark=spark, local_dir=local_dir)
if "model_version" not in comparison.columns:
    comparison = comparison.assign(model_version=MODEL_VERSION)
paid = pd.DataFrame()
try:
    paid = load_table("fact_paid_transfer_eval", "gold")
except Exception as exc:
    print("fact_paid_transfer_eval missing", exc)
    try:
        transfers = load_table("fact_transfer", "gold")
        fv = load_table("fact_player_fair_value", "gold")
        paid = evaluate_paid_transfers(transfers, fv)
    except Exception as exc2:
        print("evaluate_paid_transfers skipped", exc2)
comparison = attach_paid_transfer_diagnostics(comparison, paid)
comparison = align_frame_to_existing_table(
    comparison,
    "fact_model_diagnostics",
    spark=spark,
    extra_required=FACT_MODEL_DIAGNOSTICS_COLUMNS,
)
print("diagnostics columns", list(comparison.columns))
write_delta_table(comparison, "fact_model_diagnostics", spark=spark, local_dir=local_dir)"""
    ),
    code(
        """breakout = breakout_labels(ready)
breakout = add_split_column if False else breakout
from moneyball_fabric.splits import add_split_column
breakout = add_split_column(breakout, "season")
bo_train = breakout[breakout["split_name"] == SPLIT_TRAIN]
bo_valid = breakout[breakout["split_name"] == SPLIT_VALID]
breakout_metrics = {}
scored_breakout = pd.DataFrame()
if not bo_train.empty and not bo_valid.empty and bo_train["breakout"].nunique() > 1:
    _, breakout_metrics, scored_breakout = train_breakout_classifier(bo_train, bo_valid)
    write_delta_table(scored_breakout, "fact_breakout_probability", spark=spark, local_dir=local_dir)
print("breakout", breakout_metrics)"""
    ),
    code(
        """import numpy as np
latest = ready.sort_values(["player_id", "date"]).groupby("player_id", as_index=False).tail(1)
if "fair_value_tree_eur" not in latest.columns:
    latest["fair_value_tree_eur"] = latest["market_value_in_eur"]
if best_name and best_name in fitted:
    pack = fitted[best_name]
    from moneyball_fabric.features import design_matrix
    x_all, _, _ = design_matrix(latest, dummy_columns=pack["dummy_columns"], include_interactions=True)
    x_all = x_all[pack["feature_names"]]
    latest["fair_value_tree_eur"] = np.exp(pack["model"].predict(x_all))
    latest["age_adjusted_fair_value_eur"] = latest.get("age_adjusted_fair_value_eur", latest["fair_value_tree_eur"])
similarity = find_replacements(latest, k=5, min_minutes=450, max_targets=1500)
write_delta_table(similarity, "fact_player_similarity", spark=spark, local_dir=local_dir, zorder_cols=("target_player_id",))
print("similarity rows", len(similarity))"""
    ),
    code(
        """try:
    import mlflow
    mlflow.set_experiment("moneyball-fair-value")
    with mlflow.start_run(run_name=f"compare-{MODEL_VERSION}"):
        mlflow.log_params({"model_version": MODEL_VERSION, "backends": ",".join(available_regressors())})
        for _, row in comparison.iterrows():
            if pd.notna(row.get("r2_log")):
                mlflow.log_metrics({f"{row['model_name']}_{row['split_name']}_r2_log": float(row["r2_log"])})
    print("MLflow comparison logged")
except Exception as exc:
    print("MLflow skipped", exc)

SPRINT_METRICS_07 = json_safe({
    "notebook": "07_advanced_ml",
    "run_ts": utc_now(),
    "model_version": MODEL_VERSION,
    "backends": available_regressors(),
    "best_test_model": best_name,
    "best_test_r2_log": best_r2 if best_r2 > -1e8 else None,
    "comparison": comparison.to_dict(orient="records"),
    "breakout": breakout_metrics,
    "similarity_rows": int(len(similarity)),
    "diagnostics_rows": int(len(gold_model_diagnostics)),
})
print("SPRINT_METRICS_07")
print(json.dumps(SPRINT_METRICS_07, indent=2))
write_delta_table(sprint_metrics_frame("07_advanced_ml", SPRINT_METRICS_07), "gold_sprint_metrics", spark=spark, local_dir=local_dir)"""
    ),
]

NB08 = [
    md(
        """# 08 — Data quality (Great-Expectations-style)

Nulls, uniqueness, foreign-key integrity, and range checks over Gold tables. Results land in `gold_data_quality_results` (never invented)."""
    ),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import json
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

from moneyball_fabric.dax import ALL_GOLD_TABLES
from moneyball_fabric.dq import run_gold_quality_suite
from moneyball_fabric.lakehouse import read_spark_table_as_pandas, write_delta_table
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.runtime import get_spark

spark = get_spark()

def load_table(name: str) -> pd.DataFrame:
    if spark is not None:
        try:
            return read_spark_table_as_pandas(spark, name)
        except Exception:
            return pd.DataFrame()
    path = REPO_ROOT / "data" / "gold" / f"{name}.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()

tables = {}
for name in ("dim_player", "dim_club", "dim_competition", "fact_player_valuation", "fact_transfer", "fact_player_season_stats", "fact_player_valuation_history", "fact_transfers_roi", "fact_player_similarity", "dim_league_tier", "dim_age_curve"):
    tables[name] = load_table(name)
    print(name, tables[name].shape)

results = run_gold_quality_suite(tables)
local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"
write_delta_table(results, "gold_data_quality_results", spark=spark, local_dir=local_dir)
display(results) if "display" in dir() else print(results)"""
    ),
    code(
        """n_fail = int((~results["success"]).sum()) if not results.empty else 0
SPRINT_METRICS_08 = json_safe({
    "notebook": "08_data_quality",
    "run_ts": utc_now(),
    "n_checks": int(len(results)),
    "n_failed": n_fail,
    "n_passed": int(len(results) - n_fail),
    "failed_checks": results.loc[~results["success"], "check_name"].tolist() if not results.empty else [],
})
print("SPRINT_METRICS_08")
print(json.dumps(SPRINT_METRICS_08, indent=2))
write_delta_table(sprint_metrics_frame("08_data_quality", SPRINT_METRICS_08), "gold_sprint_metrics", spark=spark, local_dir=local_dir)"""
    ),
]

NB09 = [
    md(
        """# 09 — Semantic model expansion, calculation group, 8-page report

Bind extended Gold tables into Direct Lake model **Moneyball Fair Value**, add sprint DAX measures and a Metric Switcher calculation group (TOM), rebuild **Moneyball Fair Value Showcase** to 8 pages via `update_report_from_reportjson`, re-apply the Dark-First theme, and rerun BPA / VertiPaq / fallback.

Live-only numbers (BPA after, VertiPaq after, fallback after) are written at runtime — never invented. Outside Fabric this notebook records `skipped_not_fabric`."""
    ),
    code("%pip install -q semantic-link-labs"),
    code(BOOTSTRAP_CODE),
    code(
        """from pathlib import Path
import json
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

from moneyball_fabric.dax import ALL_GOLD_TABLES, ALL_MEASURES, CALCULATION_GROUP, STAR_RELATIONSHIPS
from moneyball_fabric.lakehouse import write_delta_table
from moneyball_fabric.metrics import json_safe, sprint_metrics_frame, utc_now
from moneyball_fabric.report import (
    apply_dark_first_theme,
    attach_theme_to_reportjson,
    build_showcase_report,
    load_dark_first_theme,
)
from moneyball_fabric.runtime import get_spark, is_fabric
from moneyball_fabric.semantic import (
    REQUIRED_DIRECT_LAKE_TABLES,
    add_entity_table,
    add_tables_via_labs,
    apply_relationships,
    catalog_from_tom,
    ensure_tom_columns_from_delta,
    fallback_table_count,
    harden_model,
    logical_table_name,
    measure_vertipaq_size,
    model_inventory,
    reframe_unframed_entity_tables,
    reconcile_delta_to_tom,
    required_tables_present,
    run_bpa_counts,
    upsert_calculation_group,
    upsert_measures,
    validate_report_refs,
    wait_for_model_refresh,
)

spark = get_spark()
WORKSPACE = "Moneyball-Fabric-Showcase"
LAKEHOUSE = "lh_moneyball"
DATASET = "Moneyball Fair Value"
SHOWCASE_REPORT = "Moneyball Fair Value Showcase"
print("contract tables", len(ALL_GOLD_TABLES), "measures", len(ALL_MEASURES), "relationships", len(STAR_RELATIONSHIPS))
print("required Direct Lake tables", REQUIRED_DIRECT_LAKE_TABLES)
print("calculation group", CALCULATION_GROUP["name"])  # Metric Switcher"""
    ),
    code(
        """tom_summary = {"status": "skipped_not_fabric"}
health = {
    "checked_at": utc_now(),
    "workspace": WORKSPACE,
    "dataset": DATASET,
    "lakehouse": LAKEHOUSE,
    "bpa_errors": None,
    "bpa_warnings": None,
    "bpa_info": None,
    "bpa_rule_rows": None,
    "bpa_errors_before": None,
    "bpa_warnings_before": None,
    "bpa_info_before": None,
    "bpa_rule_rows_before": None,
    "vertipaq_total_size_bytes": None,
    "vertipaq_method": None,
    "direct_lake_fallback_tables": None,
    "status": "skipped_not_fabric",
    "notes": "sempy_labs is not available outside Microsoft Fabric; no health metrics were invented.",
}
inventory = {}
report_pages = 8
theme_applied = False
measure_table = "fact_player_fair_value"
local_dir = None if spark is not None else REPO_ROOT / "data" / "gold"

if is_fabric() or spark is not None:
    try:
        import sempy_labs as labs
        from sempy_labs.directlake import generate_direct_lake_semantic_model, check_fallback_reason
        from sempy_labs.tom import connect_semantic_model
        from sempy_labs import report as sl_report
        import sempy.fabric as fabric

        try:
            generate_direct_lake_semantic_model(
                dataset=DATASET,
                tables=[f"dbo.{name}" for name in ALL_GOLD_TABLES],
                source=LAKEHOUSE,
                source_type="Lakehouse",
                source_workspace=WORKSPACE,
                workspace=WORKSPACE,
                use_sql_endpoint=False,
                overwrite=False,
                refresh=False,
            )
            tom_summary["generate"] = "created_or_present"
        except Exception as exc:
            tom_summary["generate"] = f"exists_or_skipped: {type(exc).__name__}: {exc}"

        with connect_semantic_model(dataset=DATASET, readonly=True, workspace=WORKSPACE) as tom:
            have = {logical_table_name(t.Name) for t in tom.model.Tables}
        missing = [name for name in REQUIRED_DIRECT_LAKE_TABLES if name not in have]
        tom_summary["tables_missing_before"] = missing
        labs_add = add_tables_via_labs(
            labs, dataset=DATASET, workspace=WORKSPACE, lakehouse=LAKEHOUSE, missing=missing
        )
        tom_summary["labs_table_add"] = labs_add

        tom_add = {}
        with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
            for name in REQUIRED_DIRECT_LAKE_TABLES:
                tom_add[name] = add_entity_table(tom, name)
            tom_summary["tom_table_add"] = tom_add
            tom_summary.update(upsert_measures(tom, ALL_MEASURES))
            cg_stats = upsert_calculation_group(tom, CALCULATION_GROUP)
            tom_summary.update(cg_stats)
            print("CALCULATION GROUP", cg_stats)
            measure_table = tom_summary.get("home_table") or measure_table
            reconcile = reconcile_delta_to_tom(spark, tom)
            tom_summary["delta_reconcile"] = reconcile
            print("DELTA RECONCILE", reconcile)

        reframe = {"rebound_partitions": []}
        with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
            reframe = reframe_unframed_entity_tables(tom, spark)
            tom_summary["reframe_before_refresh"] = reframe
            print("REFRAME BEFORE REFRESH", reframe)

        # Frame Direct Lake entity partitions so FK columns exist before relationships.
        try:
            tom_summary["refresh"] = wait_for_model_refresh(
                labs, fabric, dataset=DATASET, workspace=WORKSPACE, trigger=True
            )
            print("REFRESH COMPLETE", tom_summary["refresh"])
        except Exception as exc:
            tom_summary["refresh"] = f"error: {type(exc).__name__}: {exc}"
            print("REFRESH WAIT ERROR", tom_summary["refresh"])

        with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
            reframe = reframe_unframed_entity_tables(tom, spark)
            tom_summary["reframe"] = reframe
            print("REFRAME", reframe)
        if reframe.get("rebound_partitions") or reframe.get("columns_added"):
            try:
                tom_summary["refresh_reframe"] = wait_for_model_refresh(
                    labs, fabric, dataset=DATASET, workspace=WORKSPACE, trigger=True
                )
                print("REFRESH REFRAME", tom_summary["refresh_reframe"])
            except Exception as exc:
                tom_summary["refresh_reframe"] = f"error: {type(exc).__name__}: {exc}"
                print("REFRESH REFRAME ERROR", tom_summary["refresh_reframe"])

        with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
            column_sync = ensure_tom_columns_from_delta(tom, spark)
            tom_summary["column_sync"] = column_sync
            print("TOM COLUMNS FROM DELTA", column_sync)
            rel_stats = apply_relationships(tom, STAR_RELATIONSHIPS)
            tom_summary.update(rel_stats)
            print(
                "RELATIONSHIPS ADDED", rel_stats.get("relationships_added"),
                "PRESENT", rel_stats.get("relationships_already_present"),
                "IN_MODEL", rel_stats.get("relationships_in_model"),
            )
            print("RELATIONSHIPS SKIPPED TABLES", rel_stats.get("relationships_skipped_missing_tables"))
            print("RELATIONSHIPS SKIPPED COLUMNS", rel_stats.get("relationships_skipped_missing_columns"))
            print("RELATIONSHIPS ERRORS", rel_stats.get("relationships_errors"))
            tom_summary.update(upsert_measures(tom, ALL_MEASURES))
            inventory = model_inventory(tom)
            measure_table = tom_summary.get("home_table") or measure_table

        with connect_semantic_model(dataset=DATASET, readonly=True, workspace=WORKSPACE) as tom:
            inventory = model_inventory(tom)
            still_missing = required_tables_present(inventory["tables"])
            tom_summary["tables_missing_after"] = still_missing
            tom_summary["live_table_count"] = inventory["table_count"]
            tom_summary["live_measure_count"] = inventory["measure_count"]
            tom_summary["live_relationship_count"] = inventory["relationship_count"]
            print("LIVE MODEL TABLES", inventory["tables"])
            print("LIVE MODEL MEASURES", inventory["measures"])
            print("LIVE MODEL RELATIONSHIPS", inventory["relationship_count"])
            if still_missing:
                raise RuntimeError(f"Direct Lake still missing tables after bind: {still_missing}")

        bpa_before = run_bpa_counts(labs, dataset=DATASET, workspace=WORKSPACE)
        health["bpa_errors_before"] = bpa_before["bpa_errors"]
        health["bpa_warnings_before"] = bpa_before["bpa_warnings"]
        health["bpa_info_before"] = bpa_before["bpa_info"]
        health["bpa_rule_rows_before"] = bpa_before["bpa_rule_rows"]
        print("BPA BEFORE HARDENING", bpa_before)

        with connect_semantic_model(dataset=DATASET, readonly=False, workspace=WORKSPACE) as tom:
            hard = harden_model(tom)
            tom_summary.update(hard)
            print("TOM HARDENING", hard)

        bpa_after = run_bpa_counts(labs, dataset=DATASET, workspace=WORKSPACE)
        health["bpa_errors"] = bpa_after["bpa_errors"]
        health["bpa_warnings"] = bpa_after["bpa_warnings"]
        health["bpa_info"] = bpa_after["bpa_info"]
        health["bpa_rule_rows"] = bpa_after["bpa_rule_rows"]
        print("BPA AFTER HARDENING", bpa_after)

        vp = measure_vertipaq_size(labs, fabric, dataset=DATASET, workspace=WORKSPACE)
        health["vertipaq_total_size_bytes"] = vp.get("vertipaq_total_size_bytes")
        health["vertipaq_method"] = vp.get("vertipaq_method")
        health["vertipaq_error"] = vp.get("vertipaq_error")
        print("VertiPaq bytes", health["vertipaq_total_size_bytes"], "method", health["vertipaq_method"])
        if vp.get("vertipaq_error"):
            print("VertiPaq notes", vp.get("vertipaq_error"))

        fallback = check_fallback_reason(dataset=DATASET, workspace=WORKSPACE)
        health["direct_lake_fallback_tables"] = fallback_table_count(fallback)
        print("Direct Lake fallback tables", health["direct_lake_fallback_tables"])

        health["status"] = "completed" if health.get("vertipaq_total_size_bytes") is not None else "completed_vertipaq_unmeasured"
        health["notes"] = "BPA / VertiPaq / Direct Lake checks executed in Fabric after refresh wait; values are from this run."
        tom_summary["status"] = "completed"
    except Exception as exc:
        tom_summary["status"] = "error"
        tom_summary["error"] = str(exc)
        health["status"] = "error"
        health["notes"] = str(exc)
        print("CELL5 CORE ERROR", type(exc).__name__, exc)

    try:
        import sempy_labs as labs  # noqa: F401
        from sempy_labs.tom import connect_semantic_model
        from sempy_labs import report as sl_report
        import sempy.fabric as fabric

        with connect_semantic_model(dataset=DATASET, readonly=True, workspace=WORKSPACE) as tom:
            cols, meas = catalog_from_tom(tom)
            if not inventory:
                inventory = model_inventory(tom)
            measure_table = tom_summary.get("home_table") or measure_table
        report_json = build_showcase_report(measure_table=measure_table)
        missing_refs = validate_report_refs(report_json, table_columns=cols, table_measures=meas)
        tom_summary["report_missing_refs"] = missing_refs
        if missing_refs:
            print("REPORT MISSING REFS", missing_refs[:20])
        report_pages = len(report_json["sections"])
        theme_json, theme_path = load_dark_first_theme(REPO_ROOT)
        report_json = attach_theme_to_reportjson(report_json, theme_json)
        existing = fabric.list_reports(workspace=WORKSPACE)["Name"].tolist()
        try:
            if SHOWCASE_REPORT in existing and hasattr(sl_report, "update_report_from_reportjson"):
                try:
                    sl_report.update_report_from_reportjson(
                        report=SHOWCASE_REPORT,
                        report_json=report_json,
                        workspace=WORKSPACE,
                        theme_json=theme_json,
                    )
                except TypeError:
                    sl_report.update_report_from_reportjson(
                        report=SHOWCASE_REPORT, report_json=report_json, workspace=WORKSPACE
                    )
            else:
                sl_report.create_report_from_reportjson(
                    report=SHOWCASE_REPORT,
                    dataset=DATASET,
                    report_json=report_json,
                    theme_json=theme_json,
                    workspace=WORKSPACE,
                )
        except Exception as exc:
            tom_summary["report_update_error"] = f"{type(exc).__name__}: {exc}"
            print("REPORT UPDATE ERROR", tom_summary["report_update_error"])
        theme_result = apply_dark_first_theme(
            sl_report,
            report=SHOWCASE_REPORT,
            workspace=WORKSPACE,
            theme=theme_json,
            theme_path=theme_path,
            report_json=report_json,
            dataset=DATASET,
            fabric=fabric,
            labs=labs,
        )
        theme_applied = bool(theme_result.get("theme_applied"))
        tom_summary["theme"] = theme_result
        print("THEME", theme_result)
        tom_summary["report_status"] = "updated" if theme_applied else "error"
        if not theme_applied:
            tom_summary["report_error"] = theme_result.get("theme_notes") or "theme was not applied"
        print("REPORT PAGES", report_pages, "theme_applied", theme_applied)
    except Exception as exc:
        tom_summary["report_status"] = "error"
        tom_summary["report_error"] = str(exc)
        print("REPORT ERROR", type(exc).__name__, exc)
else:
    report_json = build_showcase_report(measure_table=measure_table)
    report_pages = len(report_json["sections"])

gold_model_health = pd.DataFrame([health])
write_delta_table(gold_model_health, "gold_model_health", spark=spark, local_dir=local_dir)
print(tom_summary)
print(health)"""
    ),
    code(
        """SPRINT_METRICS_09 = json_safe({
    "notebook": "09_semantic_model_expansion",
    "run_ts": utc_now(),
    "report_pages": report_pages,
    "theme_applied": theme_applied,
    "measure_table": measure_table,
    "tom": tom_summary,
    "live_tables": inventory.get("tables"),
    "live_table_count": inventory.get("table_count"),
    "live_measure_count": inventory.get("measure_count"),
    "live_relationship_count": inventory.get("relationship_count"),
    "relationships_added": tom_summary.get("relationships_added"),
    "relationships_already_present": tom_summary.get("relationships_already_present"),
    "bpa_errors_before": health.get("bpa_errors_before"),
    "bpa_warnings_before": health.get("bpa_warnings_before"),
    "bpa_info_before": health.get("bpa_info_before"),
    "bpa_rule_rows_before": health.get("bpa_rule_rows_before"),
    "bpa_errors": health.get("bpa_errors"),
    "bpa_warnings": health.get("bpa_warnings"),
    "bpa_info": health.get("bpa_info"),
    "bpa_rule_rows": health.get("bpa_rule_rows"),
    "direct_lake_fallback_tables": health.get("direct_lake_fallback_tables"),
    "vertipaq_total_size_bytes": health.get("vertipaq_total_size_bytes"),
    "vertipaq_method": health.get("vertipaq_method"),
    "status": health.get("status"),
})
print("SPRINT_METRICS_09")
print(json.dumps(SPRINT_METRICS_09, indent=2))
write_delta_table(sprint_metrics_frame("09_semantic_model_expansion", SPRINT_METRICS_09), "gold_sprint_metrics", spark=spark, local_dir=local_dir)"""
    ),
]


def ensure_bootstrap_in_05() -> None:
    """Keep the live-verified 05 notebook, but refresh its lakehouse clone bootstrap."""
    path = NOTEBOOK_DIR / "05_sempy_labs_governance.ipynb"
    payload = json.loads(path.read_text(encoding="utf-8"))
    bootstrap_cell = code(BOOTSTRAP_CODE)
    existing = None
    for index, cell in enumerate(payload["cells"]):
        source = "".join(cell.get("source") or [])
        if "_dest = _files / \"moneyball-fabric\"" in source or "_EXPECTED_BUILD_ID" in source:
            existing = index
            break
    if existing is None:
        insert_at = 1
        for index, cell in enumerate(payload["cells"]):
            source = "".join(cell.get("source") or [])
            if source.strip().startswith("%pip"):
                insert_at = index + 1
                break
        payload["cells"].insert(insert_at, bootstrap_cell)
    else:
        payload["cells"][existing] = bootstrap_cell
    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"updated bootstrap in {path}")


def main() -> None:
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    write("01_bronze_ingest.ipynb", NB01)
    write("02_silver_transform.ipynb", NB02)
    write("03_gold_star_schema.ipynb", NB03)
    write("04_ml_fair_value_models.ipynb", NB04)
    write("06_extended_data.ipynb", NB06)
    write("07_advanced_ml.ipynb", NB07)
    write("08_data_quality.ipynb", NB08)
    write("09_semantic_model_expansion.ipynb", NB09)
    # notebooks/05_sempy_labs_governance.ipynb is the live Fabric-verified notebook.
    # Do not regenerate it here; only refresh the bootstrap cell.
    ensure_bootstrap_in_05()


if __name__ == "__main__":
    main()
