# Active Context — ecommerce-attribution-dbt

## Current block

**Block 2 — Staging Layer (`stg_`) & Data Quality Contracts — COMPLETE.**

Block 1 (governance, environment verification, scaffold + seeds) is complete.
Block 2 adds four staging views over the raw seeds with cleaning, typing,
de-duplication and 21 generic/package data tests.

### Block 2 decisions

- Channel normalisation is `replace(trim(lower(channel)), ' ', '_')` in all four
  staging models. This is required because one injected messy variant is
  `"Meta Ads"` (title-cased with a space); `TRIM(LOWER(...))` alone would yield
  `"meta ads"` and fail the `accepted_values` contract.
- Country codes use `trim(upper(country_code))` → `['DE', 'AT', 'CH']` (ISO
  3166-1 alpha-2 convention).
- `campaign_id` uses `nullif(trim(campaign_id), '')` in `stg_sessions` and
  `stg_touchpoints`.
- `stg_touchpoints` removes the 120 exact duplicate rows with
  `qualify row_number() over (partition by touchpoint_id order by event_timestamp asc, session_id asc) = 1`.
- `stg_orders` adds `contribution_margin_eur = round(net_revenue_eur - cogs_eur, 2)`,
  `is_completed`, `is_attributable` and `order_date`.
- `stg_ad_spend` adds `ctr` and `cpc_eur`; both are NULL on zero-volume organic
  campaign-days by design.

### Block 2 verification (executed 2026-12-13)

- `.venv/Scripts/sqlfluff lint models/staging/`: exit 0.
- `.venv/Scripts/dbt build --select staging`: PASS=25 (4 view models + 21 data
  tests), WARN=0, ERROR=0.
- BigQuery staging row counts (read-only audit): `stg_sessions` 18,000,
  `stg_touchpoints` 23,880 (24,000 raw minus 120 exact duplicates),
  `stg_orders` 2,488, `stg_ad_spend` 1,456.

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

Next: **Block 3** - intermediate layer (`int_`) journey stitching and
sessionization, consuming only `stg_` models. See `progress.md` for the full
log.
