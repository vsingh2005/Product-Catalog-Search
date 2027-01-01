import json
import threading
import urllib.request
from pathlib import Path
from operations import create_server


def test_http_batch_and_exports(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
    row = {k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1)) for k, r in spec["fields"].items()}
    server = create_server(root, database=str(tmp_path / "heb.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}/api/{spec['name']}"
        req = urllib.request.Request(f"{base}/batch", data=json.dumps({"records": [row, row]}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as resp:
            assert len(json.loads(resp.read().decode())["ids"]) == 2
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}/export", timeout=5) as resp:
            assert len(resp.read().decode().strip().splitlines()) == 3
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}/export-json", timeout=5) as resp:
            assert len(json.loads(resp.read().decode())) == 2
    finally:
        server.shutdown()
        server.server_close()
