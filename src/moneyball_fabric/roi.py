"""Transfer ROI: fee versus market-value delta 12 and 24 months after the move."""

from __future__ import annotations

import numpy as np
import pandas as pd

from moneyball_fabric.fees import FEE_PAID


def _asof_horizon(
    paid: pd.DataFrame,
    valuations: pd.DataFrame,
    *,
    months: int,
    value_name: str,
    date_name: str,
) -> pd.DataFrame:
    horizon = paid.copy()
    horizon["horizon_date"] = horizon["transfer_date"] + pd.DateOffset(months=months)
    horizon = horizon.sort_values("horizon_date", kind="mergesort")
    val = valuations[["player_id", "valuation_date", "market_value_in_eur"]].rename(
        columns={"market_value_in_eur": value_name, "valuation_date": date_name}
    )
    val = val.sort_values(date_name, kind="mergesort")
    merged = pd.merge_asof(
        horizon,
        val,
        left_on="horizon_date",
        right_on=date_name,
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    )
    after_transfer = merged[date_name].isna() | (merged[date_name] > merged["transfer_date"])
    merged.loc[~after_transfer, [value_name, date_name]] = np.nan
    return merged


def build_transfers_roi(
    transfers: pd.DataFrame,
    valuations: pd.DataFrame,
    *,
    horizons_months: tuple[int, ...] = (12, 24),
) -> pd.DataFrame:
    """Paid transfers with market-value follow-up at +12m / +24m and ROI %.

    ROI at horizon h = (MV_h − transfer_fee) / transfer_fee.
    Positive ROI means the listed market value after h months exceeds the fee.
    Follow-up valuations must be strictly after the transfer date.
    """
    paid = transfers.copy()
    if "fee_class" in paid.columns:
        paid = paid[paid["fee_class"] == FEE_PAID]
    else:
        paid = paid[pd.to_numeric(paid["transfer_fee"], errors="coerce") > 0]
    paid["transfer_date"] = pd.to_datetime(paid["transfer_date"], errors="coerce")
    paid["player_id"] = pd.to_numeric(paid["player_id"], errors="coerce")
    paid["transfer_fee"] = pd.to_numeric(paid["transfer_fee"], errors="coerce")
    paid = paid.dropna(subset=["transfer_date", "player_id", "transfer_fee"])
    paid["player_id"] = paid["player_id"].astype("int64")
    paid = paid[paid["transfer_fee"] > 0].copy()
    if paid.empty:
        return paid

    val = valuations.copy()
    date_col = "date" if "date" in val.columns else "valuation_date"
    val["valuation_date"] = pd.to_datetime(val[date_col], errors="coerce")
    val["player_id"] = pd.to_numeric(val["player_id"], errors="coerce")
    val["market_value_in_eur"] = pd.to_numeric(val["market_value_in_eur"], errors="coerce")
    val = val.dropna(subset=["player_id", "valuation_date", "market_value_in_eur"])
    val["player_id"] = val["player_id"].astype("int64")

    keep = [
        c
        for c in (
            "transfer_id",
            "player_id",
            "player_name",
            "transfer_date",
            "transfer_season",
            "season",
            "from_club_id",
            "to_club_id",
            "from_club_name",
            "to_club_name",
            "from_competition_id",
            "to_competition_id",
            "transfer_fee",
            "market_value_in_eur",
            "fee_class",
            "position",
            "age_at_transfer",
            "is_incomplete_summer_2026",
            "is_top5_from",
            "is_top5_to",
            "is_scope_from",
            "is_scope_to",
        )
        if c in paid.columns
    ]
    out = paid[keep].copy()
    if "market_value_in_eur" in out.columns:
        out = out.rename(columns={"market_value_in_eur": "market_value_at_transfer"})

    at_transfer = valuations.copy()
    at_transfer["valuation_date"] = pd.to_datetime(at_transfer[date_col], errors="coerce")
    at_transfer["player_id"] = pd.to_numeric(at_transfer["player_id"], errors="coerce")
    at_transfer = at_transfer.dropna(subset=["player_id", "valuation_date"])
    at_transfer["player_id"] = at_transfer["player_id"].astype("int64")
    at_slim = at_transfer[["player_id", "valuation_date", "market_value_in_eur"]].rename(
        columns={"market_value_in_eur": "mv_asof_transfer", "valuation_date": "valuation_date_asof"}
    )
    at_slim = at_slim.sort_values("valuation_date_asof", kind="mergesort")
    out = out.sort_values("transfer_date", kind="mergesort")
    out = pd.merge_asof(
        out,
        at_slim,
        left_on="transfer_date",
        right_on="valuation_date_asof",
        by="player_id",
        direction="backward",
        allow_exact_matches=True,
    )

    for months in horizons_months:
        tagged = _asof_horizon(
            out[["player_id", "transfer_date"]].assign(_row=np.arange(len(out))),
            val,
            months=months,
            value_name=f"mv_{months}m",
            date_name=f"valuation_date_{months}m",
        )
        tagged = tagged.sort_values("_row")
        out[f"mv_{months}m"] = tagged[f"mv_{months}m"].to_numpy()
        out[f"valuation_date_{months}m"] = tagged[f"valuation_date_{months}m"].to_numpy()
        fee = out["transfer_fee"]
        mv_h = pd.to_numeric(out[f"mv_{months}m"], errors="coerce")
        out[f"delta_{months}m_vs_fee"] = mv_h - fee
        out[f"roi_{months}m_pct"] = np.where(fee > 0, (mv_h - fee) / fee, np.nan)
        if "market_value_at_transfer" in out.columns:
            base = pd.to_numeric(out["market_value_at_transfer"], errors="coerce")
            out[f"delta_{months}m_vs_mv"] = mv_h - base
        elif "mv_asof_transfer" in out.columns:
            base = pd.to_numeric(out["mv_asof_transfer"], errors="coerce")
            out[f"delta_{months}m_vs_mv"] = mv_h - base

    out["date_key"] = pd.to_numeric(
        pd.to_datetime(out["transfer_date"], errors="coerce").dt.strftime("%Y%m%d"),
        errors="coerce",
    ).astype("Int64")
    return out.reset_index(drop=True)


def roi_summary(roi: pd.DataFrame) -> dict[str, float]:
    if roi is None or roi.empty:
        return {"n_paid": 0.0, "n_with_12m": 0.0, "n_with_24m": 0.0}
    return {
        "n_paid": float(len(roi)),
        "n_with_12m": float(roi["mv_12m"].notna().sum()) if "mv_12m" in roi.columns else 0.0,
        "n_with_24m": float(roi["mv_24m"].notna().sum()) if "mv_24m" in roi.columns else 0.0,
        "median_roi_12m": float(pd.to_numeric(roi.get("roi_12m_pct"), errors="coerce").median())
        if "roi_12m_pct" in roi.columns
        else float("nan"),
        "median_roi_24m": float(pd.to_numeric(roi.get("roi_24m_pct"), errors="coerce").median())
        if "roi_24m_pct" in roi.columns
        else float("nan"),
    }
