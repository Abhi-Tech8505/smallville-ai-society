"""PostgreSQL setup and single-writer transactional checkpoints."""
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

from interactions import Event, World
from recovery import restore, snapshot
from resources import ResourceManager
from terrain import make_map

ROOT = Path(__file__).resolve().parent
LIVE = "smallville_world"
TEST = "smallville_world_test"


def connect(name):
    if name not in (LIVE, TEST, "postgres"):
        raise ValueError("Unsupported database")
    config = ROOT / ".env"
    if os.getenv("SMALLVILLE_LOCAL") == "1":
        config = ROOT / ".pg-test" / ".env"
    load_dotenv(config, interpolate=False)
    return psycopg.connect(dbname=name, host=os.getenv("PGHOST", "127.0.0.1"),
                           port=os.getenv("PGPORT", "5433"), autocommit=True,
                           connect_timeout=int(os.getenv("PGCONNECT_TIMEOUT", "5")),
                           options="-c statement_timeout=10000 -c lock_timeout=3000")


def setup():
    with connect("postgres") as admin:
        for name in (LIVE, TEST):
            if not admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    for name in (LIVE, TEST):
        with connect(name) as db, db.transaction():
            for file in sorted((ROOT / "migrations").glob("*.sql")):
                db.execute(file.read_text(encoding="utf-8"))
            print(name, db.info.host, db.info.port, db.info.server_version, "ready")


class WriterBusy(RuntimeError):
    pass


class Store:
    def __init__(self, run_id="default", test=False):
        if not run_id.strip():
            raise ValueError("Run ID cannot be blank")
        self.run_id = run_id
        self.database = TEST if test else LIVE
        self.pending = []
        self.last_log = 0

    def __enter__(self):
        self.db = connect(self.database)
        try:
            self._load()
        except BaseException:
            self.db.close()
            raise
        return self

    def __exit__(self, *exc):
        self.world.event_sink = None
        self.db.close()

    def _load(self):
        db, key = self.db, (self.run_id,)
        if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 7))", key).fetchone()[0]:
            raise WriterBusy(f"Run {self.run_id} already has a writer")
        self.pending.clear()
        self.last_log = 0
        with db.transaction():
            row = db.execute("SELECT last_log_id,state FROM world_state WHERE run_id=%s",key).fetchone()
            if row:
                self.last_log, state = row
                rows = db.execute("""SELECT event_id,action,actor,detail,tick,day,
                                     to_char(world_time,'HH24:MI') FROM world_events
                                     WHERE run_id=%s ORDER BY event_id DESC LIMIT 80""",key).fetchall()
                self.world = restore(state, [Event(*r) for r in reversed(rows)])
            else:
                db.execute("INSERT INTO simulation_runs(run_id) VALUES (%s)",key)
                self.world = World(ResourceManager(make_map()))
                self.pending.extend(self.world.events)
                self._write(0, False)
                self.pending.clear()
        self.world.event_sink = self.pending.append

    def _write(self, number, heartbeat):
        w, run = self.world, self.run_id
        c = w.clock
        with self.db.cursor() as cur:
            if self.pending:
                cur.executemany("""INSERT INTO world_events
                    (run_id,event_id,tick,day,world_time,action,actor,detail)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [(run,e.number,e.tick,e.day,e.world_time,e.action,e.actor,e.text)
                     for e in self.pending])
            if heartbeat:
                cur.execute("""INSERT INTO world_logs
                    (run_id,log_id,tick,day,world_time,paused,weather,last_event)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (run,number,c.tick,c.day,c.world_time,not c.running,c.weather,w._number))
            cur.execute("""INSERT INTO world_state(run_id,last_log_id,state) VALUES (%s,%s,%s)
                        ON CONFLICT (run_id) DO UPDATE SET last_log_id=excluded.last_log_id,
                        state=excluded.state,saved_at=clock_timestamp()""",
                        (run,number,Jsonb(snapshot(w))))

    def save(self, heartbeat=False):
        number = self.last_log + int(heartbeat)
        with self.db.transaction():
            self._write(number, heartbeat)
        self.last_log = number
        self.pending.clear()


if __name__ == "__main__":
    setup()
