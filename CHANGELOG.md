# Changelog

## v0.1.0 (2026-12-03)
- Foundation SQLite store, API guide, and browser workspace.

## v0.2.0 (2026-12-18)
- Add Store context manager lifecycle and create_server factory (`store_context_manager`)
- Add single-record Store.get and GET /api/<resource>/<id> (`store_get_and_endpoint`)
- Add Store.count and GET /api/<resource>/count endpoint (`store_count_and_endpoint`)
- Add versioned Store.delete and DELETE /api/<resource>/<id> (`store_delete_and_endpoint`)
- Add partial Store.patch and PATCH /api/<resource>/<id> (`store_patch_and_endpoint`)
- Add Store.audit_log query and GET /api/audit endpoint (`store_audit_log_endpoint`)
- Add Store.stats summary and GET /api/stats endpoint (`store_stats_endpoint`)
- Add Store.schema_summary and SQLite probe in /health (`store_schema_and_health`)
- Add Store.integrity_check for SQLite and foreign-key verification (`store_integrity_check`)
- Add allowlisted sort_by and sort_dir to Store.list and HTTP GET (`store_sorting`)
- Add exact field filtering to Store.list and HTTP query params (`store_filters`)
