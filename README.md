# ecommerce-attribution-dbt

Production-grade **marketing-attribution pipeline** on **Google BigQuery (EU)**
and **dbt Core**, modelling a synthetic DACH direct-to-consumer brand,
**SpreeGoods Berlin**, in **EUR** over a 180-day window (**2025-10-01 ->
2026-03-31**). The data is fully synthetic and contains **zero PII**.

## Architecture

Strict four-layer DAG; dependencies only flow forward:

```
raw (dbt seeds)
  -> staging       (stg_*)  cleaning, typing, de-duplication      [views]
    -> intermediate (int_*) journey stitching, shared logic       [views]
      -> marts      (dim_*/fct_*/mart_*) business products        [tables]
```

BigQuery datasets map exactly to `raw`, `staging`, `intermediate` and `marts`
via `macros/generate_schema_name.sql`.

## Repository layout

```
.
├── AGENTS.md                     # agent operating contract
├── .clinerules/                  # analytics-engineering rules
├── dbt_project.yml               # project, vars, layer + schema routing
├── packages.yml                  # dbt-labs/dbt_utils 1.4.2
├── profiles.example.yml          # secret-free profile template
├── requirements.txt              # pinned Python toolchain
├── .sqlfluff                     # BigQuery dialect + dbt templater
├── .gitignore                    # excludes secrets, venv, artifacts
├── macros/
│   └── generate_schema_name.sql  # exact dataset-name routing
├── models/
│   ├── staging/                  # stg_* views
│   ├── intermediate/             # int_* views
│   └── marts/                    # dim_* / fct_* / mart_* tables
├── scripts/
│   └── generate_synthetic_data.py# deterministic seed-42 generator
├── seeds/
│   ├── _seeds__schema.yml        # explicit BigQuery column types
│   ├── raw_sessions.csv          # ~18,000 rows
│   ├── raw_touchpoints.csv       # ~24,000 rows
│   ├── raw_orders.csv            # ~2,400 rows
│   └── raw_ad_spend.csv          # 1,456 rows (8 campaigns x 182 days)
└── memory-bank/                  # project knowledge base
```

## Prerequisites

- Python 3.11+ (the project venv uses Python 3.13).
- A BigQuery project and service-account keyfile with dataset access.
- A dbt profile named `ecommerce_attribution` in `~/.dbt/profiles.yml`
  (`method: service-account`, `dataset: raw`, `location: EU`). See
  `profiles.example.yml` for the expected shape.

## Setup

```bash
# 1. Activate the virtual environment
#    Windows (PowerShell): .venv\Scripts\Activate.ps1
#    Windows (bash):       source .venv/Scripts/activate
#    macOS / Linux:        source .venv/bin/activate

# 2. Install pinned dependencies
python -m pip install -r requirements.txt

# 3. Install dbt packages
dbt deps
```

## Generate the synthetic data

```bash
python scripts/generate_synthetic_data.py
```

This writes four deterministic CSVs into `seeds/` and prints dataset summary
statistics. Re-running always produces byte-identical output (seed `42`, stdlib
only).

## Load the raw tables and verify

```bash
dbt debug                 # confirm BigQuery EU authentication
dbt parse                 # validate project configuration
dbt seed --full-refresh   # load raw_sessions/touchpoints/orders/ad_spend
sqlfluff lint macros/     # lint SQL
```

## Dataset profile

| Seed | Grain | Rows |
|---|---|---|
| `raw_sessions` | one session | ~18,000 |
| `raw_touchpoints` | one marketing touchpoint | ~24,000 |
| `raw_orders` | one order | ~2,400 |
| `raw_ad_spend` | one campaign-day | 1,456 |

## Intentionally injected anomalies

These are deliberate and are cleaned in the staging layer:

- ~0.5% exact duplicate touchpoints.
- ~1% messy channel casing / surrounding whitespace.
- ~94% `completed`, ~3% `cancelled`, ~3% `refunded` orders.
- ~4% of completed orders with no touchpoint in the 30-day lookback window.

## Documentation

See `memory-bank/` for the project brief, business context, system patterns,
technical context and progress log.

## Governance

Every change follows **Plan -> Audit -> Act**, the zero-truncation rule and the
rules in `.clinerules/`. The agent never runs `git` commands; the owner commits
manually.
