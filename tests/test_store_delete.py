import json
from pathlib import Path
import pytest
from operations import Store


def test_store_delete_version_check(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "del.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        rid = store.create(spec["name"], row)
        with pytest.raises(ValueError, match="stale"):
            store.delete(spec["name"], rid, 99)
        store.delete(spec["name"], rid, 1)
        assert store.count(spec["name"]) == 0
