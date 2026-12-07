from operations import Store


def test_store_context_manager_closes_connection(tmp_path):
    with Store(str(tmp_path / "ctx.db"), []) as store:
        assert store.db.execute("SELECT 1").fetchone()[0] == 1
