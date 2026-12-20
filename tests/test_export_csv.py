import json
from pathlib import Path
from operations import Store


def test_export_csv_includes_headers_and_rows(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "exp.db"), defs) as store:
        spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
        row = {
            k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1))
            for k, r in spec["fields"].items()
        }
        store.create(spec["name"], row)
        csv_text = store.export_csv(spec["name"])
        lines = csv_text.strip().splitlines()
        assert len(lines) == 2
        assert lines[0] == ",".join(spec["fields"])
