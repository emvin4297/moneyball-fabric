#!/usr/bin/env python3
"""Compute sprint metrics from a local CC0 landing directory. Never invents numbers."""

from __future__ import annotations

import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moneyball_fabric.advanced_ml import available_regressors, compare_regressors
from moneyball_fabric.config import ANALYTICAL_COMPETITION_IDS, SNAPSHOT_CUTOFF
from moneyball_fabric.dq import run_gold_quality_suite
from moneyball_fabric.extended import build_extended_pipeline
from moneyball_fabric.features import add_lagged_season_features, model_ready_frame
from moneyball_fabric.gold import build_gold_star_schema
from moneyball_fabric.metrics import json_safe
from moneyball_fabric.similarity import find_replacements
from moneyball_fabric.silver import build_silver_tables
from moneyball_fabric.splits import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VALID, assert_no_temporal_leakage, temporal_split

LANDING = Path("/tmp/moneyball-r2")
OUT = ROOT / "docs" / "local_sprint_metrics.json"


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(gzip.open(LANDING / f"{name}.csv.gz"), low_memory=False)


def main() -> None:
    started = datetime.now(UTC).replace(microsecond=0).isoformat()
    bronze = {
        "competitions": load("competitions"),
        "clubs": load("clubs"),
        "players": load("players"),
        "player_valuations": load("player_valuations"),
        "transfers": load("transfers"),
        "appearances": load("appearances"),
        "games": load("games"),
        "club_games": load("club_games"),
    }
    bronze_counts = {k: int(len(v)) for k, v in bronze.items()}
    print("bronze", bronze_counts)

    present_second_tier = sorted(
        {
            cid
            for frame in (bronze["games"], bronze["competitions"], bronze["clubs"])
            for cid in frame.get("competition_id", frame.get("domestic_competition_id", pd.Series(dtype=str)))
            .dropna()
            .astype(str)
            if cid in {"L2", "GB2", "ES2", "IT2", "FR2", "NL2", "PO2"}
        }
    )

    silver_top5 = build_silver_tables(bronze, top5_only=True)
    gold_top5 = build_gold_star_schema(silver_top5)
    pipeline = build_extended_pipeline(bronze, competition_ids=ANALYTICAL_COMPETITION_IDS)
    silver = pipeline["silver"]
    gold = pipeline["gold"]
    print("extended gold", {k: int(len(v)) for k, v in gold.items() if hasattr(v, "__len__")})

    featured = add_lagged_season_features(
        silver["silver_player_valuations"], silver["silver_player_season_stats"]
    )
    ready = model_ready_frame(featured)
    splits = temporal_split(ready)
    assert_no_temporal_leakage(splits)
    print("model-ready", {k: int(len(v)) for k, v in splits.items()})

    comparison, fitted = compare_regressors(
        splits[SPLIT_TRAIN],
        {SPLIT_VALID: splits[SPLIT_VALID], SPLIT_TEST: splits[SPLIT_TEST]},
        n_estimators=200,
        random_state=42,
    )
    print(comparison)

    latest = ready.sort_values(["player_id", "date"]).groupby("player_id", as_index=False).tail(1)
    latest["fair_value_tree_eur"] = latest["market_value_in_eur"]
    best = comparison.loc[
        (comparison["split_name"] == SPLIT_TEST) & (comparison["status"] == "ok")
    ].sort_values("r2_log", ascending=False)
    best_name = None if best.empty else str(best.iloc[0]["model_name"])
    if best_name and best_name in fitted:
        from moneyball_fabric.features import design_matrix
        import numpy as np

        pack = fitted[best_name]
        x_all, _, _ = design_matrix(latest, dummy_columns=pack["dummy_columns"], include_interactions=True)
        latest["fair_value_tree_eur"] = np.exp(pack["model"].predict(x_all[pack["feature_names"]]))
    similarity = find_replacements(latest, k=5, min_minutes=450, max_targets=1200)
    print("similarity", len(similarity))

    dq = run_gold_quality_suite({**gold_top5, **{k: v for k, v in gold.items() if hasattr(v, "columns")}})
    payload = {
        "computed_locally_from": "CC0 dcaribou/transfermarkt-datasets via Cloudflare R2",
        "landing_dir": str(LANDING),
        "run_started_utc": started,
        "run_finished_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "snapshot_cutoff": SNAPSHOT_CUTOFF["label"],
        "bronze_row_counts": bronze_counts,
        "second_tier_competition_ids_present": present_second_tier,
        "second_source": "none_cc0_transfermarkt_only",
        "silver_top5_row_counts": {k: int(len(v)) for k, v in silver_top5.items() if k.startswith("silver_")},
        "silver_analytical_row_counts": {k: int(len(v)) for k, v in silver.items() if k.startswith("silver_")},
        "gold_extended_row_counts": {k: int(len(v)) for k, v in gold.items() if hasattr(v, "__len__") and not k.startswith("silver_")},
        "roi_summary": pipeline["roi_summary"],
        "age_curves": gold["dim_age_curve"].to_dict(orient="records") if not gold["dim_age_curve"].empty else [],
        "model_ready_split_rows": {k: int(len(v)) for k, v in splits.items()},
        "model_comparison": comparison.to_dict(orient="records"),
        "best_test_model": best_name,
        "similarity_rows": int(len(similarity)),
        "similarity_mean_score": None
        if similarity.empty
        else float(similarity["similarity_score"].mean()),
        "dq_n_checks": int(len(dq)),
        "dq_n_failed": int((~dq["success"]).sum()) if not dq.empty else 0,
        "league_strength": gold["dim_league_tier"][
            ["competition_id", "league_name", "tier_group", "league_strength_index", "n_valuations"]
        ].to_dict(orient="records")
        if "league_strength_index" in gold["dim_league_tier"].columns
        else [],
        "backends": available_regressors(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(json_safe(payload), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
