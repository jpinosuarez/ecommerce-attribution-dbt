# Analytics Engineering Rules — BigQuery + dbt Core

These rules are mandatory for every model, seed, macro and test in
`ecommerce-attribution-dbt`.

## 1. BigQuery Standard SQL Conventions

- Use **BigQuery Standard SQL** only — never Legacy SQL.
- Division must use `SAFE_DIVIDE(numerator, denominator)` to avoid
  divide-by-zero errors.
- Time arithmetic must use `TIMESTAMP_DIFF(end, start, unit)` and
  `DATETIME_DIFF` / `DATE_DIFF` explicitly; never subtract timestamps directly.
- Use `QUALIFY` to de-duplicate or filter window-function results instead of
  wrapping queries in extra subqueries.
- Monetary values must be typed **`NUMERIC`** (never `FLOAT64`). Cast seeds and
  computed revenue to `NUMERIC` with explicit precision/scale when needed.
- Prefer explicit column lists over `SELECT *` in any persistent (table) model;
  `SELECT * FROM final` is allowed only inside the modular CTE pattern.
- Use `SAFE_CAST` for defensive type conversion.

## 2. Naming Conventions

| Object | Prefix | Example |
|---|---|---|
| Raw seed / source | `raw_` | `raw_sessions` |
| Staging model | `stg_` | `stg_raw_sessions` |
| Intermediate model | `int_` | `int_user_journeys` |
| Dimension | `dim_` | `dim_channels` |
| Fact | `fct_` | `fct_order_attribution` |
| Business mart | `mart_` | `mart_marketing_performance` |

- Snake_case everywhere; plural nouns for collections.
- Primary keys end with `_id`; timestamps end with `_at`; dates end with
  `_date`; monetary fields end with `_eur`.
- Aliasing must be explicit (`AS`) for both tables and columns.

## 3. Modular CTE Pattern

Every model follows exactly four CTEs, in this order:

```sql
WITH
import AS (
    -- bring in referenced models / seeds, no business logic
    SELECT * FROM {{ ref('raw_sessions') }}
),

logical AS (
    -- all joins, cleaning, calculations and business logic
    SELECT * FROM import
),

final AS (
    -- final shaping, renaming, ordering of columns
    SELECT * FROM logical
)

SELECT * FROM final
```

- `import`: only `ref()` / `source()` reads.
- `logical`: joins, filters, CASE expressions, window functions.
- `final`: rename, cast, reorder, apply quality gates.
- The outermost statement is always `SELECT * FROM final`.

## 4. Parameterized dbt Vars

These variables are defined in `dbt_project.yml` and must be referenced via
`{{ var('...') }}`; never hard-code their values:

| Var | Default | Meaning |
|---|---|---|
| `attribution_lookback_days` | `30` | Days of touchpoints to consider before an order |
| `time_decay_half_life_days` | `7` | Half-life for time-decay attribution weighting |
| `budget_reallocation_guardrail_pct` | `0.30` | Max share of budget shifted between channels per cycle |

## 5. SQLFluff Compliance

- All SQL must pass `sqlfluff lint` (BigQuery dialect, dbt templater).
- Lowercase keywords, explicit `AS` aliases, 4-space indentation, max line
  length 120.
- Linting is part of the verification checklist after every block of work.
