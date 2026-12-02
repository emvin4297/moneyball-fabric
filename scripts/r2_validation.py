#!/usr/bin/env python3
"""Live R2 snapshot validation. Reads csv.gz from a landing dir (default /tmp/moneyball-r2).

Does not write anything into the git working tree except via stdout/JSON under /tmp.
"""

from __future__ import annotations

import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moneyball_fabric.config import BRONZE_TABLES, SNAPSHOT_CUTOFF, TOP5_LEAGUES
from moneyball_fabric.features import add_lagged_season_features, model_ready_frame
from moneyball_fabric.gold import build_gold_star_schema
from moneyball_fabric.ingest import fetch_headers, table_url
from moneyball_fabric.ols import train_ols
from moneyball_fabric.quality import assert_fee_coding, assert_top5_scope
from moneyball_fabric.silver import build_silver_tables
from moneyball_fabric.splits import (
    SPLIT_TEST,
    SPLIT_TRAIN,
    SPLIT_VALID,
    assert_no_temporal_leakage,
    temporal_split,
)
from moneyball_fabric.trees import log_split_metrics, train_tree
from moneyball_fabric.valuation import (
    build_fair_value_table,
    evaluate_paid_transfers,
    residual_log_std,
)

LANDING = Path("/tmp/moneyball-r2")
OUT = LANDING / "validation_results.json"
PIPELINE_TABLES = (
    "competitions",
    "clubs",
    "players",
    "player_valuations",
    "transfers",
    "appearances",
    "games",
)


def count_csv_gz_rows(path: Path) -> int:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return sum(1 for _ in handle) - 1


def load_table(name: str) -> pd.DataFrame:
    path = LANDING / f"{name}.csv.gz"
    return pd.read_csv(path, low_memory=False)


def missing_fk(fact: pd.DataFrame, col: str, dim: pd.DataFrame, dim_col: str) -> int:
    if col not in fact.columns:
        return 0
    keys = pd.to_numeric(fact[col], errors="coerce").dropna()
    valid = set(pd.to_numeric(dim[dim_col], errors="coerce").dropna().astype("int64"))
    return int((~keys.astype("int64").isin(valid)).sum())


def missing_fk_str(fact: pd.DataFrame, col: str, dim: pd.DataFrame, dim_col: str) -> int:
    if col not in fact.columns:
        return 0
    keys = fact[col].dropna().astype(str)
    valid = set(dim[dim_col].dropna().astype(str))
    return int((~keys.isin(valid)).sum())


def main() -> None:
    started = datetime.now(UTC).replace(microsecond=0).isoformat()
    bronze_counts = {}
    bronze_meta = []
    for name in BRONZE_TABLES:
        path = LANDING / f"{name}.csv.gz"
        if not path.exists():
            raise FileNotFoundError(path)
        rows = count_csv_gz_rows(path)
        bronze_counts[name] = rows
        http = fetch_headers(table_url(name))
        bronze_meta.append(
            {
                "table_name": name,
                "source_url": table_url(name),
                "etag": http.get("etag"),
                "last_modified": http.get("last_modified"),
                "content_length": http.get("content_length"),
                "row_count": rows,
                "snapshot_cutoff": SNAPSHOT_CUTOFF["label"],
                "status_code": http.get("status_code"),
            }
        )
        print(f"bronze {name}: {rows:,}  etag={http.get('etag')}  last_modified={http.get('last_modified')}")

    bronze = {name: load_table(name) for name in PIPELINE_TABLES}
    for name, frame in bronze.items():
        if len(frame) != bronze_counts[name]:
            raise AssertionError(f"{name} pandas rows {len(frame)} != gzip count {bronze_counts[name]}")

    print("building silver…")
    silver = build_silver_tables(bronze, top5_only=True)
    assert_fee_coding(silver["silver_transfers"])
    assert_top5_scope(silver["silver_games"], "competition_id")
    assert_top5_scope(silver["silver_appearances"], "competition_id")
    assert_top5_scope(silver["silver_player_valuations"], "player_club_domestic_competition_id")

    fee_counts = silver["silver_transfers"]["fee_class"].value_counts(dropna=False).to_dict()
    fee_counts = {str(k): int(v) for k, v in fee_counts.items()}
    summer_flags = int(silver["silver_transfers"]["is_incomplete_summer_2026"].sum())
    silver_counts = {k: int(len(v)) for k, v in silver.items() if k.startswith("silver_")}
    print("silver", silver_counts)
    print("fee_class", fee_counts, "summer2026_flags", summer_flags)

    print("building gold…")
    gold = build_gold_star_schema(silver)
    gold_counts = {k: int(len(v)) for k, v in gold.items()}
    print("gold", gold_counts)

    integrity = {
        "fact_player_valuation.player_id_orphans": missing_fk(
            gold["fact_player_valuation"], "player_id", gold["dim_player"], "player_id"
        ),
        "fact_player_valuation.club_id_orphans": missing_fk(
            gold["fact_player_valuation"], "club_id", gold["dim_club"], "club_id"
        ),
        "fact_player_valuation.competition_id_orphans": missing_fk_str(
            gold["fact_player_valuation"], "competition_id", gold["dim_competition"], "competition_id"
        ),
        "fact_transfer.player_id_orphans": missing_fk(
            gold["fact_transfer"], "player_id", gold["dim_player"], "player_id"
        ),
        "fact_transfer.from_club_id_orphans": missing_fk(
            gold["fact_transfer"], "from_club_id", gold["dim_club"], "club_id"
        ),
        "fact_transfer.to_club_id_orphans": missing_fk(
            gold["fact_transfer"], "to_club_id", gold["dim_club"], "club_id"
        ),
        "fact_player_season_stats.player_id_orphans": missing_fk(
            gold["fact_player_season_stats"], "player_id", gold["dim_player"], "player_id"
        ),
        "fact_player_season_stats.club_id_orphans": missing_fk(
            gold["fact_player_season_stats"], "club_id", gold["dim_club"], "club_id"
        ),
        "fact_player_season_stats.competition_id_orphans": missing_fk_str(
            gold["fact_player_season_stats"], "competition_id", gold["dim_competition"], "competition_id"
        ),
    }
    print("integrity", integrity)
    if any(v > 0 for v in integrity.values()):
        raise AssertionError(f"referential integrity failures: {integrity}")

    print("features + split…")
    featured = add_lagged_season_features(
        silver["silver_player_valuations"], silver["silver_player_season_stats"]
    )
    ready = model_ready_frame(featured)
    splits = temporal_split(ready)
    assert_no_temporal_leakage(splits)
    split_sizes = {k: int(len(v)) for k, v in splits.items()}
    print("model-ready splits", split_sizes)

    print("training OLS…")
    ols = train_ols(splits[SPLIT_TRAIN])
    print("OLS n", ols.n_obs, "peak_age", ols.peak_age, "r2_train", ols.r2)

    print("training LightGBM…")
    tree = train_tree(splits[SPLIT_TRAIN], include_interactions=True, random_state=42)
    print("tree backend", tree.backend)

    ols_std = residual_log_std(
        splits[SPLIT_TRAIN]["log_market_value"].to_numpy(),
        ols.predict_log(splits[SPLIT_TRAIN]),
    )
    tree_std = residual_log_std(
        splits[SPLIT_TRAIN]["log_market_value"].to_numpy(),
        tree.predict_log(splits[SPLIT_TRAIN]),
    )

    metrics = {"ols": {}, "tree": {}}
    for split_name, part in splits.items():
        metrics["ols"][split_name] = log_split_metrics(
            part["log_market_value"].to_numpy(), ols.predict_log(part)
        )
        metrics["tree"][split_name] = log_split_metrics(
            part["log_market_value"].to_numpy(), tree.predict_log(part)
        )
        print(split_name, "ols", metrics["ols"][split_name], "tree", metrics["tree"][split_name])

    print("scoring test set + SHAP…")
    test_scored = build_fair_value_table(
        splits[SPLIT_TEST],
        ols,
        tree,
        ols_log_std=ols_std,
        tree_log_std=tree_std,
        model_version="r2-validation",
        compute_shap=True,
    )
    shap_cols = [c for c in tree.feature_names]
    # Global mean |SHAP| on the test design matrix
    from moneyball_fabric.features import design_matrix
    from moneyball_fabric.trees import _shap_values

    x_test, _, _ = design_matrix(
        splits[SPLIT_TEST], dummy_columns=tree.dummy_columns, include_interactions=True
    )
    x_test = x_test[tree.feature_names]
    shap_values = _shap_values(tree.model, tree.backend, x_test)
    if shap_values is None:
        raise RuntimeError("SHAP values were not produced")
    mean_abs = np.mean(np.abs(shap_values), axis=0)
    order = np.argsort(-mean_abs)[:5]
    top_shap = [
        {"rank": int(i + 1), "feature": tree.feature_names[idx], "mean_abs_shap": float(mean_abs[idx])}
        for i, idx in enumerate(order)
    ]
    print("top SHAP", top_shap)

    players = (
        silver["silver_players"][["player_id", "name", "current_club_name"]]
        .drop_duplicates("player_id")
        .rename(columns={"name": "player_name", "current_club_name": "snapshot_club_name"})
    )
    clubs = silver["silver_clubs_all"][["club_id", "name"]].drop_duplicates("club_id").rename(
        columns={"name": "valuation_club_name"}
    )
    test_scored = test_scored.drop(columns=["name"], errors="ignore").merge(
        players, on="player_id", how="left"
    )
    if "club_id" in test_scored.columns:
        test_scored = test_scored.merge(clubs, on="club_id", how="left")
    latest = (
        test_scored.sort_values(["player_id", "date"])
        .groupby("player_id", as_index=False)
        .tail(1)
    )
    enough = latest[latest["minutes_lag"] >= 900].copy()
    undervalued = enough.sort_values("undervalued_zscore", ascending=False).head(5)
    overvalued = enough.sort_values("undervalued_zscore", ascending=True).head(5)

    def player_row(row: pd.Series) -> dict:
        return {
            "player_id": int(row["player_id"]),
            "name": None if pd.isna(row.get("player_name")) else str(row["player_name"]),
            "club": (
                str(row["valuation_club_name"])
                if "valuation_club_name" in row.index and pd.notna(row["valuation_club_name"])
                else (
                    None
                    if pd.isna(row.get("snapshot_club_name"))
                    else str(row.get("snapshot_club_name"))
                )
            ),
            "position": str(row["position"]),
            "league": str(row["league"]),
            "league_name": TOP5_LEAGUES.get(str(row["league"]), str(row["league"])),
            "age": round(float(row["age"]), 1),
            "minutes_lag": float(row["minutes_lag"]),
            "date": str(pd.Timestamp(row["date"]).date()),
            "market_value_eur": float(row["market_value_in_eur"]),
            "fair_value_tree_eur": float(row["fair_value_tree_eur"]),
            "fair_value_ols_eur": float(row["fair_value_ols_eur"]),
            "valuation_gap_tree_eur": float(row["valuation_gap_tree_eur"]),
            "valuation_gap_tree_pct": float(row["valuation_gap_tree_pct"]),
            "undervalued_zscore": float(row["undervalued_zscore"]),
            "shap_driver_1": None if pd.isna(row.get("shap_driver_1")) else str(row["shap_driver_1"]),
        }

    undervalued_examples = [player_row(r) for _, r in undervalued.iterrows()]
    overvalued_examples = [player_row(r) for _, r in overvalued.iterrows()]
    print("undervalued", undervalued_examples)
    print("overvalued", overvalued_examples)

    print("paid transfer eval…")
    all_scored = build_fair_value_table(
        pd.concat([splits[SPLIT_TRAIN], splits[SPLIT_VALID], splits[SPLIT_TEST]], ignore_index=True),
        ols,
        tree,
        ols_log_std=ols_std,
        tree_log_std=tree_std,
        model_version="r2-validation",
        compute_shap=False,
    )
    paid = evaluate_paid_transfers(silver["silver_transfers"], all_scored)
    # Prefer 2024/25–2025/26 paid moves with a joined fair value
    paid = paid.copy()
    if not paid.empty:
        paid["transfer_year"] = pd.to_datetime(paid["transfer_date"]).dt.year
        recent = paid[
            (paid["transfer_date"] >= "2024-07-01")
            & (paid["transfer_fee"] >= 5_000_000)
            & (~paid["is_incomplete_summer_2026"].fillna(False))
        ].copy()
        if recent.empty:
            recent = paid[paid["transfer_fee"] >= 5_000_000].copy()
        recent = recent.merge(players, on="player_id", how="left", suffixes=("", "_dim"))
        recent["abs_surplus_pct"] = recent["transfer_surplus_pct"].abs()
        sample = recent.sort_values("abs_surplus_pct", ascending=False).head(8)
        # pick 3 diverse examples: largest underpay, largest overpay, closest
        underpay = recent.sort_values("transfer_surplus_eur", ascending=False).head(1)
        overpay = recent.sort_values("transfer_surplus_eur", ascending=True).head(1)
        close = recent.assign(_gap=recent["transfer_surplus_pct"].abs()).sort_values("_gap").head(1)
        picks = pd.concat([underpay, overpay, close], ignore_index=True).drop_duplicates("player_id")
        transfer_examples = []
        for _, row in picks.iterrows():
            transfer_examples.append(
                {
                    "player_id": int(row["player_id"]),
                    "name": None if pd.isna(row.get("name")) else str(row.get("name") or row.get("player_name")),
                    "from_club": str(row.get("from_club_name")),
                    "to_club": str(row.get("to_club_name")),
                    "transfer_date": str(pd.Timestamp(row["transfer_date"]).date()),
                    "transfer_fee_eur": float(row["transfer_fee"]),
                    "fair_value_tree_eur": float(row["fair_value_tree_eur"]),
                    "transfer_surplus_eur": float(row["transfer_surplus_eur"]),
                    "transfer_surplus_pct": float(row["transfer_surplus_pct"]),
                }
            )
    else:
        transfer_examples = []
    print("transfers", transfer_examples)

    league_premiums = []
    for _, row in ols.league_premiums.iterrows():
        league_premiums.append(
            {
                "league": str(row["league"]),
                "league_name": TOP5_LEAGUES.get(str(row["league"]), str(row["league"])),
                "log_premium_vs_gb1": float(row["premium_vs_premier_league_log"]),
                "pct_premium_vs_gb1": float(row["premium_vs_premier_league_pct"]),
                "std_error": None if pd.isna(row["std_error"]) else float(row["std_error"]),
            }
        )

    def _clean_metrics(block: dict) -> dict:
        return {
            split: {k: (None if v != v else float(v)) for k, v in vals.items()}
            for split, vals in block.items()
        }

    payload = {
        "run_started_utc": started,
        "run_finished_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "snapshot_cutoff": {k: str(v) for k, v in SNAPSHOT_CUTOFF.items()},
        "landing_dir": str(LANDING),
        "bronze_row_counts": bronze_counts,
        "bronze_ingest_meta": bronze_meta,
        "silver_row_counts": silver_counts,
        "gold_row_counts": gold_counts,
        "fee_class_counts": fee_counts,
        "incomplete_summer_2026_transfers": summer_flags,
        "referential_integrity_orphans": integrity,
        "model_ready_split_rows": split_sizes,
        "ols": {
            "n_obs_train": ols.n_obs,
            "r2_log_train": float(ols.r2),
            "r2_log_adj_train": float(ols.r2_adj),
            "peak_age": None if ols.peak_age is None else float(ols.peak_age),
            "age_coefficient": float(ols.model.params["age"]),
            "age_sq_coefficient": float(ols.model.params["age_sq"]),
            "age_std_error": float(ols.model.bse["age"]),
            "age_sq_std_error": float(ols.model.bse["age_sq"]),
            "league_premiums": league_premiums,
            "metrics": _clean_metrics(metrics["ols"]),
        },
        "tree": {
            "backend": tree.backend,
            "metrics": _clean_metrics(metrics["tree"]),
            "top_shap_drivers": top_shap,
        },
        "examples": {
            "most_undervalued_test_2025_26": undervalued_examples,
            "most_overvalued_test_2025_26": overvalued_examples,
            "paid_transfers": transfer_examples,
        },
        "paid_transfer_eval_n": 0 if paid is None or paid.empty else int(len(paid)),
    }
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
