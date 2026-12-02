# Architecture

End-to-end flow: CC0 Transfermarkt on Cloudflare R2 → Medallion Lakehouse `lh_moneyball` → fair-value models → Direct Lake semantic model **Moneyball Fair Value** → 8-page report **Moneyball Fair Value Showcase**.

Publication Dark-First graphics (SVG + PNG) live in [`docs/assets/`](assets/). The architecture drawing uses official Microsoft Fabric item-icon path data from npm `@fabric-msft/svg-icons@13.0.0` (see [`docs/assets/fabric-icons/SOURCE.txt`](assets/fabric-icons/SOURCE.txt)).

![Architecture](architecture.svg)

```mermaid
flowchart LR
  R2["Cloudflare R2<br/>dcaribou/transfermarkt-datasets<br/>csv.gz · CC0 · no auth"] --> NB01["01_bronze_ingest"]
  NB01 --> B["Bronze Delta<br/>bronze_* · full 12-table extract"]
  B --> NB02["02_silver_transform"]
  NB02 --> S5["Silver Top-5<br/>L1 GB1 ES1 IT1 FR1"]
  B --> NB06["06_extended_data"]
  NB06 --> SA["Silver analytical<br/>Top-5 + 16 scouting first tiers"]
  S5 --> NB03["03_gold_star_schema"]
  NB03 --> G5["Gold star<br/>dims + facts · V-Order"]
  SA --> GE["Gold extended<br/>history · ROI · age curve<br/>career · league tier"]
  G5 --> NB04["04_ml_fair_value_models"]
  NB04 --> ML["OLS + LightGBM + SHAP<br/>MLflow moneyball-fair-value"]
  GE --> NB07["07_advanced_ml"]
  NB07 --> ADV["LGBM vs XGB vs CatBoost<br/>similarity · diagnostics"]
  G5 --> NB08["08_data_quality"]
  GE --> NB08
  NB08 --> DQ["gold_data_quality_results"]
  ML --> G5
  ADV --> GE
  G5 --> NB05["05_sempy_labs_governance"]
  NB05 --> SM["Direct Lake<br/>Moneyball Fair Value"]
  SM --> P4["Showcase pages 1–4"]
  GE --> NB09["09_semantic_model_expansion"]
  ADV --> NB09
  DQ --> NB09
  SM --> NB09
  NB09 --> P8["Showcase pages 1–8<br/>Dark-First theme<br/>Metric Switcher calc group"]
```

## Run order in Fabric

Import and run **top-to-bottom**, default Spark runtime, Lakehouse `lh_moneyball` attached:

1. `notebooks/01_bronze_ingest.ipynb`
2. `notebooks/02_silver_transform.ipynb`
3. `notebooks/03_gold_star_schema.ipynb`
4. `notebooks/04_ml_fair_value_models.ipynb`
5. `notebooks/05_sempy_labs_governance.ipynb` — Direct Lake model + 4-page report (already live-verified)
6. `notebooks/06_extended_data.ipynb` — Bronze→Silver→Gold extension
7. `notebooks/07_advanced_ml.ipynb` — `%pip install -q xgboost catboost shap`
8. `notebooks/08_data_quality.ipynb`
9. `notebooks/09_semantic_model_expansion.ipynb` — bind new tables, sprint DAX, calculation group, **8-page** `update_report_from_reportjson`

Each notebook is idempotent (Delta overwrite) and ends with a `SPRINT_METRICS_<nn>` JSON cell plus a write to `gold_sprint_metrics`.

## Lakehouse Gold tables

**Core star (notebooks 03–05):** `dim_date`, `dim_season`, `dim_player`, `dim_club`, `dim_competition`, `fact_player_valuation`, `fact_player_season_stats`, `fact_transfer`, `fact_player_fair_value`, `fact_paid_transfer_eval`, `fact_model_diagnostics`, `gold_model_health`.

**Sprint extension (notebooks 06–08):** `dim_league_tier`, `dim_age_curve`, `fact_age_curve_point`, `fact_player_valuation_history`, `fact_transfers_roi`, `fact_player_career`, `fact_player_similarity`, `gold_model_diagnostics` (expanded), `gold_data_quality_results`, `gold_sprint_metrics`.
