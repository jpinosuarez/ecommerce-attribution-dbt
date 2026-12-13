# Tech Context — ecommerce-attribution-dbt

## Platform

| Item | Value |
|---|---|
| Warehouse | Google BigQuery, **region EU** |
| Project | `ecommerce-attribution-dbt` |
| Auth | Service-account keyfile (`method: service-account`) |
| dbt profile | `ecommerce_attribution` in `~/.dbt/profiles.yml` |
| Currency | EUR |

## Local toolchain (provisioned in `.venv`)

| Tool | Version |
|---|---|
| Python | 3.13.6 |
| dbt-core | 1.13.0b1 |
| dbt-bigquery | 1.12.5 |
| dbt-adapters | 1.25.0 |
| sqlfluff | 4.6.0 |
| sqlfluff-templater-dbt | 4.6.0 |
| google-cloud-bigquery | 3.47.2 |
| dbt_utils (package) | 1.4.2 |

The project requires `dbt-core >= 1.8.0, < 2.0.0` (`require-dbt-version`).

## Datasets

| Dataset | Layer | Written by |
|---|---|---|
| `raw` | raw seeds | `dbt seed` |
| `staging` | staging views | `dbt run` |
| `intermediate` | intermediate views | `dbt run` |
| `marts` | mart tables | `dbt run` |

## Configuration files

| File | Purpose |
|---|---|
| `dbt_project.yml` | Project name, profile, vars, layer + schema routing |
| `packages.yml` | Pinned `dbt-labs/dbt_utils` 1.4.2 |
| `profiles.example.yml` | Secret-free profile template (env vars) |
| `.sqlfluff` | BigQuery dialect, dbt templater, lint policy |
| `requirements.txt` | Pinned Python toolchain |
| `.gitignore` | Excludes secrets, venv and build artifacts |

## Secret handling

The real profile lives at `~/.dbt/profiles.yml` (Windows:
`C:\Users\<you>\.dbt\profiles.yml`) and the keyfile at
`C:/Users/<you>/.gcp/bq-attribution-key.json`. Neither is committed; `.gitignore`
blocks `profiles.yml` and `*.json`.

## Verification commands

```
.venv/Scripts/python scripts/generate_synthetic_data.py
.venv/Scripts/dbt deps
.venv/Scripts/dbt parse
.venv/Scripts/dbt debug
.venv/Scripts/dbt seed --full-refresh
.venv/Scripts/sqlfluff lint macros/
```

## Constraints

- No `git` commands are run by the agent; the owner commits manually.
- Synthetic data only; zero PII.
- English-only files; zero truncation.
