# Data sources and licensing

Every table in this project comes from a **single** openly licensed extract. No second source was added.

## Primary source (used)

| Item | Value |
| --- | --- |
| Dataset | [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) |
| Original publication site | [Transfermarkt](https://www.transfermarkt.co.uk/) |
| License | [CC0-1.0](https://github.com/dcaribou/transfermarkt-datasets/blob/master/LICENSE) |
| Distribution | Public Cloudflare R2, no login: `https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/` |
| Ingest | Notebook `01_bronze_ingest.ipynb` (browser User-Agent; R2 rejects empty UA) |
| Local verification | `scripts/local_sprint_metrics.py` against `/tmp/moneyball-r2` |

Attribution: football data © Transfermarkt, packaged by `dcaribou/transfermarkt-datasets` under CC0. This project is not affiliated with Transfermarkt.

## License decision — no second source

The sprint asked to add a second source **only if** it is clearly openly licensed and stably downloadable. After exhausting the Transfermarkt extract:

- The 12 bronze tables already in notebook 01 (`competitions`, `clubs`, `players`, `player_valuations`, `transfers`, `appearances`, `games`, `club_games`, `game_events`, `game_lineups`, `countries`, `national_teams`) cover historical fees, the full player-valuation time series, match results, club-game rows, and appearances.
- Notebook 06 consumes the tables that were previously unused in Gold (`transfers` history, full `player_valuations`, `games` + `club_games`, `appearances`, and the full `competitions` list).
- Paid APIs, login-gated scrapes, and commercial football-data products are out of scope (and this repo never creates paid cloud resources).

**Decision:** stay on CC0 Transfermarkt only. Documented in `docs/local_sprint_metrics.json` as `"second_source": "none_cc0_transfermarkt_only"`.

## What is **not** in this extract

Local parse of `competitions.csv.gz` on 2026-12-02 (same R2 freeze as the README Top-5 benchmark): **65** competition rows. IDs `L2`, `GB2`, `ES2`, `IT2`, `FR2`, `NL2`, `PO2` are **absent**. There is no 2. Bundesliga, EFL Championship, LaLiga2, Serie B, or Ligue 2 in this snapshot.

`docs/local_sprint_metrics.json` records `"second_tier_competition_ids_present": []`.

Scouting beyond the Top-5 therefore uses **other first-tier domestic leagues that are in the extract**, not second tiers.

## Analytical scope (notebooks 06–08)

**Top-5 first tier** (notebooks 02–05 Gold star / fair-value freeze):

`L1` Bundesliga · `GB1` Premier League · `ES1` LaLiga · `IT1` Serie A · `FR1` Ligue 1

**Scouting first tiers** (notebook 06 Gold extension), all present as `type = domestic_league` in the 65-row competitions file:

| ID | League (config display name) |
| --- | --- |
| NL1 | Eredivisie |
| PO1 | Liga Portugal |
| BE1 | Jupiler Pro League |
| DK1 | Superliga |
| A1 | Austrian Bundesliga |
| SC1 | Scottish Premiership |
| TR1 | Süper Lig |
| C1 | Swiss Super League |
| GR1 | Super League 1 |
| NO1 | Eliteserien |
| SE1 | Allsvenskan |
| PL1 | Ekstraklasa |
| RO1 | Romanian Superliga |
| TS1 | Chance Liga |
| SER1 | Super Liga Srbije |
| KR1 | HNL |

Together these 21 IDs are `ANALYTICAL_COMPETITION_IDS` in `src/moneyball_fabric/config.py`.

Other first-tier leagues exist in the extract (for example `ARG1`, `BRA1`, `MLS1`, `JAP1`, `SA1`) and stay in Bronze. They are **not** in the analytical Gold scouting set so the sprint stays focused on European domestic pathways into the Top-5.

## Bronze tables used by the extended pipeline

| Table | Used for |
| --- | --- |
| `transfers` | Historical fees → `fact_transfers_roi` (fee vs market-value delta 12 / 24 months later) |
| `player_valuations` | Full time series → `fact_player_valuation_history` (YoY growth) and age-curve fit |
| `games` + `club_games` | Club-level results / availability context in Silver |
| `appearances` | Minutes, goals, assists → season stats, career / minutes-efficiency / availability features (`fact_player_career`) |
| `competitions` | `dim_league_tier` + league-strength index |

## Snapshot cut-off (unchanged)

Upstream freeze **summer-2026**. Hard dates (do not treat the 2026 summer window as complete):

- `games.date` max **2026-07-06**
- `appearances.date` max **2026-06-28**
- `player_valuations.date` max **2026-06-12**
- `players.last_season` max **2025**
