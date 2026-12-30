import json
import threading
import urllib.request
from pathlib import Path
from operations import create_server


def test_http_sorting_and_filtering(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
    choice_key = next(k for k, r in spec["fields"].items() if "choices" in r)
    c0, c1 = spec["fields"][choice_key]["choices"][:2]
    base_row = {k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1)) for k, r in spec["fields"].items()}
    server = create_server(root, database=str(tmp_path / "hsf.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}/api/{spec['name']}"
        for val in (c0, c1):
            req = urllib.request.Request(base, data=json.dumps(dict(base_row, **{choice_key: val})).encode(), headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5).close()
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}?sort_by=id&sort_dir=desc", timeout=5) as resp:
            rows = json.loads(resp.read().decode())
            assert rows[0]["id"] > rows[1]["id"]
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}?{choice_key}={c1}", timeout=5) as resp:
            filtered = json.loads(resp.read().decode())
            assert len(filtered) == 1
    finally:
        server.shutdown()
        server.server_close()
