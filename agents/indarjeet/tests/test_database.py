from pgvector import Vector

from database import Database, MemoryDraft


class FakeTransaction:
    def __init__(self, connection, events):
        self.connection = connection
        self.events = events

    def __enter__(self):
        self.events.append("transaction_enter")
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.connection.committed_extension = self.connection.pending_extension
        self.events.append("transaction_exit")
        return False


class FakeConnection:
    def __init__(self, events):
        self.events = events
        self.pending_extension = False
        self.committed_extension = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.events.append("connection_close")
        return False

    def transaction(self):
        return FakeTransaction(self, self.events)

    def execute(self, query):
        normalized = " ".join(query.split())
        self.events.append(f"execute:{normalized}")
        if normalized == "CREATE EXTENSION IF NOT EXISTS vector":
            self.pending_extension = True
        return self


def test_initialize_enables_extension_before_registering_vector(monkeypatch):
    events = []
    connections = []

    def fake_connect(**kwargs):
        events.append(("connect", kwargs["dbname"]))
        conn = FakeConnection(events)
        connections.append(conn)
        return conn

    def fake_register_vector(connection):
        if not connection.committed_extension:
            raise RuntimeError("vector type not found in the database")
        events.append("register_vector")

    monkeypatch.setattr("database.psycopg.connect", fake_connect)
    monkeypatch.setattr("database.register_vector", fake_register_vector)

    Database().initialize()

    assert len(connections) == 1
    ext_idx = events.index("execute:CREATE EXTENSION IF NOT EXISTS vector")
    reg_idx = events.index("register_vector")
    state_idx = next(
        idx for idx, item in enumerate(events) if str(item).startswith("execute:CREATE TABLE IF NOT EXISTS state")
    )
    memories_idx = next(
        idx for idx, item in enumerate(events) if str(item).startswith("execute:CREATE TABLE IF NOT EXISTS memories")
    )
    index_idx = next(
        idx
        for idx, item in enumerate(events)
        if str(item).startswith("execute:CREATE INDEX IF NOT EXISTS memories_agent_created_idx")
    )

    assert events[0][0] == "connect"
    assert ext_idx < reg_idx < state_idx < memories_idx < index_idx


def test_connect_registers_vector_by_default(monkeypatch):
    events = []

    def fake_connect(**kwargs):
        events.append("connect")
        return FakeConnection(events)

    def fake_register_vector(connection):
        events.append("register_vector")

    monkeypatch.setattr("database.psycopg.connect", fake_connect)
    monkeypatch.setattr("database.register_vector", fake_register_vector)

    Database().connect()

    assert events == ["connect", "register_vector"]


def test_save_turn_and_search_memories_use_pgvector_Vector(monkeypatch):
    executed = []

    class FakeResult:
        def __init__(self, row=None, rows=None):
            self._row = row
            self._rows = rows or []

        def fetchone(self):
            return self._row

        def fetchall(self):
            return self._rows

    class QueryFakeConnection(FakeConnection):
        def execute(self, query, params=None):
            executed.append((query, params))
            if "INSERT INTO memories" in query:
                return FakeResult(row=(7,))
            if "FROM scored" in query:
                return FakeResult(
                    rows=[
                        (
                            7,
                            "agent_2",
                            "observation",
                            "2026-12-22T00:00:00Z",
                            "Found water.",
                            0.9,
                            Vector([0.5] * 384),
                        )
                    ]
                )
            return FakeResult()

    db = Database()
    monkeypatch.setattr(db, "connect", lambda: QueryFakeConnection([]))

    draft = MemoryDraft(
        memory_type="observation",
        text="Found water.",
        importance=0.9,
        embedding=[0.25] * 384,
    )
    inserted = db.save_turn({"agent_id": "agent_2", "position": [0, 0]}, [draft])
    records = db.search_memories([0.1] * 384, limit=3)

    assert inserted == [7]
    insert_params = next(params for query, params in executed if "INSERT INTO memories" in query)
    assert isinstance(insert_params[4], Vector)

    search_params = next(params for query, params in executed if "FROM scored" in query)
    assert isinstance(search_params[0], Vector)
    assert len(records) == 1
    assert records[0].embedding == [0.5] * 384

