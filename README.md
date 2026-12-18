# Product Catalog and Search

Maintain a retail catalog, import supplier records, track variants and availability, and search products.

Current version: `v0.2.0`

## Status

Year-one local prototype under scheduled daily development. Releases aggregate 11-12 incremental commits with full lint and test checks. No production readiness or ML performance is claimed.

## Run

`python app.py` then open http://127.0.0.1:8000.
Tests: `python -m pytest -q`. Lint: `python -m ruff check src tests`.

## Releases

| Version | Target date | Size | Summary |
|---|---|---|---|
| v0.1.0 | 2026-12-03 | 3 commits | Initial foundation API and workspace |
| v0.2.0 | 2026-12-18 | 12 commits | Add Store context manager lifecycle and create_server factory |

## Longer-term product work

Hosted authentication, PostgreSQL migrations, deployment, and evaluated ML features remain separate future work.
