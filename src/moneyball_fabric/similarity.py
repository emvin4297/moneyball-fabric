"""Moneyball Replacement Finder: cosine kNN over normalised performance + profile."""

from __future__ import annotations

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
