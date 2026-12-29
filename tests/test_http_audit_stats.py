import json
import threading
import urllib.request
from pathlib import Path
from operations import create_server


def test_http_audit_and_stats(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
    row = {k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1)) for k, r in spec["fields"].items()}
    server = create_server(root, database=str(tmp_path / "has.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        req = urllib.request.Request(f"{base}/api/{spec['name']}", data=json.dumps(row).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5).close()
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}/api/audit?resource={spec['name']}", timeout=5) as resp:
            assert len(json.loads(resp.read().decode())) == 1
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{base}/api/stats", timeout=5) as resp:
            assert json.loads(resp.read().decode())["total_records"] == 1
    finally:
        server.shutdown()
        server.server_close()
