import json
from pathlib import Path
from operations import Store


def test_integrity_check_passes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    with Store(str(tmp_path / "int.db"), defs) as store:
        res = store.integrity_check()
        assert res["ok"] is True
        assert res["integrity"] == "ok"
