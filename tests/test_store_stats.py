import json
from pathlib import Path
from operations import Store


def test_store_stats_totals(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "stats.db"), defs) as store:
        summary = store.stats()
        assert summary["total_records"] == 0
        assert summary["audit_events"] == 0
