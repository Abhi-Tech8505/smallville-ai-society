"""PostgreSQL setup and single-writer transactional checkpoints."""
import os
import sys
from uuid import uuid4
from time import sleep, perf_counter, time
from environment import Calendar, config, local_seconds
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

from interactions import Event
from recovery import restore, snapshot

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
                           options="-c statement_timeout=4500 -c lock_timeout=3000 -c transaction_timeout=5000 -c synchronous_commit=on")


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
    def __init__(self, run_id="default", test=False, configured=False, population=None):
        self.population = population or ("demo" if test else "llama")
        if not run_id.strip():
            raise ValueError("Run ID cannot be blank")
        self.run_id = run_id
        self.database = TEST if test else LIVE
        self.pending = []
        self.last_log = 0
        self.configured = configured
        self.policy = config()["operations"]
        self.errors = self.recoveries = self.write_ms = self.restarts = 0
        self.last_checkpoint = self.last_heartbeat = None
        self.db_bytes = None
        self.commit = None
        self.attempt = uuid4().hex

    def __enter__(self):
        for i in range(1 + (self.policy["retries"] if self.configured else 0)):
            try:
                self.db = connect(self.database)
                self._load()
                return self
            except BaseException as exc:
                if hasattr(self,"db"):
                    self.db.close()
                if not self.configured or not isinstance(exc,psycopg.OperationalError) or i==self.policy["retries"]:
                    raise
                self._delay(i)

    def _delay(self,i):
        self.errors += 1
        delay = min(30,self.policy["backoff_seconds"]*2**i)
        print(f"LOGGING INTERRUPTED {self.run_id}: reconnect {i+1} in {delay}s",file=sys.stderr)
        sleep(delay)

    def __exit__(self, *exc):
        if self.pending:
            print(f"UNCONFIRMED: {len(self.pending)} events on {self.run_id} at tick {self.world.clock.tick}. "
                  "Reopen the last committed checkpoint.",file=sys.stderr)
        self.world.event_sink = None
        self.db.close()

    def _lock(self):
        db, key = self.db, (self.run_id,)
        if not db.execute("SELECT pg_try_advisory_lock_shared(2600, 1)").fetchone()[0]:
            raise WriterBusy("Database under maintenance")
        if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 7))", key).fetchone()[0]:
            raise WriterBusy(f"Run {self.run_id} already has a writer")

    def _load(self):
        self._lock()
        db, key = self.db, (self.run_id,)
        self.pending.clear()
        self.last_log = 0
        with db.transaction():
            row = db.execute("SELECT last_log_id,state FROM world_state WHERE run_id=%s",key).fetchone()
            if row:
                self.last_log, state = row
                self.commit = state.get("_commit")
                self.restarts = state.get("_restarts",0)+1
                rows = db.execute("""SELECT event_id,action,actor,detail,tick,day,
                                     to_char(world_time,'HH24:MI') FROM world_events
                                     WHERE run_id=%s ORDER BY event_id DESC LIMIT 80""",key).fetchall()
                self.world = restore(state, [Event(*r) for r in reversed(rows)])
                c = self.world.clock
                if (self.configured and isinstance(c,Calendar) and c.running
                        and c.settings["time"]["sync_with_real_clock"]):
                    shift = local_seconds()/60 - c.absolute%1440
                    c.offset += shift
                    if c.next_weather is not None:
                        c.next_weather += shift
                    self.world._event("sync","World","Local clock aligned")
                    self.pending.append(self.world.events[-1])
            else:
                db.execute("INSERT INTO simulation_runs(run_id) VALUES (%s)",key)
                from registry import new_world
                self.world = new_world(self.population, Calendar(config()) if self.configured else None)
                self.pending.extend(self.world.events)
                self._write(0, False)
                self.commit = self.attempt
                self.pending.clear()
        self.world.event_sink = self.pending.append

    def _write(self, number, heartbeat):
        w, run = self.world, self.run_id
        c = w.clock
        with self.db.cursor() as cur:
            if self.db_bytes is None or number % self.policy["status_seconds"] == 0 or not heartbeat:
                self.db_bytes = cur.execute("SELECT pg_database_size(current_database())").fetchone()[0]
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
                        (run,number,Jsonb(dict(snapshot(w),_commit=self.attempt,_restarts=self.restarts))))

    def save(self, heartbeat=False, recover=False):
        number = self.last_log + int(heartbeat)
        self.attempt = uuid4().hex
        start = perf_counter()
        for i in range(1 + (self.policy["retries"] if recover else 0)):
            try:
                if i:
                    self.db = connect(self.database)
                    self._lock()
                    row = self.db.execute("SELECT last_log_id,state->>'_commit' FROM world_state WHERE run_id=%s",
                                          (self.run_id,)).fetchone()
                    if row == (number,self.attempt):
                        break  # Server committed before the acknowledgement was lost.
                    if row != (self.last_log,self.commit):
                        raise WriterBusy("Checkpoint changed during interruption. Local changes unsaved.")
                with self.db.transaction():
                    self._write(number, heartbeat)
                break
            except (psycopg.OperationalError, psycopg.InterfaceError):
                if not recover or i==self.policy["retries"]:
                    self.errors += 1
                    print(f"Checkpoint unconfirmed: tick {self.world.clock.tick}, {len(self.pending)} pending events",file=sys.stderr)
                    raise
                self.db.close()
                self._delay(i)
        if i:
            self.recoveries += 1
            print("Checkpoint confirmed after reconnect",number,file=sys.stderr)
        # Only release outcomes included in a confirmed world checkpoint.
        for agent in self.world.agents.values():
            agent.confirmed = "feedback" in agent.outbox
        self.commit = self.attempt
        self.last_log = number
        self.pending.clear()
        self.write_ms = round(1000*(perf_counter()-start),2)
        self.last_checkpoint = time()
        if heartbeat:
            self.last_heartbeat = self.last_checkpoint


if __name__ == "__main__":
    setup()
