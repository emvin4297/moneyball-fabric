# Moneyball in Fabric — Football Transfer Market Fair-Value Modeling

End-to-end Microsoft Fabric showcase for **Top-5 European domestic leagues** (Bundesliga `L1`, Premier League `GB1`, LaLiga `ES1`, Serie A `IT1`, Ligue 1 `FR1`) plus **16 European first-tier scouting leagues** present in the same CC0 extract (Eredivisie, Liga Portugal, Belgian Pro League, and others — see [docs/data_sources.md](docs/data_sources.md)).

The repository implements a Medallion Lakehouse, a leakage-safe temporal train/validation/test split, fair-value models (interpretable OLS, LightGBM, XGBoost, CatBoost with SHAP), Direct Lake TMDL, a dark-first Power BI theme, and an **eight-page** report blueprint.

Notebooks still compute scores at runtime and write them to Gold (`gold_sprint_metrics`). Numbers in this README are labelled by origin:

- **Frozen Top-5 benchmark** — `scripts/r2_validation.py` + live Fabric notebooks 01–05 on 2026-12-02 (unchanged).
- **Local analytical-scope sprint** — `scripts/local_sprint_metrics.py` on the same CC0 R2 extract (`docs/local_sprint_metrics.json`, finished `2026-12-02T21:12:04+00:00`). 21-league population; **not** the Fabric 07 result.
- **Live Fabric notebooks 06–08** (workspace `Moneyball-Fabric-Showcase`, main `2eb4123`) — numbers below. Notebook 07 used **Top-5 Silver from notebook 02** (train 56,089 / valid 4,889 / test 5,134), same split as notebook 04, not the local 21-league frame.
- **Live Fabric notebook 09 BPA/VertiPaq after the model bind** — `<!-- LIVE_FABRIC:bpa_warnings_after -->` until the fixed 09 is re-run.

## Showcase Preview

Live Dark-First Power BI report **Moneyball Fair Value Showcase** in workspace `Moneyball-Fabric-Showcase`, bound to Direct Lake on OneLake semantic model **Moneyball Fair Value**.

**Pages 1–4** (live Fabric screenshots, 2026-12-02):

**Page 1 — Executive Overview.** Latest-snapshot market value versus LightGBM fair value by league, plus the most undervalued test-split players.

![Executive Overview](docs/assets/report-p1-executive-overview.png)

**Page 2 — Undervalued XI & Scouting.** Single-row scouting shortlist (`Player`, `Position`, `Club`) with human-readable primary SHAP drivers.

![Undervalued XI & Scouting](docs/assets/report-p2-undervalued-scouting.png)

**Page 3 — Model Explainability.** OLS vs LightGBM diagnostics across splits, and top-3 SHAP drivers per player (`Primary Driver`, `Secondary Driver`, `Third Driver`) with one row per player.

![Model Explainability](docs/assets/report-p3-model-explainability.png)

**Page 4 — Club Transfer Efficiency.** Buying-club paid fees, transfer surplus, and efficiency on evaluated paid transfers.

![Club Transfer Efficiency](docs/assets/report-p4-club-transfer-efficiency.png)

**Pages 5–8** are produced in Fabric by notebook 09 (`update_report_from_reportjson`). Live screenshots: `<!-- LIVE_FABRIC:report_pages_5_8_screenshots -->`

| Page | Title |
| --- | --- |
| 5 | Valuation Trajectory & Age Curves |
| 6 | Replacement Finder & Player Similarity |
| 7 | Transfer Market ROI & League Arbitrage |
| 8 | Model Diagnostics & Governance |

**Direct Lake star schema** in the Fabric model view over Lakehouse `lh_moneyball`.

![Direct Lake star schema](docs/assets/direct-lake-star-schema.png)

## Architecture

![Architecture](docs/architecture.svg)

Also: [docs/architecture.md](docs/architecture.md) (Mermaid) · [docs/assets/architecture.png](docs/assets/architecture.png)

```mermaid
flowchart LR
  R2["Cloudflare R2<br/>dcaribou/transfermarkt-datasets<br/>csv.gz · CC0 · no auth"] --> B["Bronze Delta<br/>01 · full extract"]
  B --> S["Silver 02 Top-5 · 06 scouting"]
  S --> G["Gold star 03 + extended 06"]
  G --> DS["Data Science 04 + 07<br/>OLS · LGBM · XGB · CatBoost · SHAP"]
  DS --> G
  G --> DQ["08 data quality"]
  G --> SM["Direct Lake 05 then 09<br/>Moneyball Fair Value"]
  SM --> PBI["Power BI · 8 pages<br/>Dark-First theme"]
```

Official Fabric item-icon path data in the architecture drawing comes from npm `@fabric-msft/svg-icons@13.0.0` ([docs/assets/fabric-icons](docs/assets/fabric-icons)).

## Dataset, license, and cut-off

| Item | Value |
| --- | --- |
| Source | [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) |
| Original site | [Transfermarkt](https://www.transfermarkt.co.uk/) |
| Dataset license | [CC0-1.0](https://github.com/dcaribou/transfermarkt-datasets/blob/master/LICENSE) |
| Distribution | Public Cloudflare R2 (no login): `https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/` |
| This repository | MIT (`LICENSE`) |
| Second source | **None** — Transfermarkt tables exhausted; second tiers are absent from this extract ([docs/data_sources.md](docs/data_sources.md)) |

**Do not commit the extract.** Bronze notebook 01 downloads `.csv.gz` at runtime (about 200 MB uncompressed across tables).

**Upstream snapshot freeze (summer 2026).** Collection paused; treat the following as hard cut-offs, not as a live market:

- `games.date` up to **2026-07-06**
- `appearances.date` up to **2026-06-28**
- `player_valuations.date` up to **2026-06-12**
- `players.last_season` max **2025**
- The **2026 summer transfer window is incomplete**. Silver/Gold set `is_incomplete_summer_2026` on transfers dated 2026-06-01 … 2026-08-31 and `is_post_snapshot_cutoff` when the date is after 2026-07-06.

Bronze stores the **full** R2 extract. Notebooks 02–05 analytical tables apply `competition_id ∈ {L1, GB1, ES1, IT1, FR1}`. Notebooks 06–08 expand to 21 European first-tier IDs (`ANALYTICAL_COMPETITION_IDS`). IDs such as `L2` / `GB2` (2. Bundesliga, Championship) are **not in this snapshot**.

Attribution: football data © Transfermarkt, packaged by `dcaribou/transfermarkt-datasets` under CC0. This project is not affiliated with Transfermarkt.

## Repository layout

```
src/moneyball_fabric/     # Tested transforms, features, OLS, trees, ROI, similarity, DQ
notebooks/                # Fabric PySpark orchestration (01–09)
tests/                    # pytest
powerbi/semantic_model/   # Direct Lake TMDL
powerbi/theme/            # Dark-first Power BI theme
powerbi/report_blueprint.md
docs/architecture.svg
docs/architecture.md
docs/data_sources.md
docs/graphics.md
docs/local_sprint_metrics.json
docs/assets/              # Live screenshots + generated Dark-First charts
scripts/local_sprint_metrics.py
scripts/make_graphics.py
scripts/r2_validation.py
scripts/write_notebooks.py
```

## Fair-value methodology

**Target.** `log(market_value_in_eur)` at each historical valuation date (club in scope at that date).

**Features (notebook 04, Top-5).** Age and age² at the valuation date; position and league fixed effects; **lagged** season performance (minutes, goals/90, assists/90, appearance share) from the previous season only; `international_caps` and `international_goals` from the current players snapshot (not historically versioned — interpret as career-to-date at extract time).

**Sprint features (notebook 07, analytical scope).** The same lagged block plus **age-curve residual** (position quadratic peak), **league-strength index** (median log-MV vs Premier League `GB1` = 1), and career / minutes-efficiency / availability features from `fact_player_career`.

**Split (observation season, July–June).**

| Split | Season start year | Label |
| --- | --- | --- |
| Train | ≤ 2023 | 2023/24 and earlier |
| Validation | 2024 | 2024/25 |
| Test | 2025 | 2025/26 |

The same player may appear in several splits at different dates. Observation keys `(player_id, date)` do not overlap. Lagged stats are strictly from `season - 1`.

**Model 1 — OLS.** Interpretable `statsmodels` OLS: coefficients, standard errors, implied peak age `-β_age / (2 β_age²)`, league premiums versus Premier League (`GB1`).

**Model 2 — trees.** LightGBM (notebook 04), then LightGBM vs XGBoost vs CatBoost with time-based CV (notebook 07). Per-row top SHAP drivers explain under/over-valuation.

**Replacement Finder.** Cosine / kNN similarity over normalised performance + profile features → `fact_player_similarity` (top-k cheaper peers per target, similarity score and fair-value gap).

**Outputs.** `fact_player_fair_value`, `fact_model_diagnostics` / `gold_model_diagnostics`, `fact_transfers_roi`, `fact_player_valuation_history`, `dim_age_curve`, `gold_data_quality_results`. Paid transfers (`transfer_fee > 0`) are compared to market value 12 and 24 months later (ROI %) and, in notebook 04, to the latest fair value **on or before** the transfer date.

**Fee coding.** Upstream contract: `transfer_fee` is null if unknown, `0` if free, `> 0` if paid. Silver keeps that distinction (`fee_class` = `unknown` / `free` / `paid`).

## Local sprint metrics (CC0 R2, analytical scope)

Computed by `python3 scripts/local_sprint_metrics.py` on `/tmp/moneyball-r2` (same extract as the Top-5 freeze). Run finished **2026-12-02T21:12:04+00:00**. Full dump: [`docs/local_sprint_metrics.json`](docs/local_sprint_metrics.json).

### Bronze (full extract)

| Table | Rows |
| --- | ---: |
| competitions | 65 |
| clubs | 796 |
| players | 50,149 |
| player_valuations | 656,301 |
| transfers | 175,165 |
| appearances | 1,894,350 |
| games | 88,958 |
| club_games | 177,916 |

Second-tier competition IDs present: **none**.

### Silver

| Table | Top-5 (02) | Analytical 21 leagues (06) |
| --- | ---: | ---: |
| competitions | 5 | 21 |
| clubs | 176 | 528 |
| players | 14,639 | 32,562 |
| player_valuations | 192,331 | 448,607 |
| transfers | 32,951 | 71,947 |
| games | 25,241 | 53,915 |
| appearances | 726,823 | 1,434,393 |
| player_season_stats | 38,555 | 83,347 |
| club_games | 50,482 | 107,830 |

### Gold extended (notebook 06 — local CC0 run **and** live Fabric, identical)

| Table | Rows |
| --- | ---: |
| dim_league_tier | 21 |
| dim_age_curve | 5 |
| fact_age_curve_point | 125 |
| fact_player_valuation_history | 448,607 |
| fact_transfers_roi | 12,855 |
| fact_player_career | 78,677 |

**Transfer ROI** (paid fees with a later valuation): n = **12,855**; with 12-month follow-up **11,157**; with 24-month follow-up **11,504**. Median ROI **25.0%** at 12 months, **37.5%** at 24 months.

**Position age-curve peaks** (quadratic `log_mv ~ age + age²`; R² is low because age-only — used for peak age, not as the fair-value model):

| Position | n | Peak age | Curve R² |
| --- | ---: | ---: | ---: |
| Attack | 122,598 | 27.10 | 0.089 |
| Defender | 146,406 | 27.31 | 0.125 |
| Goalkeeper | 47,918 | 29.28 | 0.183 |
| Midfield | 130,282 | 27.23 | 0.110 |

![Position age curves](docs/assets/age-curves.png)

**League-strength index** (median log market value vs `GB1` = 1.000), local:

| ID | League | Index | n valuations |
| --- | --- | ---: | ---: |
| GB1 | Premier League | 1.000 | 33,748 |
| ES1 | LaLiga | 0.944 | 37,561 |
| L1 | Bundesliga | 0.926 | 37,049 |
| FR1 | Ligue 1 | 0.926 | 33,560 |
| C1 | Swiss Super League | 0.911 | 5,399 |
| IT1 | Serie A | 0.902 | 50,413 |
| BE1 | Jupiler Pro League | 0.892 | 28,471 |
| A1 | Austrian Bundesliga | 0.892 | 4,653 |
| KR1 | HNL | 0.886 | 3,863 |
| PO1 | Liga Portugal | 0.880 | 30,930 |
| TR1 | Süper Lig | 0.880 | 47,666 |
| SE1 | Allsvenskan | 0.880 | 5,171 |
| SER1 | Super Liga Srbije | 0.880 | 5,203 |
| NL1 | Eredivisie | 0.873 | 29,860 |
| PL1 | Ekstraklasa | 0.873 | 6,786 |
| RO1 | Romanian Superliga | 0.873 | 5,761 |
| NO1 | Eliteserien | 0.865 | 4,354 |
| TS1 | Chance Liga | 0.865 | 5,844 |
| GR1 | Super League 1 | 0.856 | 33,498 |
| DK1 | Superliga | 0.846 | 20,721 |
| SC1 | Scottish Premiership | 0.846 | 18,096 |

![League strength](docs/assets/league-arbitrage.png)

### Model comparison (notebook 07, **local 21-league only**, n_estimators=200)

These rows are **not** the Fabric-verified 07 result. Local analytical-scope model-ready rows: train **125,331** · validation **10,529** · test **10,861**. Best local test model: **lightgbm**.

| Model | Split | n | Log R² | Log RMSE | EUR MAE | EUR MedAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| LightGBM | validation | 10,529 | 0.638 | 0.948 | €5,352,165 | €1,485,424 |
| LightGBM | test | 10,861 | 0.620 | 0.996 | €5,733,427 | €1,501,339 |
| XGBoost | validation | 10,529 | 0.637 | 0.949 | €5,320,165 | €1,490,370 |
| XGBoost | test | 10,861 | 0.619 | 0.997 | €5,705,265 | €1,463,902 |
| CatBoost | validation | 10,529 | 0.629 | 0.960 | €5,460,592 | €1,475,622 |
| CatBoost | test | 10,861 | 0.611 | 1.008 | €5,825,283 | €1,499,945 |

![Model comparison](docs/assets/model-comparison.png)

Replacement Finder (local): **5,369** similarity rows, mean cosine score **0.922**.

Data quality (local Great-Expectations-style suite on Top-5 Gold): **22** checks, **1** failure — `expect_column_values_to_be_between` on `fact_player_valuation.age_at_valuation` (1 row outside `[14, 50]`). That is an upstream data issue, not a pipeline crash.

![Predicted vs actual (labelled subsample)](docs/assets/pred-vs-actual-labelled.png)

![SHAP feature importance](docs/assets/shap-importance.png)

![SHAP beeswarm](docs/assets/shap-beeswarm.png)

### Verified Live Fabric — notebooks 06–08 (main `2eb4123`)

Workspace `Moneyball-Fabric-Showcase`. **Not invented.** Notebook 06 Gold counts and ROI medians matched the local CC0 run exactly.

**Notebook 07** read Top-5 `silver_player_valuations` from notebook 02, so the split is the same 40-column model-ready frame as notebook 04:

| Split | Rows × cols |
| --- | ---: |
| Train | 56,089 × 40 |
| Validation | 4,889 × 40 |
| Test | 5,134 × 40 |

Test-split tree comparison (`fact_model_diagnostics`; best = **xgboost**):

| Model | Test log R² | Test MedAE EUR |
| --- | ---: | ---: |
| LightGBM | 0.53874 | 3,623,800 |
| XGBoost | **0.54319** | **3,592,033** |
| CatBoost | 0.53731 | 3,632,309 |

Breakout classifier (LightGBM): ROC AUC **0.5848**, Brier **0.2107**, accuracy **0.6988**, n_test **860**. Replacement Finder: **6,647** similarity rows. Residual/calibration `gold_model_diagnostics`: **23** rows. Split-level comparison is stored as `fact_model_diagnostics` (same table name as notebook 04).

**Notebook 08:** **23** checks, **22** passed, **1** failed (`fact_player_valuation.age_at_valuation`, 1 row outside `[14, 50]`).

**Notebook 09 (first live attempt):** 8-page report updated and Dark-First theme applied; calculation group **Metric Switcher** created. BPA/VertiPaq from that run were empty (not real) and existing measures live on `fact_player_fair_value`, not `_Measures`. Re-run the fixed 09 for BPA / VertiPaq / fallback and table bind counts: `<!-- LIVE_FABRIC:bpa_warnings_after -->`.

## Verified Benchmark Results (R2 Snapshot, Cut-off Summer 2026)

Frozen **Top-5** run against the public Cloudflare R2 extract. **Not invented.** Reproduce with `python3 scripts/r2_validation.py` after downloading `.csv.gz` files to `/tmp/moneyball-r2` (never commit the extract).

| Field | Value |
| --- | --- |
| Run finished (UTC) | 2026-12-02T11:39:32+00:00 |
| R2 `Last-Modified` | Sat, 05 Sep 2026 09:12:02 GMT |
| Snapshot label | `summer-2026-freeze` |
| Tree backend | LightGBM |
| Temporal leakage | none (`assert_no_temporal_leakage` passed) |
| Fact FK orphans (`player_id` / `club_id` / `competition_id`) | 0 |
| Paid-transfer as-of matches | 3,437 |

### Bronze / Silver / Gold row counts (Top-5)

Bronze = full extract. Silver/Gold analytical tables = Top-5 domestic first tier (`L1`, `GB1`, `ES1`, `IT1`, `FR1`) unless noted.

| Table | Bronze | Silver (Top-5) | Gold |
| --- | ---: | ---: | ---: |
| competitions | 65 | 5 | dim_competition 31 (includes counterpart cups/leagues on Top-5 transfers) |
| clubs | 796 | 176 | dim_club 1,883 (Top-5 + counterpart + stub IDs such as 515 Without Club) |
| players | 50,149 | 14,639 | dim_player 14,639 |
| player_valuations | 656,301 | 192,331 | fact_player_valuation 192,331 |
| transfers | 175,165 | 32,951 | fact_transfer 32,951 |
| appearances | 1,894,350 | 726,823 | — |
| games | 88,958 | 25,241 | — |
| player_season_stats | — | 38,555 | fact_player_season_stats 38,555 |
| club_games | 177,916 | — | — |
| game_events | 1,274,469 | — | — |
| game_lineups | 3,179,016 | — | — |
| countries | 124 | — | — |
| national_teams | 124 | — | — |
| dim_date / dim_season | — | — | 10,958 / 28 |

Top-5 Silver `transfer_fee` coding: **unknown 4,369** (null) · **free 20,889** (`0`) · **paid 7,693** (`> 0`). Incomplete summer 2026 transfers flagged: **944**.

Model-ready rows after lag-season dropna (used for OLS/LightGBM): train **56,089** (≤ 2023/24) · validation **4,889** (2024/25) · test **5,134** (2025/26).

### OLS vs LightGBM — validation & test (Top-5)

Target: `log(market_value_in_eur)`. EUR errors are on `exp(prediction)` vs observed market value.

| Model | Split | n | Log R² | Log RMSE | EUR MAE | EUR MedAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OLS | validation (2024/25) | 4,889 | 0.410 | 1.008 | €9,723,049 | €3,635,398 |
| OLS | test (2025/26) | 5,134 | 0.387 | 1.051 | €10,220,551 | €4,018,578 |
| LightGBM | validation (2024/25) | 4,889 | 0.582 | 0.849 | €8,097,085 | €3,258,021 |
| LightGBM | test (2025/26) | 5,134 | 0.542 | 0.909 | €8,778,721 | €3,622,332 |

Train (n = 56,089): OLS Log R² 0.564 / Log RMSE 0.955 / EUR MAE €6,873,107 / EUR MedAE €2,074,356. LightGBM Log R² 0.745 / Log RMSE 0.731 / EUR MAE €4,482,394 / EUR MedAE €1,670,065.

### Econometric OLS (train, Top-5)

| Quantity | Estimate |
| --- | --- |
| n | 56,089 |
| Log R² (adj.) | 0.564 (0.563) |
| `age` | 0.4974 (SE 0.0101) |
| `age²` | −0.01100 (SE 0.00018) |
| Peak age −β_age / (2 β_age²) | **22.61 years** |

The vertex is younger than typical “peak market-value age” figures in the football literature because lagged minutes and per-90 rates already carry most of the productivity–age channel in this specification. The sprint **position** curves above (peak ~27–29) are a different model: age-only, no lagged minutes.

League log-premiums versus Premier League (`GB1` reference), converted with `exp(β) − 1`:

| League | Log premium vs GB1 | % vs Premier League |
| --- | ---: | ---: |
| Premier League (GB1) | 0.000 | 0.0% (reference) |
| LaLiga (ES1) | −0.490 | −38.7% |
| Serie A (IT1) | −0.556 | −42.6% |
| Bundesliga (L1) | −0.642 | −47.4% |
| Ligue 1 (FR1) | −0.793 | −54.7% |

### Top 5 SHAP drivers (LightGBM, 2025/26 test, mean \|SHAP\|, Top-5)

| Rank | Feature | Mean \|SHAP\| (log-EUR) |
| ---: | --- | ---: |
| 1 | `international_caps` | 0.464 |
| 2 | `minutes_lag` | 0.385 |
| 3 | `age` | 0.257 |
| 4 | `league_GB1` | 0.196 |
| 5 | `goals_per90_lag` | 0.115 |

`international_caps` is a **current-profile** attribute on the players snapshot (not historically versioned). It is the strongest SHAP driver and is why established internationals (Vitinha, Pacho, Pavlović) look expensive versus a minutes/age baseline.

### 2025/26 test set — latest valuation per player, ≥ 900 lagged minutes

**Most undervalued** (highest `undervalued_zscore`; fair value = LightGBM):

| Player | Club (at valuation) | Age | Minutes lag | Market | Fair (LGBM) | Gap | z |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dani Rodríguez | RCD Mallorca | 37.5 | 2,175 | €100,000 | €1,112,938 | +€1,012,938 | +3.30 |
| Timon Weiner | Holstein Kiel | 26.9 | 2,250 | €500,000 | €4,497,541 | +€3,997,541 | +3.01 |
| Felix Passlack | VfL Bochum | 27.6 | 2,345 | €1,000,000 | €8,460,811 | +€7,460,811 | +2.92 |
| Cristhian Stuani | Girona FC | 39.6 | 1,059 | €700,000 | €5,436,781 | +€4,736,781 | +2.81 |
| Javi Sánchez | Real Valladolid CF | 28.8 | 2,031 | €800,000 | €5,970,503 | +€5,170,503 | +2.75 |

**Most overvalued** (lowest z; same filter):

| Player | Club (at valuation) | Age | Minutes lag | Market | Fair (LGBM) | Gap | z |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Jérémy Jacquet | Stade Rennais FC | 20.9 | 929 | €55,000,000 | €3,642,987 | −€51,357,013 | −3.72 |
| Aleksandar Pavlović | Bayern Munich | 22.1 | 1,458 | €90,000,000 | €5,988,600 | −€84,011,400 | −3.71 |
| Vitinha | Paris Saint-Germain | 26.3 | 2,035 | €140,000,000 | €9,716,690 | −€130,283,310 | −3.65 |
| Estéban Lepaul | Stade Rennais FC | 26.1 | 1,631 | €35,000,000 | €3,156,531 | −€31,843,469 | −3.29 |
| Willian Pacho | Paris Saint-Germain | 24.6 | 2,130 | €80,000,000 | €7,682,193 | −€72,317,807 | −3.21 |

### Paid transfers — recorded fee vs as-of LightGBM fair value

As-of join: latest model-ready valuation **on or before** `transfer_date`. Names resolved from the same R2 `players` extract.

| Player | From → to | Date | Transfer fee | Fair (LGBM) | Surplus (fair − fee) |
| --- | --- | --- | ---: | ---: | ---: |
| Trent Alexander-Arnold | Liverpool → Real Madrid | 2025-06-01 | €10,000,000 | €28,053,428 | +€18,053,428 |
| Alexander Isak | Newcastle → Liverpool | 2025-09-01 | €145,000,000 | €52,166,043 | −€92,833,957 |
| Albert Guðmundsson | Genoa → Fiorentina | 2025-07-01 | €16,800,000 | €16,802,669 | +€2,669 |

Positive surplus = buyer paid less than the model’s as-of fair value. Transfermarkt’s recorded `transfer_fee` can be a remaining fee / structured deal (the Alexander-Arnold €10m row is the upstream figure, not a reconstructed market price).

### Verified Live Fabric Run (2026-12-02) — notebooks 01–05

Frozen from the live Microsoft Fabric workspace. **Not invented.**

| Item | Value |
| --- | --- |
| Workspace | `Moneyball-Fabric-Showcase` |
| Lakehouse | `lh_moneyball` |
| Tables | 12 Bronze, 8 Silver, 8 Gold star-schema + Gold ML (`fact_player_fair_value`, `fact_model_diagnostics`, `fact_paid_transfer_eval`) + `gold_model_health` |
| MLflow | experiment `moneyball-fair-value`, run `fv-20261202T123843Z` |
| LightGBM test 2025/26 | Log R² **0.542**, MedAE **€3.62M** |
| OLS test 2025/26 | Log R² **0.387**, MedAE **€4.02M** |
| OLS peak age | **22.61** |
| Fair-value rows | **66,112** across **7,655** players, each with strictly one `is_latest_snapshot = True` |
| SHAP labels | `International Caps`, `Minutes Played (Prev. Season)`, `Player Age`, `Premier League`, `Assists / 90 (Prev. Season)`, `Goals / 90 (Prev. Season)` |
| Paid transfers evaluated | **3,437** (MAE **€7.15M**) |
| Semantic model | Direct Lake on OneLake **Moneyball Fair Value** — 11 Gold tables, 21 relationships, 13 DAX measures (pre-sprint) |
| Semi-additive latest snapshot (test split) | **2,057** players · **€28.53B** market value · **€16.18B** fair value |
| Direct Lake fallback | **0** tables (`FallbackReasonID` 0) |
| VertiPaq | **5.95 MB** (6,242,328 bytes) |
| BPA (post-hardening) | **0** errors / **73** warnings / **428** info |
| BPA hardening | Automated TOM via `sempy_labs`: warnings **179 → 73** (**−106** / **−59.2%**) |
| Report | Dark-First **Moneyball Fair Value Showcase** — pages 1–4 as listed above |

![BPA / VertiPaq before vs after](docs/assets/governance-bpa-vertipaq.png)

**After the fixed notebook 09 bind (live Fabric):** BPA errors `<!-- LIVE_FABRIC:bpa_errors_after -->` · BPA warnings `<!-- LIVE_FABRIC:bpa_warnings_after -->` · VertiPaq MB `<!-- LIVE_FABRIC:vertipaq_mb_after -->` · Direct Lake fallbacks `<!-- LIVE_FABRIC:direct_lake_fallbacks_after -->`. Calculation group Metric Switcher is already present from the first 09 run. Report page count after the first 09 run: **8**.

Regenerate the governance chart after the live run:

```bash
python3 scripts/make_graphics.py --bpa-after N --vertipaq-after-mb X --fallbacks-after 0
```

## Local tests

```bash
python -m pip install -e ".[dev,ml]"
python -m pytest
```

The suite uses synthetic fixtures plus the committed `docs/local_sprint_metrics.json`. It does not download the 200 MB snapshot.

## Microsoft Fabric reproduction

1. **Workspace + Lakehouse.** Create a Fabric workspace named `Moneyball-Fabric-Showcase` and a Lakehouse named `lh_moneyball` (or match `powerbi/semantic_model/definition/expressions.tmdl`). Trial capacity, default Spark runtime.
2. **Upload this repository** to `Files/moneyball-fabric` in the Lakehouse (Git integration or manual upload). Do not upload `data/`.
3. **Attach the Lakehouse** as the default lakehouse on notebooks `01`–`09`.
4. **Spark settings (recommended).** Enable V-Order / optimize write (notebook 03 also sets these confs). Medium pool is enough; appearances and lineups stay on Spark in notebook 01.
5. **Import and run in order** (each notebook is self-contained, idempotent overwrite, ends with `SPRINT_METRICS_<nn>` JSON + `gold_sprint_metrics`):
   1. `notebooks/01_bronze_ingest.ipynb` — HTTP GET of each `.csv.gz` with a browser User-Agent (R2 rejects empty UA), log `bronze_ingest_meta`, write `bronze_*`.
   2. `notebooks/02_silver_transform.ipynb` — types, ages, fee class, Top-5, summer 2026 flags, season stats.
   3. `notebooks/03_gold_star_schema.ipynb` — star schema + `OPTIMIZE … ZORDER`.
   4. `notebooks/04_ml_fair_value_models.ipynb` — `%pip install -q shap`, OLS + LightGBM, MLflow if available, Gold ML facts.
   5. `notebooks/05_sempy_labs_governance.ipynb` — Direct Lake on OneLake model `Moneyball Fair Value` over `lh_moneyball`, TOM relationships/measures, BPA / VertiPaq / fallback → `gold_model_health`, 4-page report.
   6. `notebooks/06_extended_data.ipynb` — scouting leagues, valuation history, transfer ROI, age curves, career features.
   7. `notebooks/07_advanced_ml.ipynb` — `%pip install -q xgboost catboost shap`, model comparison, breakout classifier, Replacement Finder.
   8. `notebooks/08_data_quality.ipynb` — Great-Expectations-style PySpark/pandas checks → `gold_data_quality_results`.
   9. `notebooks/09_semantic_model_expansion.ipynb` — `%pip install -q semantic-link-labs`, bind new Gold tables, sprint DAX + Metric Switcher calculation group, rebuild **8-page** Showcase via `update_report_from_reportjson`, re-apply Dark-First, rerun BPA.
6. **SQL endpoint.** In `expressions.tmdl`, replace `YOUR_SQL_ENDPOINT.datawarehouse.fabric.microsoft.com` if the generated Direct Lake on OneLake model is rebound to a SQL endpoint.
7. **Semantic model.** Publish `powerbi/semantic_model` (Fabric Git) or create a Direct Lake model over the Gold tables using the TMDL as the contract. Relationships and DAX live under `definition/`.
8. **Report.** Eight pages as in [`powerbi/report_blueprint.md`](powerbi/report_blueprint.md). Theme: [`powerbi/theme/emil-dark-first-theme.json`](powerbi/theme/emil-dark-first-theme.json).

Core logic is imported from `src/moneyball_fabric`. On Fabric, notebooks prepend `/lakehouse/default/Files/moneyball-fabric/src` to `sys.path`.

### Direct Lake notes

- Gold tables are the Direct Lake entities (`dim_*`, `fact_*`, `gold_*`).
- `_Measures` holds 25 DAX measures (13 core + 12 sprint): including `YoY Valuation Growth`, `Transfer ROI %`, `Undervaluation Index`, `Age-Adjusted Fair Value`, `Dynamic Top-N Rank`, peer-group similarity, BPA / VertiPaq / fallback cards. Valuation / scouting totals are **semi-additive** (latest `fact_player_fair_value[date]` per `player_id`).
- Buying-club efficiency uses the active relationship `fact_transfer[to_club_id] → dim_club`. `from_club_id` is inactive.
- `gold_model_health` is written only after a real `sempy_labs` run in Fabric; local executions store a skipped-run row and do not invent BPA counts.

## Brand kit (theme, SVG, HTML)

| Token | Hex |
| --- | --- |
| Background (Deep Cloud Blue) | `#112A46` |
| Surfaces | `#0C1D31`, `#1B3A5C`, `#2E5078` |
| Muted text | `#9FB1C6` |
| Tech Teal | `#008080` |
| Vibrant Coral | `#FF6F59` |
| Cyber Gold | `#FFC857` |
| Light text | `#F4F4F6`, `#FFFFFF` |
| Hairline | `#DDE0E4` |

Headlines: Space Grotesk / Plus Jakarta Sans. Body: Inter. Code: JetBrains Mono.

## License

MIT for this repository’s code, notebooks, TMDL, theme, and documentation. Football data remains CC0 via `dcaribou/transfermarkt-datasets`, with attribution to Transfermarkt as the original publication site. Fabric item icons in `docs/assets/fabric-icons` are from `@fabric-msft/svg-icons` (see `SOURCE.txt` there).
