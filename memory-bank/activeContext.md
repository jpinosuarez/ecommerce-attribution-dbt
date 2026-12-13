# Active Context — ecommerce-attribution-dbt

## Current block

**Block 1 — Governance Initialization, Environment Verification & Project
Scaffold + Seeds.**

## Environment facts confirmed

- Repository root: `c:\dev\ecommerce-attribution-dbt` (Windows).
- `.venv` Python 3.13.6 with dbt-core 1.13.0b1, dbt-bigquery 1.12.5,
  sqlfluff 4.6.0.
- Global profile `~/.dbt/profiles.yml`:
  - profile `ecommerce_attribution`
  - `method: service-account`
  - `project: ecommerce-attribution-dbt`
  - `dataset: raw`
  - `location: EU`
  - `keyfile: C:/Users/pinos/.gcp/bq-attribution-key.json`
- No `BQ_PROJECT_ID` / `BQ_KEYFILE_PATH` env vars are needed locally; the global
  profile is used directly.

## Decisions carried into Block 1

- `raw_ad_spend` covers the **full** window: 8 campaigns x 182 days = 1,456 rows
  (zero missing spend dates for `dim_dates` joins).
- `net_revenue_eur = round(gross_revenue_eur - discount_eur, 2)` (shipping is
  **not** added to net revenue).
- Order status mix: ~94% `completed`, ~3% `cancelled`, ~3% `refunded`.
- `touchpoint_type` belongs strictly to
  `['ad_click', 'email_click', 'organic_visit', 'retargeting_click']`.
- `macros/generate_schema_name.sql` maps custom schemas exactly to
  `raw` / `staging` / `intermediate` / `marts`.
- `.sqlfluff` omits `profiles_dir` and uses the default `~/.dbt/profiles.yml`.

## Verification status

Block 1 verification is complete and green:

- `dbt debug`: BigQuery EU service-account connection OK.
- `python scripts/generate_synthetic_data.py`: deterministic, byte-identical on
  re-run; all invariant assertions pass.
- `dbt deps` / `dbt parse`: clean (only the expected unused-model-path warning
  until Block 2 adds models).
- `dbt seed --full-refresh`: loaded `raw_sessions` 18,000, `raw_touchpoints`
  24,000, `raw_orders` 2,488, `raw_ad_spend` 1,456.
- `sqlfluff lint macros/`: exit 0.
- `dbt test`: 12/12 seed data tests pass.

Next: **Block 2** - staging models (`stg_`) with cleaning, typed casts,
de-duplication and messy-channel normalisation. See `progress.md` for the full
log.
