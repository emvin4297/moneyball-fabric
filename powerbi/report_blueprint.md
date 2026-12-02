# Power BI report blueprint — Moneyball Fair Value Showcase

Apply `powerbi/theme/emil-dark-first-theme.json` before laying out pages. Page background `#112A46`, visual surfaces `#0C1D31`, accents `#008080` / `#FF6F59` / `#FFC857`, hairline `#DDE0E4`, text `#F4F4F6` / `#9FB1C6`. Bind the report to the Direct Lake semantic model **Moneyball Fair Value**.

Notebook **05** publishes the live-verified 4-page report. Notebook **09** rebuilds the same report to **8 pages** via `update_report_from_reportjson` (`moneyball_fabric.report.build_showcase_report`) and re-applies the Dark-First theme. Visual types are limited to **card, table, clustered bar, line, scatter, slicer** so the report JSON renders reliably.

All KPI values come from Gold tables produced by notebooks 03–08. Do not type model scores into titles or text boxes.

Shared slicers (sync across pages unless noted):

| Slicer | Field | Type |
| --- | --- | --- |
| Season | `dim_season[season_label]` | Dropdown |
| League | `dim_competition[league_name]` | Tile |
| Position | `dim_player[position]` | Tile |
| Split | `fact_player_fair_value[split_name]` | Dropdown (default: `test`) |
| Incomplete 2026 | `fact_transfer[is_incomplete_summer_2026]` | Filter pane (default: exclude `TRUE` on transfer pages) |
| Tier group | `dim_league_tier[tier_group]` | Dropdown (pages 5–7) |

Drillthrough target: player grain using `dim_player[name]` / `player_id`.

Metric Switcher calculation group (TOM, notebook 09): `Market Value` · `Fair Value` · `Valuation Gap` · `Undervalued Score` · `Transfer ROI` · `YoY Growth`.

---

## Page 1 — Executive Overview

Purpose: portfolio view of observed market value versus modelled fair value for Top-5 players.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Market Value EUR` | Theme callout, Space Grotesk |
| Card | `Fair Value EUR` | Tree-model fair value |
| Card | `Valuation Gap EUR` | Positive = undervalued vs market |
| Card | `Valuation Gap %` | |
| Card | `Undervalued Score` | Mean log-gap z-score |
| Card | `Undervaluation Index` | Sprint measure, 0–1 within slicer |
| Clustered bar | Axis `dim_competition[league_name]`; values `Valuation Gap EUR`, `Market Value EUR` | League mix |
| Scatter | X `Market Value EUR`; Y `Fair Value EUR`; legend `dim_player[position]`; size `Undervalued Score` | Identity line as analytics constant (y = x) if available |
| Table | `dim_player[name]`, `dim_player[position]`, `dim_competition[league_name]`, `Market Value EUR`, `Fair Value EUR`, `Valuation Gap EUR`, `Undervalued Score`, `Dynamic Top-N Rank` | Top N 25 by `Undervalued Score` descending |
| Slicer | Season / League / Position / Split | Synced |
| Text box | Snapshot cut-off: upstream freeze summer 2026; do not treat summer 2026 transfers as complete | Muted `#9FB1C6` |

Drillthrough: from the table to **Undervalued XI & Scouting** (player).

---

## Page 2 — Undervalued XI & Scouting

Purpose: shortlist players whose modelled fair value exceeds listed market value after a minimum playing-time filter.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Slicer | `dim_player[sub_position]` | |
| Slicer | `fact_player_season_stats[minutes]` (relative) | Keep players with meaningful minutes |
| Card | Count of `dim_player[player_id]` | Shortlist size |
| Card | `Age-Adjusted Fair Value` | Sprint measure |
| Table (XI) | `dim_player[position]`, `dim_player[name]`, `dim_club[name]`, `Fair Value EUR`, `Market Value EUR`, `Valuation Gap EUR`, `Valuation Gap %`, `Undervalued Score`, `shap_driver_1` | Filter `Undervalued Score > 0`; Top 1 per position via visual-level Top N or a bookmark per position |
| Scatter | X `fact_player_season_stats[goals_per90]`; Y `Valuation Gap %`; legend `position` | Attacking contribution vs gap |
| Clustered bar | Axis `shap_driver_1`; value count of players | Why the shortlist is cheap according to SHAP |
| Drillthrough filters | `dim_player[player_id]`, `dim_season[season_label]` | Incoming from page 1 |

Keep Goalkeeper / Defender / Midfield / Attack visible even when a league slicer is applied (show items with no data off).

---

## Page 3 — Model Explainability

Purpose: inspect OLS vs tree residuals and SHAP drivers. Metrics are from `fact_model_diagnostics` for the **current model version**.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Model MAE EUR` | Test split, tree model |
| Card | `Model R2 Log` | Test split, tree model |
| Slicer | `fact_model_diagnostics[model_name]` | OLS vs tree backend |
| Slicer | `fact_model_diagnostics[model_version]` | |
| Clustered bar | Axis `split_name`; values `mae_eur`, `r2_log` | Train / validation / test |
| Scatter | X `Fair Value EUR`; Y `Market Value EUR`; legend `split_name` | Residual cloud |
| Table | `dim_player[name]`, `shap_driver_1`, `shap_driver_1_value`, `shap_driver_2`, `shap_driver_3`, residual via `Valuation Gap EUR` | Largest absolute SHAP rows |
| Card (OLS) | `Fair Value OLS EUR` | Side-by-side with tree |

Do not hard-code MAE or R² in titles. Use card visuals bound to the measures.

---

## Page 4 — Club Transfer Efficiency

Purpose: compare **paid** transfer fees (`fee_class = paid`, `transfer_fee > 0`) with as-of fair value. Free and unknown fees stay in `fact_transfer` but are excluded from surplus KPIs.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Paid Transfer Fee EUR` | |
| Card | `Transfer Surplus EUR` | Fair value − fee; positive = bought below model |
| Card | `Club Transfer Efficiency %` | Surplus / paid fee |
| Table | `dim_club[name]`, `dim_competition[league_name]`, `Paid Transfer Fee EUR`, `Transfer Surplus EUR`, `Club Transfer Efficiency %` | Buying club = active `to_club_id` relationship |
| Clustered bar | Axis `dim_club[name]`; value `Transfer Surplus EUR` | Top / bottom 15 |
| Scatter | X `Paid Transfer Fee EUR`; Y `Transfer Surplus EUR` | One marker per club |
| Table | `dim_player[name]`, `fact_transfer[transfer_date]`, `fact_transfer[transfer_fee]`, `fact_paid_transfer_eval[fair_value_tree_eur]`, `Transfer Surplus EUR`, `fact_transfer[is_incomplete_summer_2026]` | Deal-level |
| Warning slicer / card | Count of transfers where `is_incomplete_summer_2026 = TRUE` | Label: summer 2026 window is incomplete in the upstream snapshot |

Inactive relationship `fact_transfer[from_club_id] → dim_club` is available for a “selling club” bookmark using `USERELATIONSHIP` if you add a selling-club measure later.

---

## Page 5 — Valuation Trajectory & Age Curves

Purpose: historical market-value path and position-level peak age.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `YoY Valuation Growth` | From `fact_player_valuation_history` |
| Card | `Age-Adjusted Fair Value` | |
| Slicer | `dim_player[position]` | |
| Line | Axis `fact_player_valuation_history[date]`; value `market_value_in_eur`; legend `dim_player[name]` | Keep visual Top N small |
| Line | Axis `fact_age_curve_point[age]`; value fitted / empirical MV; legend `dim_age_curve[position]` | Peak age from `dim_age_curve[peak_age]` |
| Table | `dim_age_curve[position]`, `peak_age`, `r2`, `n_obs` | Do not type peak ages into titles |
| Scatter | X age; Y residual vs age-curve | Outliers vs position curve |

---

## Page 6 — Replacement Finder & Player Similarity

Purpose: cheaper peers with similar normalised performance + profile (`fact_player_similarity`).

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Peer Similarity Score` | |
| Card | `Peer Fair Value Gap EUR` | Positive = replacement cheaper than target fair value |
| Slicer | Target player (`dim_player[name]` on the active similarity relationship) | |
| Table | Target name, candidate name, `similarity_score`, `fair_value_gap_eur`, candidate market value | Top-k from Gold |
| Scatter | X `similarity_score`; Y `fair_value_gap_eur` | |
| Clustered bar | Axis candidate club / league; value mean gap | |

---

## Page 7 — Transfer Market ROI & League Arbitrage

Purpose: 12/24-month ROI on paid transfers and league-strength context.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Transfer ROI %` | 12-month, `fact_transfers_roi` |
| Card | `Transfer ROI 24m %` | |
| Slicer | `dim_league_tier[tier_group]` | Top-5 vs scouting first tier |
| Clustered bar | Axis `dim_league_tier[league_name]`; value `league_strength_index` | Strength vs `GB1` = 1 |
| Table | Player, from/to club, fee, MV after 12m / 24m, `roi_12m_pct`, `roi_24m_pct` | Paid fees only |
| Scatter | X fee; Y 12-month MV delta | |
| Line | Axis transfer year; value median ROI | Incomplete summer 2026 filtered out |

---

## Page 8 — Model Diagnostics & Governance

Purpose: model comparison, residuals by position, SHAP drivers, Direct Lake / BPA health.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Model R2 Log` | |
| Card | `Direct Lake Fallbacks` | Target **0** |
| Card | `BPA Errors` | Target **0** |
| Card | `BPA Warnings` | Minimise |
| Card | `VertiPaq Size MB` | |
| Table | `gold_model_diagnostics` — model, split, `r2_log`, `rmse_log`, `mae_eur`, `medae_eur` | LightGBM / XGBoost / CatBoost |
| Clustered bar | Axis `position` or `age_group`; value mean residual | Calibration |
| Table | `gold_data_quality_results` — check, table, passed, failed rows | Great-Expectations-style |
| Table | `gold_model_health` — BPA / VertiPaq / fallback | Live Fabric only |

Verified **before this sprint** (live Fabric 2026-12-02): BPA warnings **179 → 73**, **0** errors, VertiPaq **6.0 → 5.95 MB**, **0** Direct Lake fallbacks. After-sprint values: `<!-- LIVE_FABRIC:bpa_warnings_after -->` / `<!-- LIVE_FABRIC:vertipaq_mb_after -->` / `<!-- LIVE_FABRIC:direct_lake_fallbacks_after -->`.

---

## Publishing checklist

1. Run notebooks **01 → 09** against Lakehouse `lh_moneyball` in workspace `Moneyball-Fabric-Showcase`.
2. Bind TMDL `DatabaseQuery` to the Lakehouse SQL endpoint if the generated Direct Lake on OneLake model is rebound.
3. Confirm Direct Lake mode (no unexpected fallback; notebooks 05 and 09 write `gold_model_health`).
4. Import / re-apply the theme JSON (notebook 09 calls `update_report_from_reportjson` then re-applies Dark-First).
5. Disable auto date/time (already discouraged in the model annotation).
6. Verify format strings on the `_Measures` table: EUR `€ #,0`, percentages `0.0%`, z-score `0.00`, R² `0.000`.
7. Confirm 8 section names match `SHOWCASE_REPORT_PAGES` in `src/moneyball_fabric/config.py`.
