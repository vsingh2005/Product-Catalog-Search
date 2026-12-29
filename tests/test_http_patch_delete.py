import json
import threading
import urllib.request
from pathlib import Path
from operations import create_server


def test_http_patch_and_delete(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    spec = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))
    row = {k: (r["choices"][0] if "choices" in r else ("Item" if r["type"] == "TEXT" else 1)) for k, r in spec["fields"].items()}
    text_key = next((k for k, r in spec["fields"].items() if r["type"] == "TEXT" and "choices" not in r), next(k for k, r in spec["fields"].items() if "reference" not in r))
    rule = spec["fields"][text_key]
    patched = rule["choices"][-1] if "choices" in rule else ("Patched" if rule["type"] == "TEXT" else 7)
    server = create_server(root, database=str(tmp_path / "hpd.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}/api/{spec['name']}"
        req = urllib.request.Request(base, data=json.dumps(row).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as resp:
            rid = json.loads(resp.read().decode())["id"]
        preq = urllib.request.Request(f"{base}/{rid}", data=json.dumps({"record": {text_key: patched}, "version": 1}).encode(), headers={"Content-Type": "application/json"}, method="PATCH")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(preq, timeout=5) as resp:
            assert json.loads(resp.read().decode())["updated"] is True
        dreq = urllib.request.Request(f"{base}/{rid}", data=json.dumps({"version": 2}).encode(), headers={"Content-Type": "application/json"}, method="DELETE")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(dreq, timeout=5) as resp:
            assert json.loads(resp.read().decode())["deleted"] is True
    finally:
        server.shutdown()
        server.server_close()
