> **Kurzüberblick:** Moneyball in Fabric ist ein End-to-End-Showcase für Microsoft Fabric und Power BI: Fair-Value-Modellierung des Transfermarkts der europäischen Top-5-Ligen über ein Medallion-Lakehouse, eine ökonometrische OLS-Baseline, LightGBM mit SHAP und ein Direct-Lake-Semantikmodell. Die Pipeline lädt den offenen CC0-Datensatz [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) zur Laufzeit; der Upstream-Stand ist Sommer 2026 (unvollständiges Sommertransferfenster).

# Moneyball in Fabric — Football Transfer Market Fair-Value Modeling

End-to-end Microsoft Fabric showcase for **Top-5 European domestic leagues** (Bundesliga `L1`, Premier League `GB1`, LaLiga `ES1`, Serie A `IT1`, Ligue 1 `FR1`).

The repository implements a Medallion Lakehouse, a leakage-safe temporal train/validation/test split, two fair-value models (interpretable OLS and a tree model with SHAP), Direct Lake TMDL, a dark-first Power BI theme, and a four-page report blueprint.

Model scores (MAE, R², peak age, league premiums, SHAP values) are **produced at runtime** by `notebooks/04_ml_fair_value_models.ipynb` and written to Gold. They are not hard-coded in this README.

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

## Local tests

```bash
python -m pip install -e ".[dev,ml]"
python -m pytest
```

The suite uses synthetic fixtures. It does not download the 200 MB snapshot.

## Microsoft Fabric reproduction

1. **Workspace + Lakehouse.** Create a Fabric workspace and a Lakehouse named `moneyball_lh` (or match the name in `powerbi/semantic_model/definition/expressions.tmdl`).
2. **Upload this repository** to `Files/moneyball-fabric` in the Lakehouse (Git integration or manual upload). Do not upload `data/`.
3. **Attach the Lakehouse** as the default lakehouse on notebooks `01`–`05`.
4. **Spark settings (recommended).** Enable V-Order / optimize write (notebook 03 also sets these confs). Medium pool is enough; appearances and lineups stay on Spark in notebook 01.
5. **Run in order.**
   1. `notebooks/01_bronze_ingest.ipynb` — HTTP GET of each `.csv.gz` with a browser User-Agent (R2 rejects empty UA), log `bronze_ingest_meta`, write `bronze_*`.
   2. `notebooks/02_silver_transform.ipynb` — types, ages, fee class, Top-5, summer 2026 flags, season stats.
   3. `notebooks/03_gold_star_schema.ipynb` — star schema + `OPTIMIZE … ZORDER`.
   4. `notebooks/04_ml_fair_value_models.ipynb` — OLS + tree, MLflow if available, Gold ML facts.
   5. `notebooks/05_sempy_labs_governance.ipynb` — BPA, VertiPaq, Direct Lake fallback reasons → `gold_model_health`. Set `WORKSPACE` and `DATASET` to the published model.
6. **SQL endpoint.** In `expressions.tmdl`, replace `YOUR_SQL_ENDPOINT.datawarehouse.fabric.microsoft.com` and `moneyball_lh` with the Lakehouse SQL endpoint.
7. **Semantic model.** Publish `powerbi/semantic_model` (Fabric Git) or create a Direct Lake model over the Gold tables using the TMDL as the contract. Relationships and DAX live under `definition/`.
8. **Report.** Create a Power BI report with four pages as in [`powerbi/report_blueprint.md`](powerbi/report_blueprint.md). Import [`powerbi/theme/emil-dark-first-theme.json`](powerbi/theme/emil-dark-first-theme.json).

Core logic is imported from `src/moneyball_fabric`. On Fabric, notebooks prepend `/lakehouse/default/Files/moneyball-fabric/src` to `sys.path`.

### Direct Lake notes

- Gold tables are the Direct Lake entities (`dim_*`, `fact_*`).
- `_Measures` holds the report KPI DAX: `Market Value EUR`, `Fair Value EUR`, `Valuation Gap EUR`, `Valuation Gap %`, `Undervalued Score`, `Paid Transfer Fee EUR`, `Transfer Surplus EUR`, `Club Transfer Efficiency %`, `Model MAE EUR`, `Model R2 Log`.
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
