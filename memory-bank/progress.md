# Progress — ecommerce-attribution-dbt

## Block roadmap

| Block | Theme | Status |
|---|---|---|
| 1 | Governance, environment verification, project scaffold + seeds | Complete |
| 2 | Staging layer: cleaning, typing, de-duplication, SQLFluff green | Complete |
| 3 | Intermediate layer: journey stitching and sessionization | Planned |
| 4 | Attribution and financial models (time-decay, CAC, ROAS, POAS, log-log) | Planned |
| 5 | Marts, tests, documentation and full `dbt build` verification | Planned |

## Block 1 deliverables

- [x] `AGENTS.md` governance contract
- [x] `.clinerules/01-analytics-engineering-rules.md`
- [x] `memory-bank/` (project brief, product, patterns, tech, active, progress)
- [x] `dbt_project.yml`, `packages.yml`, `profiles.example.yml`
- [x] `requirements.txt`, `.sqlfluff`, `.gitignore`
- [x] `macros/generate_schema_name.sql`
- [x] `scripts/generate_synthetic_data.py` (deterministic, seed 42)
- [x] `seeds/_seeds__schema.yml`
- [x] Generate the four seed CSVs
- [x] `dbt deps`, `dbt parse`, `dbt debug`, `dbt seed --full-refresh`
- [x] `sqlfluff lint macros/`
- [x] Verify BigQuery `raw` row counts
- [x] `dbt test` (12 seed data tests) green

## Verification log (Block 1, executed 2026-12-13)

| Command | Result |
|---|---|
| `dbt debug` | PASS - BigQuery EU service-account connection OK (project `ecommerce-attribution-dbt`, dataset `raw`) |
| `python scripts/generate_synthetic_data.py` | PASS - invariant assertions hold; byte-identical on re-run |
| `dbt deps` | PASS - `dbt-labs/dbt_utils` 1.4.2 installed |
| `dbt parse` | PASS - manifest built (only the expected "unused model paths" warning) |
| `dbt seed --full-refresh` | PASS - 4 seed tables loaded (28,944 rows total) |
| `sqlfluff lint macros/` | PASS - exit 0 (macro file skipped by the dbt templater, as expected) |
| BigQuery audit (google-cloud-bigquery) | `raw_sessions` 18,000 / `raw_touchpoints` 24,000 / `raw_orders` 2,488 / `raw_ad_spend` 1,456 |
| `dbt test` | PASS - 12/12 data tests green |

### Seed row counts and profile

| Table | Rows | Notes |
|---|---|---|
| `raw_sessions` | 18,000 | 7,500 journey users, mean 2.40 sessions/user |
| `raw_touchpoints` | 24,000 | 23,880 base + 120 exact duplicates; 239 messy-channel rows |
| `raw_orders` | 2,488 | 94.9% completed / 2.5% cancelled / 2.6% refunded; 113 untracked |
| `raw_ad_spend` | 1,456 | 8 campaigns x 182 calendar days |

### Column-type confirmation (`raw_orders`)

`order_id` STRING, `user_id` STRING, `order_timestamp` TIMESTAMP,
`order_status` STRING, five revenue columns NUMERIC, `is_first_order` BOOLEAN,
`country_code` STRING.

### Economics snapshot

- Total media spend: ~101,527 EUR; completed net revenue: ~166,984 EUR;
  blended ROAS ~1.64.
- Channel ROAS: `meta_ads` 1.23, `google_ads` 1.16, `email` 4.75,
  `organic` n/a (zero paid spend).

## Block 2 deliverables

- [x] `models/staging/stg_sessions.sql` (view; cleaning + `session_duration_seconds` + `session_date`)
- [x] `models/staging/stg_touchpoints.sql` (view; deterministic de-duplication + clean channel/UTM)
- [x] `models/staging/stg_orders.sql` (view; `contribution_margin_eur` + `is_completed` + `is_attributable` + `order_date`)
- [x] `models/staging/stg_ad_spend.sql` (view; `ctr` + `cpc_eur`)
- [x] `models/staging/_stg__models.yml` (grain/column docs + 21 generic/package tests)
- [x] Removed obsolete `models/staging/.gitkeep`
- [x] Hardened `.gitignore` (`.env.*`, `*.py[cod]`, `.pytest_cache/`, `desktop.ini`)

### Staging model row counts

| View | Rows | Notes |
|---|---|---|
| `stg_sessions` | 18,000 | unchanged grain from raw |
| `stg_touchpoints` | 23,880 | 24,000 raw minus 120 exact duplicates |
| `stg_orders` | 2,488 | unchanged grain from raw |
| `stg_ad_spend` | 1,456 | 8 campaigns x 182 days |

## Verification log (Block 2, executed 2026-12-13)

| Command | Result |
|---|---|
| `sqlfluff lint models/staging/` | PASS - exit 0 |
| `dbt build --select staging` | PASS - 25/25 (4 view models + 21 data tests), 0 errors |
| BigQuery staging row counts | `stg_sessions` 18,000 / `stg_touchpoints` 23,880 / `stg_orders` 2,488 / `stg_ad_spend` 1,456 |
| `git status --ignored` (read-only) | Only expected ignored artifacts; no secrets exposed |
| `.gitignore` `git check-ignore` | critical files tracked; `.env.*`, `*.py[cod]`, `.pytest_cache/`, `desktop.ini` ignored |

