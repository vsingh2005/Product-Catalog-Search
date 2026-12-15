import json
import threading
import urllib.request
from pathlib import Path
from operations import create_server


def test_health_and_schema_endpoints(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs = [json.loads(p.read_text()) for p in sorted((root / "resources").glob("*.json"))]
    first = next(d for d in defs if not any("reference" in r for r in d["fields"].values()))["name"]
    server = create_server(root, database=str(tmp_path / "hs.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{server.server_port}/health", timeout=5) as r:
            health = json.loads(r.read().decode())
            assert health["db_ok"] is True
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{server.server_port}/api/{first}/schema", timeout=5) as r:
            schema = json.loads(r.read().decode())
            assert schema["name"] == first
    finally:
        server.shutdown()
        server.server_close()
