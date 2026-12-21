import json
from pathlib import Path
import pytest
from operations import Store


def test_bulk_create_is_atomic(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "bulk.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        with pytest.raises(ValueError):
            store.bulk_create(spec["name"], [row, {}])
        assert store.count(spec["name"]) == 0
        ids = store.bulk_create(spec["name"], [row, row])
        assert len(ids) == 2
