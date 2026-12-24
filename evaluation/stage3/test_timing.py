import os
from time import monotonic
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from database import Store, TEST
from evaluation.stage3.boundary import heartbeat
from evaluation.stage3.timing import OPTIONS, TimedConnection


@unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","requires isolated PostgreSQL")
class DatabaseTimingTests(unittest.TestCase):
    def connect(self, name):
        self.assertEqual(name, TEST)
        return TimedConnection.connect(dbname=TEST,autocommit=True,connect_timeout=5,options=OPTIONS)

    def test_delayed_transaction_keeps_real_ticks_in_order(self):
        with patch("database.connect", self.connect), Store("s3a-"+uuid4().hex, test=True) as store:
            write=store._write
            def delayed_write(*args):
                store.db.execute("select pg_sleep(2.1)")
                write(*args)
            start=monotonic()-1
            with patch.object(store,"_write",delayed_write):
                heartbeat(store,start,monotonic(),3)
            self.assertGreaterEqual(store.db.transaction_ms,2100)
            for tick in (2,3):
                self.assertTrue(heartbeat(store,start,monotonic(),3))
                self.assertEqual(store.world.clock.tick,tick)
            self.assertEqual(store.db.execute("select log_id,tick from world_logs where run_id=%s order by log_id",
                                              (store.run_id,)).fetchall(),[(1,1),(2,2),(3,3)])

    def test_stalled_statement_rolls_back_heartbeat_and_snapshot(self):
        with patch("database.connect",self.connect), Store("s3a-"+uuid4().hex,test=True) as store:
            write=store._write
            def stall(*args):
                write(*args)
                store.db.execute("select pg_sleep(6)")
            with patch.object(store,"_write",stall), self.assertRaises(psycopg.errors.QueryCanceled):
                store.save(True)
            self.assertEqual(store.last_log,0)
            self.assertEqual(store.db.execute("select last_log_id from world_state where run_id=%s",
                                              (store.run_id,)).fetchone(),(0,))
            self.assertEqual(store.db.execute("select count(*) from world_logs where run_id=%s",
                                              (store.run_id,)).fetchone(),(0,))
