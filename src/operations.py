"""Small local-first operations API used by the portfolio applications.

Only bind to localhost. Authentication and hosted deployment are separate work.
"""
import csv
import io
import json
import math
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

class Store:
    def __init__(self, database, definitions):
        self.definitions = {item["name"]: item for item in definitions}
        self.db = sqlite3.connect(database)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA busy_timeout = 5000")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, resource TEXT, record_id INTEGER, action TEXT, occurred_at TEXT)"
        )
        for name, spec in self.definitions.items():
            fields = ", ".join(f'"{key}" {value["type"]}' for key, value in spec["fields"].items())
            self.db.execute(
                f'CREATE TABLE IF NOT EXISTS "{name}" (id INTEGER PRIMARY KEY, {fields}, version INTEGER NOT NULL DEFAULT 1)'
            )
        self.db.commit()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def spec(self, name, operation=None):
        if name not in self.definitions:
            raise KeyError("Unknown resource")
        spec = self.definitions[name]
        if operation and operation not in spec["operations"]:
            raise KeyError("Operation not released")
        return spec

    def validate(self, name, record):
        spec = self.spec(name)
        if not isinstance(record, dict) or set(record) - set(spec["fields"]):
            raise ValueError("Unknown fields or invalid record")
        result = {}
        for key, rule in spec["fields"].items():
            value = record.get(key)
            if value is None:
                if rule.get("required"):
                    raise ValueError(f"{key} is required")
                result[key] = None
                continue
            if rule["type"] in ("INTEGER", "REAL"):
                if isinstance(value, bool):
                    raise ValueError(f"{key} must be numeric")
                try:
                    number = float(value)
                    if not math.isfinite(number):
                        raise ValueError("Non-finite value")
                    if rule["type"] == "INTEGER" and not number.is_integer():
                        raise ValueError("Expected integer")
                    value = int(number) if rule["type"] == "INTEGER" else number
                except (ValueError, TypeError, OverflowError):
                    raise ValueError(f"{key} must be numeric") from None
                if "min" in rule and value < rule["min"]:
                    raise ValueError(f"{key} is below minimum")
            else:
                if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                    raise ValueError(f"{key} must be nonempty text under 2001 characters")
                value = value.strip()
            if "choices" in rule and value not in rule["choices"]:
                raise ValueError(f"{key} is not an allowed value")
            if "reference" in rule:
                target = rule["reference"]
                self.spec(target)
                if not self.db.execute(f'SELECT id FROM "{target}" WHERE id=?', (value,)).fetchone():
                    raise ValueError(f"{key} references a missing record")
            result[key] = value
        return result

    def _insert(self, name, record):
        values = self.validate(name, record)
        keys = ",".join(f'"{key}"' for key in values)
        marks = ",".join("?" for _ in values)
        cursor = self.db.execute(f'INSERT INTO "{name}" ({keys}) VALUES ({marks})', tuple(values.values()))
        self.db.execute(
            "INSERT INTO audit(resource,record_id,action,occurred_at) VALUES (?,?,?,?)",
            (name, cursor.lastrowid, "create", datetime.now(timezone.utc).isoformat()),
        )
        return cursor.lastrowid

    def create(self, name, record):
        self.spec(name, "crud")
        with self.db:
            return self._insert(name, record)

    def get(self, name, record_id):
        self.spec(name, "crud")
        row = self.db.execute(f'SELECT * FROM "{name}" WHERE id=?', (record_id,)).fetchone()
        if not row:
            raise KeyError("Record not found")
        return dict(row)

    def count(self, name, query=None):
        spec = self.spec(name, "search" if query else "crud")
        where, params = "", []
        if query:
            columns = [key for key, rule in spec["fields"].items() if rule["type"] == "TEXT"]
            if not columns:
                return 0
            where = " WHERE " + " OR ".join(f'instr(lower("{key}"), lower(?)) > 0' for key in columns)
            params = [query] * len(columns)
        return self.db.execute(f'SELECT COUNT(*) FROM "{name}"{where}', params).fetchone()[0]

    def list(self, name, limit=50, offset=0, query=None, sort_by="id", sort_dir="asc", filters=None):
        spec = self.spec(name, "search" if query else "crud")
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError("Invalid pagination")
        allowed_cols = {"id", "version"} | set(spec["fields"])
        if sort_by not in allowed_cols:
            raise ValueError("Invalid sort column")
        direction = str(sort_dir).lower()
        if direction not in ("asc", "desc"):
            raise ValueError("Invalid sort direction")
        clauses, params = [], []
        if query:
            columns = [key for key, rule in spec["fields"].items() if rule["type"] == "TEXT"]
            if not columns:
                return []
            clauses.append("(" + " OR ".join(f'instr(lower("{key}"), lower(?)) > 0' for key in columns) + ")")
            params.extend([query] * len(columns))
        if filters:
            if not isinstance(filters, dict) or set(filters) - set(spec["fields"]):
                raise ValueError("Invalid filter field")
            for key, value in filters.items():
                clauses.append(f'"{key}" = ?')
                params.append(value)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        order = f'"{sort_by}" {direction.upper()}, id ASC'
        rows = self.db.execute(f'SELECT * FROM "{name}"{where} ORDER BY {order} LIMIT ? OFFSET ?', (*params, limit, offset))
        return [dict(row) for row in rows]

    def update(self, name, record_id, record, version):
        self.spec(name, "crud")
        values = self.validate(name, record)
        fields = ",".join(f'"{key}"=?' for key in values)
        with self.db:
            cursor = self.db.execute(
                f'UPDATE "{name}" SET {fields},version=version+1 WHERE id=? AND version=?',
                (*values.values(), record_id, version),
            )
            if cursor.rowcount != 1:
                raise ValueError("Record missing or stale version")
            self.db.execute(
                "INSERT INTO audit(resource,record_id,action,occurred_at) VALUES (?,?,?,?)",
                (name, record_id, "update", datetime.now(timezone.utc).isoformat()),
            )

    def delete(self, name, record_id, version):
        self.spec(name, "crud")
        for child_name, child_spec in self.definitions.items():
            for key, rule in child_spec["fields"].items():
                if rule.get("reference") != name:
                    continue
                if self.db.execute(f'SELECT 1 FROM "{child_name}" WHERE "{key}"=? LIMIT 1', (record_id,)).fetchone():
                    raise ValueError("Record is referenced by dependent records")
        with self.db:
            try:
                cursor = self.db.execute(f'DELETE FROM "{name}" WHERE id=? AND version=?', (record_id, version))
            except sqlite3.IntegrityError:
                raise ValueError("Record is referenced by dependent records") from None
            if cursor.rowcount != 1:
                raise ValueError("Record missing or stale version")
            self.db.execute(
                "INSERT INTO audit(resource,record_id,action,occurred_at) VALUES (?,?,?,?)",
                (name, record_id, "delete", datetime.now(timezone.utc).isoformat()),
            )

    def patch(self, name, record_id, patch_data, version):
        self.spec(name, "crud")
        if not isinstance(patch_data, dict) or not patch_data:
            raise ValueError("Patch payload must be a nonempty object")
        existing = self.get(name, record_id)
        spec = self.spec(name)
        merged = {key: existing[key] for key in spec["fields"]}
        if set(patch_data) - set(spec["fields"]):
            raise ValueError("Unknown fields in patch")
        merged.update(patch_data)
        self.update(name, record_id, merged, version)

    def import_csv(self, name, text):
        spec = self.spec(name, "import")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Missing or duplicate CSV headers")
        if set(reader.fieldnames) != set(spec["fields"]):
            raise ValueError("CSV headers must match resource fields")
        ids = []
        with self.db:
            for row in reader:
                if len(ids) >= 1000:
                    raise ValueError("Import limited to 1000 rows")
                ids.append(self._insert(name, {key: value if value != "" else None for key, value in row.items()}))
        return ids

    def report(self, name):
        spec = self.spec(name, "report")
        result = {"count": self.db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0], "totals": {}, "groups": {}}
        for key, rule in spec["fields"].items():
            if rule["type"] in ("INTEGER", "REAL") and "reference" not in rule:
                result["totals"][key] = self.db.execute(f'SELECT COALESCE(SUM("{key}"),0) FROM "{name}"').fetchone()[0]
            if "choices" in rule:
                rows = self.db.execute(f'SELECT "{key}",COUNT(*) FROM "{name}" GROUP BY "{key}"')
                result["groups"][key] = {str(row[0]): row[1] for row in rows}
        return result

    def audit_log(self, resource=None, record_id=None, action=None, limit=50, offset=0):
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError("Invalid pagination")
        clauses, params = [], []
        if resource is not None:
            self.spec(resource)
            clauses.append("resource = ?")
            params.append(resource)
        if record_id is not None:
            clauses.append("record_id = ?")
            params.append(int(record_id))
        if action is not None:
            clauses.append("action = ?")
            params.append(action)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.execute(
            f"SELECT id, resource, record_id, action, occurred_at FROM audit{where} ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        return [dict(row) for row in rows]

    def stats(self):
        counts = {
            name: self.db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            for name in self.definitions
        }
        audit_count = self.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        return {"resources": counts, "total_records": sum(counts.values()), "audit_events": audit_count}

    def schema_summary(self, name=None):
        if name is not None:
            return self.spec(name)
        return [self.definitions[key] for key in sorted(self.definitions)]

    def integrity_check(self):
        integrity = self.db.execute("PRAGMA integrity_check").fetchone()[0]
        fk_issues = [dict(row) for row in self.db.execute("PRAGMA foreign_key_check").fetchall()]
        return {"integrity": integrity, "foreign_key_violations": fk_issues, "ok": integrity == "ok" and not fk_issues}

    def export_csv(self, name, query=None):
        spec = self.spec(name, "search" if query else "crud")
        fields = list(spec["fields"])
        rows = self.list(name, limit=200, offset=0, query=query)
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in fields})
        return stream.getvalue()

    def bulk_create(self, name, records):
        self.spec(name, "crud")
        if not isinstance(records, list) or not records:
            raise ValueError("Batch must be a nonempty list")
        if len(records) > 500:
            raise ValueError("Batch limited to 500 records")
        with self.db:
            return [self._insert(name, record) for record in records]

    def export_json(self, name, limit=200, offset=0):
        return self.list(name, limit=limit, offset=offset)

    def import_json(self, name, records):
        return self.bulk_create(name, records)

    def distinct_values(self, name, field):
        spec = self.spec(name, "crud")
        if field not in spec["fields"]:
            raise KeyError("Unknown field")
        rows = self.db.execute(f'SELECT DISTINCT "{field}" FROM "{name}" ORDER BY "{field}" LIMIT 200')
        return [row[0] for row in rows]

def create_server(root, database="app.sqlite3", port=8000, metrics_provider=None):
    root = Path(root)
    definitions = [json.loads(path.read_text()) for path in sorted((root / "resources").glob("*.json"))]

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, code, value):
            data = json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def send_csv(self, code, filename, content):
            data = content.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}.csv"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def send_static(self, rel_path, content_type):
            target = (root / "web" / rel_path).resolve()
            web_root = (root / "web").resolve()
            if not str(target).startswith(str(web_root)) or not target.is_file():
                return self.send_json(404, {"error": "Asset not found"})
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def handle_request(self):
            route = urlparse(self.path)
            if self.command == "GET" and route.path == "/health":
                store = Store(database, definitions)
                try:
                    store.db.execute("SELECT 1").fetchone()
                    return self.send_json(200, {"status": "ok", "db_ok": True, "resources": len(definitions)})
                finally:
                    store.close()
            if self.command == "GET" and route.path == "/resources":
                return self.send_json(200, definitions)
            if self.command == "GET" and route.path == "/":
                page = root / "web" / "index.html"
                if page.exists():
                    data = page.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                return self.send_json(200, {"resources": "/resources", "health": "/health"})
            if self.command == "GET" and route.path == "/styles.css":
                return self.send_static("styles.css", "text/css; charset=utf-8")
            if self.command == "GET" and route.path == "/app.js":
                return self.send_static("app.js", "application/javascript; charset=utf-8")
            parts = route.path.strip("/").split("/")
            if len(parts) not in (2, 3, 4) or parts[0] != "api":
                return self.send_json(404, {"error": "Unknown endpoint"})
            store = Store(database, definitions)
            try:
                if self.command == "GET" and parts == ["api", "audit"]:
                    params = parse_qs(route.query)
                    rid = params.get("record_id", [None])[0]
                    return self.send_json(
                        200,
                        store.audit_log(
                            resource=params.get("resource", [None])[0],
                            record_id=int(rid) if rid is not None else None,
                            action=params.get("action", [None])[0],
                            limit=int(params.get("limit", ["50"])[0]),
                            offset=int(params.get("offset", ["0"])[0]),
                        ),
                    )
                if self.command == "GET" and parts == ["api", "stats"]:
                    return self.send_json(200, store.stats())
                name = parts[1]
                store.spec(name)
                if self.command == "GET" and len(parts) == 3 and parts[2] == "count":
                    params = parse_qs(route.query)
                    return self.send_json(200, {"count": store.count(name, params.get("q", [None])[0])})
                if self.command == "GET" and len(parts) == 3 and parts[2] == "schema":
                    return self.send_json(200, store.schema_summary(name))
                if self.command == "GET" and len(parts) == 3 and parts[2] == "export":
                    params = parse_qs(route.query)
                    return self.send_csv(200, name, store.export_csv(name, params.get("q", [None])[0]))
                if self.command == "GET" and len(parts) == 3 and parts[2] == "export-json":
                    params = parse_qs(route.query)
                    return self.send_json(
                        200,
                        store.export_json(
                            name,
                            limit=int(params.get("limit", ["200"])[0]),
                            offset=int(params.get("offset", ["0"])[0]),
                        ),
                    )
                if self.command == "GET" and len(parts) == 4 and parts[2] == "distinct":
                    return self.send_json(200, {"values": store.distinct_values(name, parts[3])})
                if self.command == "GET" and len(parts) == 3 and parts[2].isdigit():
                    return self.send_json(200, store.get(name, int(parts[2])))
                if self.command == "GET":
                    if len(parts) == 3 and parts[2] == "report":
                        return self.send_json(200, store.report(name))
                    if len(parts) != 2:
                        raise KeyError("Unknown endpoint")
                    params = parse_qs(route.query)
                    spec = store.spec(name)
                    filters = {k: v[0] for k, v in params.items() if k in spec["fields"]}
                    return self.send_json(
                        200,
                        store.list(
                            name,
                            int(params.get("limit", ["50"])[0]),
                            int(params.get("offset", ["0"])[0]),
                            params.get("q", [None])[0],
                            sort_by=params.get("sort_by", ["id"])[0],
                            sort_dir=params.get("sort_dir", ["asc"])[0],
                            filters=filters or None,
                        ),
                    )
                origin = self.headers.get("Origin")
                if origin and origin != f"http://127.0.0.1:{self.server.server_port}":
                    return self.send_json(403, {"error": "Cross-origin writes disabled"})
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1048576:
                    raise ValueError("Body must be between 1 byte and 1 MiB")
                try:
                    body = json.loads(self.rfile.read(length))
                except json.JSONDecodeError:
                    raise ValueError("Malformed JSON request body") from None
                if not isinstance(body, dict):
                    raise ValueError("Request body must be a JSON object")
                if self.command == "POST" and len(parts) == 2:
                    return self.send_json(201, {"id": store.create(name, body)})
                if self.command == "POST" and len(parts) == 3 and parts[2] == "import":
                    return self.send_json(201, {"ids": store.import_csv(name, body["csv"])})
                if self.command == "POST" and len(parts) == 3 and parts[2] == "batch":
                    return self.send_json(201, {"ids": store.bulk_create(name, body.get("records"))})
                if self.command == "POST" and len(parts) == 3 and parts[2] == "import-json":
                    return self.send_json(201, {"ids": store.import_json(name, body.get("records"))})
                if self.command == "PUT" and len(parts) == 3:
                    store.update(name, int(parts[2]), body["record"], body["version"])
                    return self.send_json(200, {"updated": True})
                if self.command == "PATCH" and len(parts) == 3:
                    store.patch(name, int(parts[2]), body["record"], body["version"])
                    return self.send_json(200, {"updated": True})
                if self.command == "DELETE" and len(parts) == 3:
                    store.delete(name, int(parts[2]), body["version"])
                    return self.send_json(200, {"deleted": True})
                raise KeyError("Unknown endpoint")
            except KeyError as error:
                self.send_json(404, {"error": str(error)})
            except (ValueError, TypeError, sqlite3.IntegrityError) as error:
                self.send_json(400, {"error": str(error)})
            finally:
                store.close()
        do_GET = handle_request
        do_POST = handle_request
        do_PUT = handle_request
        do_DELETE = handle_request
        do_PATCH = handle_request

        def log_message(self, format, *args):
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root, database="app.sqlite3", port=8000, metrics_provider=None):
    create_server(root, database=database, port=port, metrics_provider=metrics_provider).serve_forever()
