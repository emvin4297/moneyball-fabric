> **Kurzüberblick:** Moneyball in Fabric ist ein End-to-End-Showcase für Microsoft Fabric und Power BI: Fair-Value-Modellierung des Transfermarkts der europäischen Top-5-Ligen über ein Medallion-Lakehouse, eine ökonometrische OLS-Baseline, LightGBM mit SHAP und ein Direct-Lake-Semantikmodell. Die Pipeline lädt den offenen CC0-Datensatz [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) zur Laufzeit; der Upstream-Stand ist Sommer 2026 (unvollständiges Sommertransferfenster).

# Moneyball in Fabric — Football Transfer Market Fair-Value Modeling

End-to-end Microsoft Fabric showcase for **Top-5 European domestic leagues** (Bundesliga `L1`, Premier League `GB1`, LaLiga `ES1`, Serie A `IT1`, Ligue 1 `FR1`).

The repository implements a Medallion Lakehouse, a leakage-safe temporal train/validation/test split, two fair-value models (interpretable OLS and a tree model with SHAP), Direct Lake TMDL, a dark-first Power BI theme, and a four-page report blueprint.

Notebooks still compute scores at runtime and write them to Gold. The **Verified Benchmark Results** section below is a frozen copy of one live R2 run (`scripts/r2_validation.py`, 2 December 2026 UTC) — it contains only numbers produced by that run.

## Showcase Preview

Live Dark-First Power BI report **Moneyball Fair Value Showcase** in workspace `Moneyball-Fabric-Showcase`, bound to Direct Lake on OneLake semantic model **Moneyball Fair Value**.

**Page 1 — Executive Overview.** Latest-snapshot market value versus LightGBM fair value by league, plus the most undervalued test-split players.

![Executive Overview](docs/assets/report-p1-executive-overview.png)

**Page 2 — Undervalued XI & Scouting.** Single-row scouting shortlist (`Player`, `Position`, `Club`) with human-readable primary SHAP drivers.

![Undervalued XI & Scouting](docs/assets/report-p2-undervalued-scouting.png)

**Page 3 — Model Explainability.** OLS vs LightGBM diagnostics across splits, and top-3 SHAP drivers per player (`Primary Driver`, `Secondary Driver`, `Third Driver`) with one row per player.

![Model Explainability](docs/assets/report-p3-model-explainability.png)

**Page 4 — Club Transfer Efficiency.** Buying-club paid fees, transfer surplus, and efficiency on evaluated paid transfers.

![Club Transfer Efficiency](docs/assets/report-p4-club-transfer-efficiency.png)

**Direct Lake star schema** in the Fabric model view over Lakehouse `lh_moneyball`.

![Direct Lake star schema](docs/assets/direct-lake-star-schema.png)

## Architecture

![Architecture](docs/architecture.svg)

```mermaid
flowchart LR
  R2["Cloudflare R2<br/>dcaribou/transfermarkt-datasets<br/>csv.gz · no auth"] --> B["Bronze Delta<br/>bronze_* · full extract<br/>ETag / Last-Modified / row_count"]
  B --> S["Silver<br/>types · age · fee class<br/>Top-5 filter · summer 2026 flags<br/>season stats / per-90"]
  S --> G["Gold star schema<br/>dims + facts · V-Order / ZORDER"]
  G --> DS["Fabric Data Science<br/>OLS log-MV · LightGBM + SHAP<br/>MLflow"]
  DS --> G
  G --> SM["Direct Lake semantic model<br/>TMDL + DAX · sempy_labs BPA"]
  SM --> PBI["Power BI · 4 pages<br/>dark-first theme"]
```

## Dataset, license, and cut-off

| Item | Value |
| --- | --- |
| Source | [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) |
| Original site | [Transfermarkt](https://www.transfermarkt.co.uk/) |
| Dataset license | [CC0-1.0](https://github.com/dcaribou/transfermarkt-datasets/blob/master/LICENSE) |
| Distribution | Public Cloudflare R2 (no login): `https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/` |
| This repository | MIT (`LICENSE`) |

**Do not commit the extract.** Bronze notebook 01 downloads `.csv.gz` at runtime (about 200 MB uncompressed across tables).

**Upstream snapshot freeze (summer 2026).** Collection paused; treat the following as hard cut-offs, not as a live market:

- `games.date` up to **2026-07-06**
- `appearances.date` up to **2026-06-28**
- `player_valuations.date` up to **2026-06-12**
- `players.last_season` max **2025**
- The **2026 summer transfer window is incomplete**. Silver/Gold set `is_incomplete_summer_2026` on transfers dated 2026-06-01 … 2026-08-31 and `is_post_snapshot_cutoff` when the date is after 2026-07-06.

Bronze stores the **full** R2 extract. Silver/Gold analytical tables apply `competition_id ∈ {L1, GB1, ES1, IT1, FR1}`.

Attribution: football data © Transfermarkt, packaged by `dcaribou/transfermarkt-datasets` under CC0. This project is not affiliated with Transfermarkt.

## Repository layout

```
src/moneyball_fabric/     # Tested transforms, features, OLS, trees, gap scoring
notebooks/                # Fabric PySpark orchestration (01–05)
tests/                    # pytest: fees, age/per-90, splits, models, notebooks
powerbi/semantic_model/   # Direct Lake TMDL
powerbi/theme/            # Dark-first Power BI theme (personal brand kit)
powerbi/report_blueprint.md
docs/architecture.svg
docs/assets/              # Live Fabric report + star-schema screenshots
```

## Fair-value methodology

**Target.** `log(market_value_in_eur)` at each historical valuation date (Top-5 club at that date).

**Features.** Age and age² at the valuation date; position and league fixed effects; **lagged** season performance (minutes, goals/90, assists/90, appearance share) from the previous season only; `international_caps` and `international_goals` from the current players snapshot (not historically versioned — interpret as career-to-date at extract time).

**Split (observation season, July–June).**

| Split | Season start year | Label |
| --- | --- | --- |
| Train | ≤ 2023 | 2023/24 and earlier |
| Validation | 2024 | 2024/25 |
| Test | 2025 | 2025/26 |

The same player may appear in several splits at different dates. Observation keys `(player_id, date)` do not overlap. Lagged stats are strictly from `season - 1`.

**Model 1 — OLS.** Interpretable `statsmodels` OLS: coefficients, standard errors, implied peak age `-β_age / (2 β_age²)`, league premiums versus Premier League (`GB1`).

**Model 2 — tree.** LightGBM, with XGBoost or `HistGradientBoostingRegressor` fallback. Same feature set plus interactions (`age × goals/90_lag`, `age × minutes_lag`, `appearance_share × goals/90_lag`). Per-row top SHAP drivers explain under/over-valuation.

**Outputs.** `fact_player_fair_value` (observed MV, OLS and tree fair value, residual, gap EUR and %, undervalued z-score, SHAP drivers, model version) and `fact_model_diagnostics`. Paid transfers (`transfer_fee > 0`) are compared to the latest fair value **on or before** the transfer date.

**Fee coding.** Upstream contract: `transfer_fee` is null if unknown, `0` if free, `> 0` if paid. Silver keeps that distinction (`fee_class` = `unknown` / `free` / `paid`).

## Verified Benchmark Results (R2 Snapshot, Cut-off Summer 2026)

Frozen run against the public Cloudflare R2 extract. **Not invented.** Reproduce with `python3 scripts/r2_validation.py` after downloading `.csv.gz` files to `/tmp/moneyball-r2` (never commit the extract).

| Field | Value |
| --- | --- |
| Run finished (UTC) | 2026-12-02T11:39:32+00:00 |
| R2 `Last-Modified` | Sat, 05 Sep 2026 09:12:02 GMT |
| Snapshot label | `summer-2026-freeze` |
| Tree backend | LightGBM |
| Temporal leakage | none (`assert_no_temporal_leakage` passed) |
| Fact FK orphans (`player_id` / `club_id` / `competition_id`) | 0 |
| Paid-transfer as-of matches | 3,437 |

### Bronze / Silver / Gold row counts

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

### OLS vs LightGBM — validation & test

Target: `log(market_value_in_eur)`. EUR errors are on `exp(prediction)` vs observed market value.

| Model | Split | n | Log R² | Log RMSE | EUR MAE | EUR MedAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| OLS | validation (2024/25) | 4,889 | 0.410 | 1.008 | €9,723,049 | €3,635,398 |
| OLS | test (2025/26) | 5,134 | 0.387 | 1.051 | €10,220,551 | €4,018,578 |
| LightGBM | validation (2024/25) | 4,889 | 0.582 | 0.849 | €8,097,085 | €3,258,021 |
| LightGBM | test (2025/26) | 5,134 | 0.542 | 0.909 | €8,778,721 | €3,622,332 |

Train (n = 56,089): OLS Log R² 0.564 / Log RMSE 0.955 / EUR MAE €6,873,107 / EUR MedAE €2,074,356. LightGBM Log R² 0.745 / Log RMSE 0.731 / EUR MAE €4,482,394 / EUR MedAE €1,670,065.

### Econometric OLS (train)

| Quantity | Estimate |
| --- | --- |
| n | 56,089 |
| Log R² (adj.) | 0.564 (0.563) |
| `age` | 0.4974 (SE 0.0101) |
| `age²` | −0.01100 (SE 0.00018) |
| Peak age −β_age / (2 β_age²) | **22.61 years** |

The vertex is younger than typical “peak market-value age” figures in the football literature because lagged minutes and per-90 rates already carry most of the productivity–age channel in this specification.

League log-premiums versus Premier League (`GB1` reference), converted with `exp(β) − 1`:

| League | Log premium vs GB1 | % vs Premier League |
| --- | ---: | ---: |
| Premier League (GB1) | 0.000 | 0.0% (reference) |
| LaLiga (ES1) | −0.490 | −38.7% |
| Serie A (IT1) | −0.556 | −42.6% |
| Bundesliga (L1) | −0.642 | −47.4% |
| Ligue 1 (FR1) | −0.793 | −54.7% |

### Top 5 SHAP drivers (LightGBM, 2025/26 test, mean \|SHAP\|)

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

### Verified Live Fabric Run (2026-12-02)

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
| Semantic model | Direct Lake on OneLake **Moneyball Fair Value** — 11 Gold tables, 21 relationships, 13 DAX measures |
| Semi-additive latest snapshot (test split) | **2,057** players · **€28.53B** market value · **€16.18B** fair value |
| Direct Lake fallback | **0** tables (`FallbackReasonID` 0) |
| VertiPaq | **5.95 MB** (6,242,328 bytes) |
| BPA (post-hardening) | **0** errors / **73** warnings / **428** info |
| BPA hardening | Automated TOM via `sempy_labs`: warnings **179 → 73** (**−106** / **−59.2%**) |
| Report | Dark-First **Moneyball Fair Value Showcase** — `Executive Overview`, `Undervalued XI & Scouting`, `Model Explainability`, `Club Transfer Efficiency`. Display headers `Player`, `Position`, `Club`, `Primary Driver`, `Secondary Driver`, `Third Driver`; Page 3 is one row per player. |

## Local tests

```bash
python -m pip install -e ".[dev,ml]"
python -m pytest
```

The suite uses synthetic fixtures. It does not download the 200 MB snapshot.

## Microsoft Fabric reproduction

1. **Workspace + Lakehouse.** Create a Fabric workspace named `Moneyball-Fabric-Showcase` and a Lakehouse named `lh_moneyball` (or match `powerbi/semantic_model/definition/expressions.tmdl`).
2. **Upload this repository** to `Files/moneyball-fabric` in the Lakehouse (Git integration or manual upload). Do not upload `data/`.
3. **Attach the Lakehouse** as the default lakehouse on notebooks `01`–`05`.
4. **Spark settings (recommended).** Enable V-Order / optimize write (notebook 03 also sets these confs). Medium pool is enough; appearances and lineups stay on Spark in notebook 01.
5. **Run in order.**
   1. `notebooks/01_bronze_ingest.ipynb` — HTTP GET of each `.csv.gz` with a browser User-Agent (R2 rejects empty UA), log `bronze_ingest_meta`, write `bronze_*`.
   2. `notebooks/02_silver_transform.ipynb` — types, ages, fee class, Top-5, summer 2026 flags, season stats.
   3. `notebooks/03_gold_star_schema.ipynb` — star schema + `OPTIMIZE … ZORDER`.
   4. `notebooks/04_ml_fair_value_models.ipynb` — `%pip install shap`, OLS + tree, MLflow if available, Gold ML facts.
   5. `notebooks/05_sempy_labs_governance.ipynb` — Direct Lake on OneLake model `Moneyball Fair Value` over `lh_moneyball`, TOM relationships/measures, BPA / VertiPaq / fallback → `gold_model_health`.
6. **SQL endpoint.** In `expressions.tmdl`, replace `YOUR_SQL_ENDPOINT.datawarehouse.fabric.microsoft.com` if the generated Direct Lake on OneLake model is rebound to a SQL endpoint.
7. **Semantic model.** Publish `powerbi/semantic_model` (Fabric Git) or create a Direct Lake model over the Gold tables using the TMDL as the contract. Relationships and DAX live under `definition/`.
8. **Report.** Create a Power BI report with four pages as in [`powerbi/report_blueprint.md`](powerbi/report_blueprint.md). Import [`powerbi/theme/emil-dark-first-theme.json`](powerbi/theme/emil-dark-first-theme.json).

Core logic is imported from `src/moneyball_fabric`. On Fabric, notebooks prepend `/lakehouse/default/Files/moneyball-fabric/src` to `sys.path`.

### Direct Lake notes

- Gold tables are the Direct Lake entities (`dim_*`, `fact_*`).
- `_Measures` holds the report KPI DAX: `Market Value EUR`, `Fair Value EUR`, `Fair Value OLS EUR`, `Valuation Gap EUR`, `Valuation Gap %`, `Undervalued Score`, `Players Evaluated`, `Paid Transfer Fee EUR`, `Transfer Surplus EUR`, `Club Transfer Efficiency %`, `Model MAE EUR`, `Model R2 Log`. Valuation / scouting totals are **semi-additive** (latest `fact_player_fair_value[date]` per `player_id`).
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

Headlines: Space Grotesk / Plus Jakarta Sans. Body: Inter. Code: JetBrains Mono.

## License

MIT for this repository’s code, notebooks, TMDL, theme, and documentation. Football data remains CC0 via `dcaribou/transfermarkt-datasets`, with attribution to Transfermarkt as the original publication site.
