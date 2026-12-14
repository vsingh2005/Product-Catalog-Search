import json
from pathlib import Path
import pytest
from operations import Store


def test_store_patch_rejects_unknown_fields(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "patch.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        rid = store.create(spec["name"], row)
        text_key = next((k for k, r in spec["fields"].items() if r["type"] == "TEXT" and "choices" not in r), next(k for k, r in spec["fields"].items() if "reference" not in r))
        rule = spec["fields"][text_key]
        updated_value = rule["choices"][-1] if "choices" in rule else ("Updated" if rule["type"] == "TEXT" else 7)
        store.patch(spec["name"], rid, {text_key: updated_value}, 1)
        assert store.get(spec["name"], rid)[text_key] == updated_value
        with pytest.raises(ValueError):
            store.patch(spec["name"], rid, {"bogus": "x"}, 2)
