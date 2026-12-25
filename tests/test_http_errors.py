import threading
import urllib.error
import urllib.request
from pathlib import Path
import pytest
from operations import create_server


def test_malformed_json_returns_400(tmp_path):
    root = Path(__file__).resolve().parents[1]
    defs_dir = root / "resources"
    first = sorted(defs_dir.glob("*.json"))[0].stem
    server = create_server(root, database=str(tmp_path / "err.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/api/{first}",
            data=b"{bad-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5)
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
