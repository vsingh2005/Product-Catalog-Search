import json
from pathlib import Path
from operations import Store


def test_audit_log_filtering(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "audit.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        rid = store.create(spec["name"], row)
        logs = store.audit_log(resource=spec["name"], record_id=rid, action="create")
        assert len(logs) == 1
        assert logs[0]["record_id"] == rid
