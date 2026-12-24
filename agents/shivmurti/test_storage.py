import os
import pytest
from starsh_ai.memory.repository import Repository
from starsh_ai.memory.database import migrate


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="isolated postgres required")
def test_pool_reuse_rollback_and_reconnect():
    dsn = os.environ["TEST_DATABASE_URL"]
    migrate(dsn)
    repo = Repository(dsn, pooled=True)
    with repo._connect() as conn:
        pid = conn.info.backend_pid
    with pytest.raises(ValueError):
        with repo._connect() as conn:
            assert conn.info.backend_pid == pid
            conn.execute("CREATE TEMP TABLE rolled_back(n int)")
            raise ValueError()
    with repo._connect() as conn:
        assert conn.execute("select to_regclass('rolled_back')").fetchone()[0] is None
        conn.close()
    assert repo.healthy()
    with repo._connect() as conn:
        assert conn.info.backend_pid != pid
    repo.close()
    assert repo.pool.closed
