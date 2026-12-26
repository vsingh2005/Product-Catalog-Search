import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path
import pytest
from operations import create_server


def test_missing_static_asset_returns_404(tmp_path):
    source = Path(__file__).resolve().parents[1]
    # Isolated root without a web/ directory, so later releases that add real assets cannot change the result.
    root = tmp_path / "isolated"
    shutil.copytree(source / "resources", root / "resources")
    server = create_server(root, database=str(tmp_path / "static.db"), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{server.server_port}/styles.css", timeout=5)
        assert exc.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
