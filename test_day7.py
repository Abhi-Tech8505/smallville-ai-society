"""Opt-in integration suite. Only uses smallville_world_test and fresh run IDs."""
import json
import os
import subprocess
import sys
import unittest
from uuid import uuid4
from unittest.mock import patch

import psycopg

from database import Store, WriterBusy
from interactions import World
from recovery import restore, snapshot
from resources import ResourceManager
from terrain import make_map


def canonical(world):
    return json.loads(json.dumps(snapshot(world)))


def exercise(world):
    world.interact("pickup","E1","collect",(2,15),amount=2)
    world.interact("drink","E3","drink",(12,10))
    world.interact("greeting","E2","message","E1",text="Ready")
    world.entities["E1"].movement.navigate((4,12))
    world.update(.123)
    world.clock.pause()


class SnapshotTests(unittest.TestCase):
    def test_round_trip(self):
        world = World.demo(ResourceManager(make_map()))
        exercise(world)
        saved = canonical(world)
        restored = restore(saved,world.events)
        self.assertEqual(canonical(restored),saved)
        for w in (world,restored):
            w.clock.run()
            w.update(900)
        self.assertEqual(canonical(world),canonical(restored))
        self.assertEqual(world.events,restored.events)


@unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","Opt in with SMALLVILLE_DB_TESTS=1")
class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.key = "test-"+uuid4().hex

    def store(self):
        return Store(self.key,test=True)

    def test_exclusive_process(self):
        with self.store():
            with self.assertRaises(WriterBusy):
                with self.store():
                    pass
            other = subprocess.run([sys.executable,"headless.py","--test","--run",self.key,
                                    "--seconds","0"],capture_output=True,text=True,timeout=15)
            self.assertNotEqual(other.returncode,0)
            self.assertIn("already has a writer",other.stderr)
        with self.store() as store:
            self.assertEqual(store.last_log,0)

    def test_commit_restore_duplicate(self):
        with self.store() as store:
            exercise(store.world)
            store.save(True)
            saved = canonical(store.world)
        with self.store() as store:
            self.assertEqual(canonical(store.world),saved)
            store.world.clock.run()
            result = store.world.interact("pickup","E1","collect",(2,15))
            self.assertEqual(result.reason,"Duplicate request")
            store.world.update(100)
            store.save(True)
            self.assertEqual(store.last_log,2)
            self.assertEqual(store.world.resources.at((2,15)).quantity,2)
            self.assertEqual(store.world.entities["E1"].movement.position,(4,12))

    def test_unbounded_event_history(self):
        with self.store() as store:
            store.world.update(9000)
            self.assertEqual(len(store.world.events),80)
            count = store.world._number
            self.assertGreater(count,80)
            store.save()
            store.save()
        with self.store() as store:
            stats = store.db.execute("SELECT count(*),min(event_id),max(event_id) FROM world_events WHERE run_id=%s",
                                     (self.key,)).fetchone()
            self.assertEqual(stats,(count,1,count))
            self.assertEqual(store.world.events[0].number,count-79)

    def test_rollback(self):
        with self.store() as store:
            store.world.debug_collect((2,15))
            with patch("database.snapshot",side_effect=RuntimeError("injected write failure")):
                with self.assertRaises(RuntimeError):
                    store.save(True)
            self.assertEqual(store.last_log,0)
            self.assertEqual(len(store.pending),1)
        with self.store() as store:
            self.assertEqual(store.world.resources.at((2,15)).quantity,3)
            self.assertEqual(store.world._number,1)
            self.assertEqual(store.db.execute("SELECT count(*) FROM world_logs WHERE run_id=%s",
                                              (self.key,)).fetchone()[0],0)

    def test_broken_connection(self):
        with self.store() as store:
            store.world.update(1)
            store.save(True)
            store.world.update(2)
            store.db.close()
            with self.assertRaises(psycopg.Error):
                store.save(True)
        with self.store() as store:
            self.assertEqual(store.world.clock.tick,1)
            self.assertEqual(store.last_log,1)

    def test_process_crash(self):
        code = """
import os, sys
from database import Store
with Store(sys.argv[1], test=True) as store:
    w = store.world
    w.interact('once','E1','collect',(2,15))
    w.update(1)
    store.save(True)
    w.debug_collect((2,15))
    with store.db.transaction():
        store._write(2, True)
        os._exit(17)
"""
        child = subprocess.run([sys.executable,"-c",code,self.key],timeout=15)
        self.assertEqual(child.returncode,17)
        with self.store() as store:
            self.assertEqual(store.last_log,1)
            w = store.world
            self.assertEqual(w.resources.at((2,15)).quantity,2)
            self.assertEqual(w.entities["E1"].inventory["Berry"],1)
            self.assertEqual(w.interact("once","E1","collect",(2,15)).reason,"Duplicate request")
            store.save(True)
            self.assertEqual(store.last_log,2)
            self.assertEqual(store.db.execute("SELECT array_agg(event_id ORDER BY event_id) FROM world_events WHERE run_id=%s",
                                              (self.key,)).fetchone()[0],[1,2,3])

    def test_paused_heartbeat(self):
        from runtime import Runtime
        with self.store() as store:
            store.world.clock.pause()
            with Runtime(store) as live:
                live.stop.wait(2.15)
            rows = store.db.execute("SELECT log_id,tick,paused FROM world_logs WHERE run_id=%s ORDER BY log_id",
                                    (self.key,)).fetchall()
            self.assertEqual(rows[:2],[(1,0,True),(2,0,True)])
        with self.store() as store:
            store.world.clock.run()
            store.world.update(1)
            store.save(True)
            self.assertEqual(store.last_log,len(rows)+1)
            self.assertEqual(store.world.clock.tick,1)
