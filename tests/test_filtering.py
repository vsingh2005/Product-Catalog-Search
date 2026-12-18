import json
from pathlib import Path
import pytest
from operations import Store


def test_exact_field_filtering(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "filt.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        choice_key = next(k for k, r in spec["fields"].items() if "choices" in r)
        c0, c1 = spec["fields"][choice_key]["choices"][:2]
        base = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        store.create(spec["name"], dict(base, **{choice_key: c0}))
        store.create(spec["name"], dict(base, **{choice_key: c1}))
        assert len(store.list(spec["name"], filters={choice_key: c1})) == 1
        with pytest.raises(ValueError):
            store.list(spec["name"], filters={"invalid_field": "x"})
