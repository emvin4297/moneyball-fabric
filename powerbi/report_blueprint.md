# Power BI report blueprint — Moneyball Fair Value

Apply `powerbi/theme/emil-dark-first-theme.json` before laying out pages. Page background `#112A46`, visual surfaces `#0C1D31`, accents `#008080` / `#FF6F59` / `#FFC857`. Bind the report to the Direct Lake semantic model **Moneyball Fair Value**.

All KPI values come from the Gold tables produced by notebooks 03–05. Do not type model scores into titles or text boxes.

Shared slicers (sync across pages unless noted):

| Slicer | Field | Type |
| --- | --- | --- |
| Season | `dim_season[season_label]` | Dropdown |
| League | `dim_competition[league_name]` | Tile |
| Position | `dim_player[position]` | Tile |
| Split | `fact_player_fair_value[split_name]` | Dropdown (default: `test`) |
| Incomplete 2026 | `fact_transfer[is_incomplete_summer_2026]` | Filter pane (default: exclude `TRUE` on transfer pages) |

Drillthrough target: player grain using `dim_player[name]` / `player_id`.

---

## Page 1 — Executive Moneyball Overview

Purpose: portfolio view of observed market value versus modelled fair value for Top-5 players.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Market Value EUR` | Theme callout, Space Grotesk |
| Card | `Fair Value EUR` | Tree-model fair value |
| Card | `Valuation Gap EUR` | Positive = undervalued vs market |
| Card | `Valuation Gap %` | |
| Card | `Undervalued Score` | Mean log-gap z-score |
| Clustered bar | Axis `dim_competition[league_name]`; values `Valuation Gap EUR`, `Market Value EUR` | League mix |
| Scatter | X `Market Value EUR`; Y `Fair Value EUR`; legend `dim_player[position]`; size `Undervalued Score` | Identity line as analytics constant (y = x) if available |
| Table | `dim_player[name]`, `dim_player[position]`, `dim_competition[league_name]`, `Market Value EUR`, `Fair Value EUR`, `Valuation Gap EUR`, `Undervalued Score` | Top N 25 by `Undervalued Score` descending |
| Text box | Snapshot cut-off: upstream freeze summer 2026; do not treat summer 2026 transfers as complete | Muted `#9FB1C6` |

Drillthrough: from the table to **Undervalued XI / Scouting Finder** (player).

---

## Page 2 — Undervalued XI / Scouting Finder

Purpose: shortlist players whose modelled fair value exceeds listed market value after a minimum playing-time filter.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Slicer | `dim_player[sub_position]` | |
| Slicer | `fact_player_season_stats[minutes]` (relative) | Keep players with meaningful minutes |
| Card | Count of `dim_player[player_id]` | Shortlist size |
| Table (XI) | `dim_player[position]`, `dim_player[name]`, `dim_club[name]`, `Fair Value EUR`, `Market Value EUR`, `Valuation Gap EUR`, `Valuation Gap %`, `Undervalued Score`, `shap_driver_1` | Filter `Undervalued Score > 0`; Top 1 per position via visual-level Top N or a bookmark per position |
| Scatter | X `fact_player_season_stats[goals_per90]`; Y `Valuation Gap %`; legend `position` | Attacking contribution vs gap |
| Bar | Axis `shap_driver_1`; value count of players | Why the shortlist is cheap according to SHAP |
| Drillthrough filters | `dim_player[player_id]`, `dim_season[season_label]` | Incoming from page 1 |

Keep Goalkeeper / Defender / Midfield / Attack visible even when a league slicer is applied (show items with no data off).

---

## Page 3 — Model Explainability & Residuals

Purpose: inspect OLS vs tree residuals and SHAP drivers. Metrics are from `fact_model_diagnostics` for the **current model version**.

| Visual | Bindings | Notes |
| --- | --- | --- |
| Card | `Model MAE EUR` | Test split, tree model |
| Card | `Model R2 Log` | Test split, tree model |
| Slicer | `fact_model_diagnostics[model_name]` | OLS vs tree backend |
| Slicer | `fact_model_diagnostics[model_version]` | |
| Clustered bar | Axis `split_name`; values `mae_eur`, `r2_log` | Train / validation / test |
| Scatter | X `Fair Value EUR`; Y `Market Value EUR`; legend `split_name` | Residual cloud |
| Histogram or bar | Axis bins of `undervalued_zscore`; count of players | Residual shape |
| Table | `dim_player[name]`, `shap_driver_1`, `shap_driver_1_value`, `shap_driver_2`, `shap_driver_3`, `residual_tree` via `Valuation Gap EUR` | Largest absolute SHAP rows |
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
| Waterfall or bar | Axis `dim_club[name]`; value `Transfer Surplus EUR` | Top / bottom 15 |
| Scatter | X `Paid Transfer Fee EUR`; Y `Transfer Surplus EUR` | One marker per club |
| Table | `dim_player[name]`, `fact_transfer[transfer_date]`, `fact_transfer[transfer_fee]`, `fact_paid_transfer_eval[fair_value_tree_eur]`, `Transfer Surplus EUR`, `fact_transfer[is_incomplete_summer_2026]` | Deal-level |
| Warning slicer / card | Count of transfers where `is_incomplete_summer_2026 = TRUE` | Label: summer 2026 window is incomplete in the upstream snapshot |

Inactive relationship `fact_transfer[from_club_id] → dim_club` is available for a “selling club” bookmark using `USERELATIONSHIP` if you add a selling-club measure later.

---

## Publishing checklist

1. Run notebooks 01–05 against Lakehouse `moneyball_lh`.
2. Bind TMDL `DatabaseQuery` to the Lakehouse SQL endpoint.
3. Confirm Direct Lake mode (no unexpected fallback; notebook 05 writes `gold_model_health`).
4. Import the theme JSON.
5. Disable auto date/time (already discouraged in the model annotation).
6. Verify format strings on the `_Measures` table: EUR `€ #,0`, percentages `0.0%`, z-score `0.00`, R² `0.000`.
