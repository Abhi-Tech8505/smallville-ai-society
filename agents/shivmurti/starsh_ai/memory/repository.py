"""Durable Agent 1 records. World actions require explicit reconciliation."""
import json
import uuid
from pgvector.psycopg import register_vector
from .database import connect

AGENT_ID = "agent_1"

class Repository:
    def __init__(self, dsn, *, pooled=False):
        self.dsn = dsn
        self.database_failures = 0

        self.pool = None
        if pooled:
            from psycopg_pool import ConnectionPool
            self.pool = ConnectionPool(dsn, min_size=1, max_size=2, timeout=5,
                                       kwargs={"connect_timeout": 4}, open=False,
                                       configure=self._configure, check=ConnectionPool.check_connection)
            self.pool.open(wait=True, timeout=5)

    @staticmethod
    def _configure(conn):
        register_vector(conn)
        conn.commit()

    def healthy(self):
        with self._connect() as conn:
            return conn.execute("SELECT to_regclass('completed_turns') IS NOT NULL").fetchone()[0]

    def close(self):
        if self.pool:
            self.pool.close()

    def _connect(self):
        if self.pool:
            return self.pool.connection()
        conn = connect(self.dsn)
        register_vector(conn)
        return conn

    def start_run(self, run_id=None):
        run_id = run_id or uuid.uuid4()
        with self._connect() as conn:
            conn.execute("INSERT INTO simulation_runs(run_id,agent_id) VALUES(%s,%s) ON CONFLICT DO NOTHING", (run_id, AGENT_ID))
        return run_id

    def prepare(self, run_id, turn_id, ordinal, observation, decision):
        with self._connect() as conn:
            cursor = conn.execute("INSERT INTO pending_world_actions VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                  (turn_id, run_id, AGENT_ID, ordinal, json.dumps(observation), json.dumps(decision)))
            if cursor.rowcount != 1:
                raise RuntimeError("Pending action already exists; refusing to apply twice")

    def commit_turn(self, run_id, turn_id, ordinal, observation, decision, outcome, state, memories=(), *, on_commit=None):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM completed_turns WHERE turn_id=%s OR (run_id=%s AND ordinal=%s)", (turn_id, run_id, ordinal))
                if cur.fetchone():
                    return False
                cur.execute("INSERT INTO completed_turns(turn_id,run_id,agent_id,ordinal) VALUES(%s,%s,%s,%s)",
                            (turn_id, run_id, AGENT_ID, ordinal))
                for table, payload in (("observations", observation), ("decisions", decision), ("action_outcomes", outcome)):
                    cur.execute(f"INSERT INTO {table}(id,turn_id,agent_id,payload) VALUES(%s,%s,%s,%s)",
                                (uuid.uuid4(), turn_id, AGENT_ID, json.dumps(payload)))
                cur.execute("INSERT INTO agent_state(agent_id,state,last_turn_id) VALUES(%s,%s,%s) ON CONFLICT(agent_id) DO UPDATE SET state=EXCLUDED.state,last_turn_id=EXCLUDED.last_turn_id,updated_at=now()",
                            (AGENT_ID, json.dumps(state), turn_id))
                for memory in memories:
                    memory_id = uuid.uuid4()
                    cur.execute("INSERT INTO memories(id,agent_id,memory_type,source_turn_id,source_kind,memory_text) VALUES(%s,%s,%s,%s,%s,%s)",
                                (memory_id, AGENT_ID, memory["type"], turn_id, memory["source_kind"], memory["text"]))
                    if memory.get("embedding") is not None:
                        cur.execute("INSERT INTO embeddings(memory_id,agent_id,model,embedding) VALUES(%s,%s,%s,%s)",
                                    (memory_id, AGENT_ID, memory["model"], memory["embedding"]))
                cur.execute("""DELETE FROM memories WHERE id IN
                    (SELECT id FROM memories WHERE agent_id=%s
                     ORDER BY created_at DESC,id DESC OFFSET 10000)""", (AGENT_ID,))
                for event in observation.get("events", []):
                    if event.get("type") == "message":
                        cur.execute("INSERT INTO communication_events(id,agent_id,turn_id,direction,peer_id,message) VALUES(%s,%s,%s,'received',%s,%s)",
                                    (uuid.uuid4(), AGENT_ID, turn_id, event.get("peer_id", "unknown"), event.get("message", "")[:160]))
                if decision.get("action") == "talk" and outcome.get("success"):
                    cur.execute("INSERT INTO communication_events(id,agent_id,turn_id,direction,peer_id,message) VALUES(%s,%s,%s,'sent',%s,%s)",
                                (uuid.uuid4(), AGENT_ID, turn_id, decision.get("target", ""), decision.get("message", "")[:160]))
                if on_commit:
                    on_commit(cur)
                cur.execute("DELETE FROM pending_world_actions WHERE turn_id=%s", (turn_id,))
        return True

    def recovery(self):
        with self._connect() as conn:
            state = conn.execute("SELECT state,last_turn_id FROM agent_state WHERE agent_id=%s", (AGENT_ID,)).fetchone()
            completed_count = conn.execute("SELECT count(*) FROM completed_turns WHERE agent_id=%s", (AGENT_ID,)).fetchone()[0]
            turns = conn.execute("SELECT turn_id FROM completed_turns WHERE agent_id=%s ORDER BY committed_at DESC LIMIT 10000", (AGENT_ID,)).fetchall()
            observations = conn.execute("SELECT payload FROM observations WHERE agent_id=%s ORDER BY created_at DESC LIMIT 10", (AGENT_ID,)).fetchall()
            memories = conn.execute("SELECT id,memory_text,created_at FROM memories WHERE agent_id=%s ORDER BY created_at DESC LIMIT 20", (AGENT_ID,)).fetchall()
            plan = conn.execute("SELECT id,steps FROM plans WHERE agent_id=%s AND status='active' ORDER BY created_at DESC LIMIT 1", (AGENT_ID,)).fetchone()
            reflections = conn.execute("SELECT reflection,source_turn_ids FROM reflection_records WHERE agent_id=%s ORDER BY created_at DESC LIMIT 5", (AGENT_ID,)).fetchall()
            pending = conn.execute("SELECT turn_id,run_id,ordinal,observation,decision FROM pending_world_actions WHERE agent_id=%s", (AGENT_ID,)).fetchall()
        return {"state": state[0] if state else None, "last_turn_id": state[1] if state else None,
                "completed_turn_ids": {r[0] for r in turns}, "completed_count": completed_count,
                "recent_observations": [r[0] for r in observations],
                "memories": memories, "plan": plan, "reflections": reflections, "pending": pending}

    def save_plan(self, steps):
        with self._connect() as conn:
            conn.execute("UPDATE plans SET status='failed',updated_at=now() WHERE agent_id=%s AND status='active'", (AGENT_ID,))
            conn.execute("INSERT INTO plans(id,agent_id,steps,status) VALUES(%s,%s,%s,'active')", (uuid.uuid4(), AGENT_ID, json.dumps(steps)))

    def finish_plan(self, status="completed"):
        if status not in {"completed","failed"}:
            raise ValueError("Invalid plan status")
        with self._connect() as conn:
            conn.execute("UPDATE plans SET status=%s,updated_at=now() WHERE agent_id=%s AND status='active'",
                         (status, AGENT_ID))

    def save_reflection(self, text, turn_ids):
        with self._connect() as conn:
            conn.execute("INSERT INTO reflection_records(id,agent_id,source_turn_ids,reflection) VALUES(%s,%s,%s,%s)",
                         (uuid.uuid4(), AGENT_ID, list(turn_ids), text))

    def recent_outcomes(self, limit=5):
        with self._connect() as conn:
            return conn.execute("SELECT turn_id,payload FROM action_outcomes WHERE agent_id=%s ORDER BY created_at DESC LIMIT %s", (AGENT_ID, limit)).fetchall()

    def record_communication(self, turn_id, direction, peer_id, message):
        with self._connect() as conn:
            conn.execute("INSERT INTO communication_events(id,agent_id,turn_id,direction,peer_id,message) VALUES(%s,%s,%s,%s,%s,%s)",
                         (uuid.uuid4(), AGENT_ID, turn_id, direction, peer_id, message))

    def reconcile(self, turn_id, confirmed_outcome, world):
        """Commit a pending action only after its result is confirmed externally.

        Never replay apply(): the world may already have executed the action.
        """
        with self._connect() as conn:
            row = conn.execute("SELECT run_id,ordinal,observation,decision FROM pending_world_actions WHERE turn_id=%s AND agent_id=%s",
                               (turn_id, AGENT_ID)).fetchone()
        if row is None:
            raise ValueError("No pending turn with this identifier")
        if not isinstance(confirmed_outcome, dict) or "success" not in confirmed_outcome:
            raise ValueError("A confirmed world outcome is required")
        state = world.observe(AGENT_ID)
        return self.commit_turn(row[0], turn_id, row[1], row[2], row[3], confirmed_outcome, state)
