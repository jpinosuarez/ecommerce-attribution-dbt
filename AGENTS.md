# AGENTS.md — Agent Operating Contract

This repository is a production-grade analytics-engineering project. Any AI agent
or human contributor working here must follow the rules in this file.

## 1. Project Mission

Build and maintain `ecommerce-attribution-dbt`: a production-grade, end-to-end
marketing-attribution pipeline on **Google BigQuery (EU region)** powered by
**dbt Core**.

- Brand: **SpreeGoods Berlin** (synthetic DACH direct-to-consumer brand).
- Currency: **EUR**.
- Reporting window: **2025-10-01 -> 2026-03-31** (180-day business window,
  182 calendar days inclusive).
- Data: **fully synthetic, zero PII**. No real customer, session, or order data
  ever enters this repository.
- Goal: attribute revenue to marketing channels, quantify CAC, Blended ROAS,
  POAS and SQL log-log Marginal ROAS, and support guarded weekly budget
  reallocation.

## 2. Strict 4-Layer DAG

All data models must live in exactly one of four layers, and dependencies may
only flow forward:

```
raw  ->  staging  ->  intermediate  ->  marts
```

| Layer | Prefix | Purpose | Materialization |
|---|---|---|---|
| `raw` | `raw_` | Immutable synthetic source tables (dbt seeds) | table (seed) |
| `staging` | `stg_` | 1:1 cleaning, typing, renaming, de-duplication | view |
| `intermediate` | `int_` | Journey stitching, sessionization, reusable business logic | view |
| `marts` | `dim_`, `fct_`, `mart_` | Conformed dimensions, facts and business-facing marts | table |

A model may only read from the immediately preceding layer. For example, a
`marts` model must never read `raw` directly.

## 3. Plan -> Audit -> Act Workflow

1. **Plan**: Read the memory bank, explore the repository, and produce a
   concrete file-by-file plan. No edits happen in Plan mode.
2. **Audit**: Re-read the plan, list every file to touch, and confirm all
   assumptions and open questions with the repository owner.
3. **Act**: Implement only after explicit approval. Verify every file after
   writing it.

## 4. Zero-Truncation Rule

- Every file must be written completely and idiomatically in English.
- Placeholder bodies (`...`, "TODO later", elided logic) are forbidden in
  committed files.
- After writing or editing a file, re-read it to confirm it is complete and
  syntactically valid.
- Comments, SQL, YAML descriptions, Python docstrings and the README are all
  English-only.

## 5. Secret Hygiene

- **Never** commit `profiles.yml`, any `*.json` keyfile, `.env` files, or
  service-account credentials.
- The real dbt profile lives outside the repository at `~/.dbt/profiles.yml`
  (on Windows: `C:\Users\<you>\.dbt\profiles.yml`).
- `profiles.example.yml` documents required environment variables
  (`BQ_PROJECT_ID`, `BQ_KEYFILE_PATH`) but contains no secrets.
- `.gitignore` enforces `profiles.yml`, `*.json`, `.venv/`, `target/`,
  `dbt_packages/` and `logs/`.

## 6. Git Prohibition

The agent must run **zero** `git` commands (`git add`, `git commit`,
`git push`, `git checkout`, `git merge`, ...). All Git operations are performed
manually by the repository owner.

## 7. Verification Commands (allowed)

Run inside the project virtual environment (`.venv`) only:

- `dbt debug`
- `python scripts/generate_synthetic_data.py`
- `dbt deps`
- `dbt parse`
- `dbt seed --full-refresh`
- `sqlfluff lint`

Never run `dbt run` against production data, and never mutate BigQuery outside
the project datasets.
