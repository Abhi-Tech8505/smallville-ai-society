from contextlib import nullcontext
import os
import uuid

import pytest

from database import Database, MemoryDraft


@pytest.mark.skipif(os.getenv("P31_MEMORY_TEST")!="1",reason="isolated memory DB")
def test_old_request_cannot_replace_newer_state():
    db = Database()
    assert db.connection_settings["dbname"].startswith("p31_memory_")
    db.initialize()
    first,second = uuid.uuid4().hex,uuid.uuid4().hex
    draft = MemoryDraft("world","feedback",0.9,[.1]*384)
    # Nested transactions still exercise the real unique constraint, while
    # the outer transaction keeps the retention fixture empty in any order.
    with db.connect() as connection, connection.transaction(force_rollback=True):
        db.connect = lambda: nullcontext(connection)
        for rid in (first,second,first):
            db.save_turn(dict(agent_id="agent_2",request_id=rid),[draft])
        with db.connect() as conn:
            assert conn.execute("SELECT state->>'request_id' FROM state WHERE agent_id='agent_2'").fetchone()[0]==second
            assert conn.execute("SELECT count(*) FROM world_receipts WHERE request_id IN (%s,%s)",(first,second)).fetchone()[0]==2
