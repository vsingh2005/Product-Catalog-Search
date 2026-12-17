import json
from pathlib import Path
import pytest
from operations import Store


def test_allowlisted_sorting(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "sort.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        id1 = store.create(spec["name"], row)
        id2 = store.create(spec["name"], row)
        rows = store.list(spec["name"], sort_by="id", sort_dir="desc")
        assert [r["id"] for r in rows] == [id2, id1]
        with pytest.raises(ValueError):
            store.list(spec["name"], sort_by="id; DROP TABLE audit")
