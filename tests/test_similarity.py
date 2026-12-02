import numpy as np
import pandas as pd

from moneyball_fabric.similarity import cosine_similarity_row, find_replacements


def test_cosine_similarity_identical_and_orthogonal():
    a = np.array([1.0, 0.0])
    b = np.array([1.0, 0.0])
    c = np.array([0.0, 1.0])
    assert abs(cosine_similarity_row(a, b) - 1.0) < 1e-9
    assert abs(cosine_similarity_row(a, c)) < 1e-9


def test_replacement_finder_returns_cheaper_similar_players():
    snapshot = pd.DataFrame(
        {
            "player_id": [1, 2, 3, 4],
            "name": ["Target", "CheapTwin", "Expensive", "Other"],
            "position": ["Attack", "Attack", "Attack", "Midfield"],
            "age": [24.0, 24.5, 24.2, 30.0],
            "minutes_lag": [2000.0, 1980.0, 2010.0, 900.0],
            "goals_per90_lag": [0.5, 0.48, 0.51, 0.1],
            "assists_per90_lag": [0.2, 0.21, 0.19, 0.3],
            "appearance_share_lag": [0.9, 0.88, 0.91, 0.5],
            "international_caps": [10, 9, 11, 2],
            "height_in_cm": [180, 181, 179, 175],
            "league_strength_index": [1.0, 0.85, 1.0, 0.7],
            "market_value_in_eur": [20_000_000, 8_000_000, 25_000_000, 3_000_000],
            "fair_value_tree_eur": [18_000_000, 9_000_000, 22_000_000, 4_000_000],
            "league": ["GB1", "NL1", "GB1", "BE1"],
        }
    )
    out = find_replacements(snapshot, k=2, search_k=4, min_minutes=0, max_targets=None)
    assert not out.empty
    target = out[out["target_player_id"] == 1]
    assert not target.empty
    assert (target["similar_market_value_eur"] < target["target_market_value_eur"]).all()
    assert target["rank"].min() == 1
    assert target.iloc[0]["similar_player_id"] == 2
    assert target.iloc[0]["similarity_score"] > 0.5
