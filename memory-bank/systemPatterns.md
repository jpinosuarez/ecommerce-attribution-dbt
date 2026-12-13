# System Patterns — ecommerce-attribution-dbt

## Layer architecture

```
raw (seeds)
  -> staging (stg_)        1:1 cleaning, typing, renaming, de-duplication
    -> intermediate (int_) journey stitching, sessionization, shared logic
      -> marts (dim_/fct_/mart_) conformed dimensions, facts, business marts
```

- `raw` is never queried by anything above `staging`.
- `staging` exposes one cleaned view per raw table.
- `intermediate` holds reusable journey and attribution logic.
- `marts` holds the analytical products consumed by BI.

## Materializations

| Layer | Materialization |
|---|---|
| seeds (`raw`) | dbt seed tables in the `raw` dataset |
| `staging` | `view` |
| `intermediate` | `view` |
| `marts` | `table` |

## Dataset routing

dbt-bigquery normally concatenates the target dataset with a custom schema
(`raw_staging`). The project overrides
`macros/generate_schema_name.sql` so custom schemas map **exactly** to the
dataset names `raw`, `staging`, `intermediate` and `marts`.

## Naming conventions

| Object | Prefix |
|---|---|
| Raw seed | `raw_` |
| Staging model | `stg_` |
| Intermediate model | `int_` |
| Dimension | `dim_` |
| Fact | `fct_` |
| Business mart | `mart_` |

## Modular CTE pattern

Every model uses the four-CTE structure
`import -> logical -> final -> SELECT * FROM final`:

- `import` only reads `ref()` / `source()`.
- `logical` holds joins, filters and window functions.
- `final` renames, casts and applies quality gates.
- The final statement is always `SELECT * FROM final`.

## Synthetic data generation

`scripts/generate_synthetic_data.py` is stdlib-only, seeded with `42`, and
writes byte-identical CSVs on every run. It models:

- **Journeys**: `meta_ads` upper-funnel discovery -> `email` assist ->
  `google_ads` / `organic` close.
- **Diminishing returns**: expected orders scale with `spend ** beta`, with
  `beta` between 0.45 and 0.80; `meta_ads` (0.75) has a higher marginal ROAS
  than saturated `google_ads` (0.50).
- **Controlled anomalies** for the staging layer to clean:
  ~0.5% duplicate touchpoints, ~1% messy channel casing/whitespace,
  ~94%/3%/3% completed/cancelled/refunded orders, and ~4% completed orders with
  no touchpoint inside the 30-day lookback.

## Anomaly handling strategy

- Duplicates are removed with `QUALIFY ROW_NUMBER()` over the natural key.
- Messy channels are normalised (`TRIM`, `LOWER`, variant mapping) in `stg_`.
- Cancelled/refunded orders are excluded from revenue marts but retained in
  order-count facts.
- Untracked orders surface as "direct / unattributed" so attribution never
  silently drops revenue.

## Future incremental strategy

Mart tables are `table` materializations in Block 1. If volume grows, facts can
move to `incremental` with a `unique_key` and a partition on the order/event
date.
