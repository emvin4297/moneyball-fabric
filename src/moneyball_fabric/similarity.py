"""Moneyball Replacement Finder: cosine kNN over normalised performance + profile."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

SIMILARITY_NUMERIC = (
    "age",
    "minutes_lag",
    "goals_per90_lag",
    "assists_per90_lag",
    "appearance_share_lag",
    "international_caps",
    "height_in_cm",
    "league_strength_index",
    "availability_rate_lag",
    "age_vs_peak",
)


def _numeric_matrix(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    work = pd.DataFrame(index=frame.index)
    for col in columns:
        if col in frame.columns:
            work[col] = pd.to_numeric(frame[col], errors="coerce")
        else:
            work[col] = 0.0
    return work.fillna(0.0)


def build_similarity_matrix(
    frame: pd.DataFrame,
    *,
    numeric_cols: tuple[str, ...] = SIMILARITY_NUMERIC,
) -> tuple[np.ndarray, StandardScaler, list[str]]:
    numeric = _numeric_matrix(frame, numeric_cols)
    pos = pd.get_dummies(frame["position"].fillna("Unknown"), prefix="position", dtype=float)
    matrix = pd.concat([numeric.reset_index(drop=True), pos.reset_index(drop=True)], axis=1)
    scaler = StandardScaler()
    scaled = scaler.fit_transform(matrix.to_numpy())
    return scaled, scaler, list(matrix.columns)


def cosine_similarity_row(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def find_replacements(
    snapshot: pd.DataFrame,
    *,
    k: int = 5,
    search_k: int = 40,
    min_minutes: float = 450.0,
    market_col: str = "market_value_in_eur",
    fair_col: str = "fair_value_tree_eur",
    player_col: str = "player_id",
    max_targets: int | None = 2500,
) -> pd.DataFrame:
    """Top-k cheaper similar players per target (cosine kNN on scaled features).

    A candidate is cheaper when its listed market value is strictly below the
    target. Similarity is cosine on z-scored performance + profile features.
    Fair-value gap = target fair value − candidate fair value (positive means
    the target models higher than the cheaper peer).
    """
    work = snapshot.copy().reset_index(drop=True)
    if min_minutes and "minutes_lag" in work.columns:
        minutes = pd.to_numeric(work["minutes_lag"], errors="coerce").fillna(0)
        work = work.loc[minutes >= min_minutes].reset_index(drop=True)
    work[market_col] = pd.to_numeric(work[market_col], errors="coerce")
    work = work.dropna(subset=[player_col, market_col]).reset_index(drop=True)
    if work.empty or len(work) < 2:
        return pd.DataFrame()

    if max_targets is not None and len(work) > max_targets:
        work = work.sort_values(market_col, ascending=False).head(max_targets).reset_index(drop=True)

    scaled, _, _ = build_similarity_matrix(work)
    n_neighbors = min(search_k + 1, len(work))
    nn = NearestNeighbors(n_neighbors=n_neighbors, metric="cosine")
    nn.fit(scaled)
    distances, indices = nn.kneighbors(scaled)

    name_col = next((c for c in ("name", "player_name") if c in work.columns), None)
    records: list[dict] = []
    for i in range(len(work)):
        target = work.iloc[i]
        target_mv = float(target[market_col])
        target_fair = float(pd.to_numeric(pd.Series([target.get(fair_col)]), errors="coerce").iloc[0] or np.nan)
        rank = 0
        for dist, j in zip(distances[i], indices[i], strict=False):
            if j == i:
                continue
            cand = work.iloc[int(j)]
            cand_mv = float(cand[market_col])
            if not np.isfinite(cand_mv) or cand_mv >= target_mv:
                continue
            similarity = 1.0 - float(dist)
            cand_fair = float(pd.to_numeric(pd.Series([cand.get(fair_col)]), errors="coerce").iloc[0] or np.nan)
            rank += 1
            records.append(
                {
                    "target_player_id": int(target[player_col]),
                    "similar_player_id": int(cand[player_col]),
                    "rank": rank,
                    "similarity_score": similarity,
                    "target_market_value_eur": target_mv,
                    "similar_market_value_eur": cand_mv,
                    "market_value_gap_eur": target_mv - cand_mv,
                    "target_fair_value_eur": target_fair,
                    "similar_fair_value_eur": cand_fair,
                    "fair_value_gap_eur": target_fair - cand_fair
                    if np.isfinite(target_fair) and np.isfinite(cand_fair)
                    else np.nan,
                    "target_position": target.get("position"),
                    "similar_position": cand.get("position"),
                    "target_league": target.get("league") or target.get("competition_id"),
                    "similar_league": cand.get("league") or cand.get("competition_id"),
                    "target_name": None if name_col is None else target.get(name_col),
                    "similar_name": None if name_col is None else cand.get(name_col),
                }
            )
            if rank >= k:
                break
    return pd.DataFrame.from_records(records)


def fill_similarity_player_names(similarity: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Fill target_name / similar_name from dim_player without inventing labels."""
    out = similarity.copy()
    if "target_name" not in out.columns:
        out["target_name"] = pd.NA
    if "similar_name" not in out.columns:
        out["similar_name"] = pd.NA
    if players is None or players.empty or "player_id" not in players.columns:
        return out
    name_col = next((c for c in ("name", "player_name") if c in players.columns), None)
    if name_col is None:
        return out
    lookup: dict[int, str] = {}
    ids = pd.to_numeric(players["player_id"], errors="coerce")
    for pid, name in zip(ids, players[name_col], strict=False):
        if pd.isna(pid) or pd.isna(name):
            continue
        label = str(name).strip()
        if not label or label.lower() in {"none", "nan"}:
            continue
        lookup[int(pid)] = label

    def _fill(id_col: str, name_out: str) -> None:
        current = out[name_out]
        blank = current.isna() | (current.astype(str).str.strip() == "") | (
            current.astype(str).str.lower().isin({"none", "nan"})
        )
        if id_col not in out.columns:
            return
        mapped = pd.to_numeric(out[id_col], errors="coerce").map(
            lambda value: lookup.get(int(value)) if pd.notna(value) else pd.NA
        )
        out[name_out] = current.where(~blank, mapped)

    _fill("target_player_id", "target_name")
    _fill("similar_player_id", "similar_name")
    return out


def ensure_similarity_names_from_players(spark: Any) -> dict[str, Any]:
    """09 helper: populate empty similarity name columns from dim_player."""
    from moneyball_fabric.lakehouse import (
        align_frame_to_existing_table,
        read_spark_table_as_pandas,
        table_exists,
        write_delta_table,
    )

    if spark is None or not table_exists(spark, "fact_player_similarity") or not table_exists(
        spark, "dim_player"
    ):
        return {"status": "skipped", "reason": "similarity or dim_player unavailable"}
    try:
        similarity = read_spark_table_as_pandas(spark, "fact_player_similarity")
        players = read_spark_table_as_pandas(spark, "dim_player")
        filled = fill_similarity_player_names(similarity, players)
        before_t = (
            similarity["target_name"].notna().sum() if "target_name" in similarity.columns else 0
        )
        before_s = (
            similarity["similar_name"].notna().sum() if "similar_name" in similarity.columns else 0
        )
        after_t = filled["target_name"].notna().sum()
        after_s = filled["similar_name"].notna().sum()
        if int(after_t) <= int(before_t) and int(after_s) <= int(before_s):
            return {
                "status": "present",
                "target_name_non_null": int(after_t),
                "similar_name_non_null": int(after_s),
                "rows": int(len(filled)),
            }
        filled = align_frame_to_existing_table(filled, "fact_player_similarity", spark=spark)
        write_delta_table(filled, "fact_player_similarity", spark=spark)
        return {
            "status": "updated",
            "target_name_non_null": int(after_t),
            "similar_name_non_null": int(after_s),
            "rows": int(len(filled)),
        }
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
