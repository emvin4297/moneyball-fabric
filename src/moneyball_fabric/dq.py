"""Great-Expectations-style PySpark/pandas data-quality checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd


@dataclass
class CheckResult:
    check_name: str
    table_name: str
    column_name: str | None
    success: bool
    n_rows: int
    n_failed: int
    expected: str
    message: str
    run_ts: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _result(
    check_name: str,
    table_name: str,
    column_name: str | None,
    n_rows: int,
    n_failed: int,
    expected: str,
    run_ts: str | None = None,
) -> CheckResult:
    success = n_failed == 0
    return CheckResult(
        check_name=check_name,
        table_name=table_name,
        column_name=column_name,
        success=success,
        n_rows=int(n_rows),
        n_failed=int(n_failed),
        expected=expected,
        message="passed" if success else f"{n_failed} rows failed ({expected})",
        run_ts=run_ts or _now(),
    )


def expect_column_not_null(frame: pd.DataFrame, column: str, table_name: str) -> CheckResult:
    n = len(frame)
    failed = int(frame[column].isna().sum()) if n else 0
    return _result("expect_column_values_to_not_be_null", table_name, column, n, failed, "non-null")


def expect_compound_unique(
    frame: pd.DataFrame, columns: tuple[str, ...], table_name: str
) -> CheckResult:
    n = len(frame)
    if n == 0:
        return _result("expect_compound_columns_to_be_unique", table_name, "+".join(columns), 0, 0, "unique")
    dupes = int(frame.duplicated(list(columns)).sum())
    return _result(
        "expect_compound_columns_to_be_unique",
        table_name,
        "+".join(columns),
        n,
        dupes,
        "unique key",
    )


def expect_column_unique(frame: pd.DataFrame, column: str, table_name: str) -> CheckResult:
    return expect_compound_unique(frame, (column,), table_name)


def expect_column_values_between(
    frame: pd.DataFrame,
    column: str,
    table_name: str,
    *,
    min_value: float | None = None,
    max_value: float | None = None,
    mostly: float = 1.0,
) -> CheckResult:
    values = pd.to_numeric(frame[column], errors="coerce")
    n = int(values.notna().sum())
    mask = pd.Series(True, index=frame.index)
    if min_value is not None:
        mask &= values >= min_value
    if max_value is not None:
        mask &= values <= max_value
    mask |= values.isna()
    failed = int((~mask).sum())
    allowed = int((1.0 - mostly) * max(n, 1))
    n_failed = max(0, failed - allowed)
    bounds = f"[{min_value}, {max_value}]"
    return _result("expect_column_values_to_be_between", table_name, column, n, n_failed, bounds)


def expect_foreign_key(
    fact: pd.DataFrame,
    fact_col: str,
    dim: pd.DataFrame,
    dim_col: str,
    table_name: str,
) -> CheckResult:
    if fact_col not in fact.columns or fact.empty:
        return _result("expect_foreign_key_integrity", table_name, fact_col, len(fact), 0, f"FK {dim_col}")
    keys = fact[fact_col].dropna()
    valid = set(dim[dim_col].dropna().astype(str))
    failed = int((~keys.astype(str).isin(valid)).sum())
    return _result(
        "expect_foreign_key_integrity",
        table_name,
        fact_col,
        len(keys),
        failed,
        f"FK → {dim_col}",
    )


def expect_column_values_in_set(
    frame: pd.DataFrame,
    column: str,
    table_name: str,
    allowed: set[str],
) -> CheckResult:
    values = frame[column].dropna().astype(str)
    failed = int((~values.isin(allowed)).sum())
    return _result(
        "expect_column_values_to_be_in_set",
        table_name,
        column,
        len(values),
        failed,
        f"in {sorted(allowed)[:12]}",
    )


def run_gold_quality_suite(tables: dict[str, pd.DataFrame], run_ts: str | None = None) -> pd.DataFrame:
    """Default Gold suite: nulls, uniqueness, FK integrity, ranges."""
    ts = run_ts or _now()
    results: list[CheckResult] = []

    def stamp(result: CheckResult) -> CheckResult:
        result.run_ts = ts
        return result

    dim_player = tables.get("dim_player", pd.DataFrame())
    dim_club = tables.get("dim_club", pd.DataFrame())
    dim_competition = tables.get("dim_competition", pd.DataFrame())

    if "dim_player" in tables and not dim_player.empty:
        results.append(stamp(expect_column_unique(dim_player, "player_id", "dim_player")))
        results.append(stamp(expect_column_not_null(dim_player, "player_id", "dim_player")))
    if "dim_club" in tables and not dim_club.empty:
        results.append(stamp(expect_column_unique(dim_club, "club_id", "dim_club")))
        results.append(stamp(expect_column_not_null(dim_club, "club_id", "dim_club")))
    if "dim_competition" in tables and not dim_competition.empty:
        results.append(stamp(expect_column_unique(dim_competition, "competition_id", "dim_competition")))

    fv = tables.get("fact_player_valuation")
    if fv is not None and not fv.empty:
        results.append(stamp(expect_compound_unique(fv, ("player_id", "date"), "fact_player_valuation")))
        results.append(stamp(expect_column_not_null(fv, "player_id", "fact_player_valuation")))
        results.append(
            stamp(
                expect_column_values_between(
                    fv, "market_value_in_eur", "fact_player_valuation", min_value=1
                )
            )
        )
        age_col = "age_at_valuation" if "age_at_valuation" in fv.columns else "age"
        if age_col in fv.columns:
            results.append(
                stamp(
                    expect_column_values_between(
                        fv, age_col, "fact_player_valuation", min_value=14, max_value=50
                    )
                )
            )
        if not dim_player.empty:
            results.append(stamp(expect_foreign_key(fv, "player_id", dim_player, "player_id", "fact_player_valuation")))
        if not dim_club.empty and "club_id" in fv.columns:
            results.append(stamp(expect_foreign_key(fv, "club_id", dim_club, "club_id", "fact_player_valuation")))
        if not dim_competition.empty:
            comp_col = "competition_id" if "competition_id" in fv.columns else "league"
            if comp_col in fv.columns:
                results.append(
                    stamp(
                        expect_foreign_key(
                            fv, comp_col, dim_competition, "competition_id", "fact_player_valuation"
                        )
                    )
                )

    ft = tables.get("fact_transfer")
    if ft is not None and not ft.empty:
        key = ("transfer_id",) if "transfer_id" in ft.columns else ("player_id", "transfer_date")
        results.append(stamp(expect_compound_unique(ft, key, "fact_transfer")))
        if "transfer_fee" in ft.columns:
            results.append(
                stamp(
                    expect_column_values_between(
                        ft, "transfer_fee", "fact_transfer", min_value=0
                    )
                )
            )
        if "fee_class" in ft.columns:
            results.append(
                stamp(
                    expect_column_values_in_set(
                        ft, "fee_class", "fact_transfer", {"unknown", "free", "paid"}
                    )
                )
            )
        if not dim_player.empty:
            results.append(stamp(expect_foreign_key(ft, "player_id", dim_player, "player_id", "fact_transfer")))
        if not dim_club.empty:
            for col in ("from_club_id", "to_club_id"):
                if col in ft.columns:
                    results.append(stamp(expect_foreign_key(ft, col, dim_club, "club_id", "fact_transfer")))

    for name, key in (
        ("fact_player_valuation_history", ("player_id", "date")),
        ("fact_transfers_roi", ("player_id", "transfer_date", "from_club_id", "to_club_id")),
        ("fact_player_similarity", ("target_player_id", "similar_player_id")),
        ("dim_league_tier", ("competition_id",)),
        ("dim_age_curve", ("position",)),
    ):
        table = tables.get(name)
        if table is None or table.empty:
            continue
        present = tuple(c for c in key if c in table.columns)
        if present:
            results.append(stamp(expect_compound_unique(table, present, name)))

    return pd.DataFrame([r.as_dict() for r in results])
