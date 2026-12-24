import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from controllers import Controller, Controllers
from registry import new_world
from runtime import Interrupted, Runtime


class RuntimeReliability(unittest.TestCase):
    def setUp(self):
        self.world = new_world("duo")
        self.store = SimpleNamespace(world=self.world, last_log=0, save=Mock())
        self.runtime = Runtime(self.store, heartbeat_limit=4)
        self.runtime.previous, self.runtime.deadline = 10, 11
        self.runtime.monitor.report = Mock()
        self.runtime.controllers.pump = Mock()
        self.rows=[]
        self.now=11

    def save(self, **options):
        self.assertTrue(options["heartbeat"])
        self.store.last_log += 1
        self.rows.append((self.store.last_log,self.world.clock.tick))

    @patch("runtime.monotonic")
    def test_slow_save_keeps_all_boundaries_and_cap(self, time):
        time.side_effect=lambda: self.now
        def slow_save(**options):
            self.save(**options)
            if self.store.last_log==1:
                self.now=13.6
        self.store.save.side_effect=slow_save
        self.runtime._sync(11)
        self.assertEqual(self.rows,[(1,1),(2,2),(3,3)])
        self.assertAlmostEqual(self.runtime.previous,13.6)
        self.now=14
        self.runtime._sync(self.now)
        self.runtime._sync(30)
        self.assertEqual(self.rows,[(1,1),(2,2),(3,3),(4,4)])
        self.assertTrue(self.runtime.stop.is_set())

    @patch("runtime.monotonic",return_value=19)
    def test_backlog_aborts_before_another_tick(self, time):
        with self.assertRaises(Interrupted):
            self.runtime._sync(19)
        self.store.save.assert_not_called()
        self.assertEqual(self.world.clock.tick,0)
        self.assertTrue(self.runtime.stop.is_set())

    def test_db_interruption_prevents_retrying_uncommitted_tick_in_memory(self):
        self.store.save.side_effect=ConnectionError("uncertain commit")
        with self.assertRaises(ConnectionError):
            self.runtime._sync(11)
        with self.assertRaises(Interrupted):
            self.runtime._sync(12)
        self.assertEqual(self.store.last_log,0)
        self.store.save.assert_called_once()
        self.runtime.controllers.pump.assert_not_called()

    @patch("controllers.execute", side_effect=AssertionError("action during shutdown"))
    @patch("controllers.observe", side_effect=AssertionError("inference observation during shutdown"))
    def test_runtime_shutdown_persists_acknowledgement_without_deciding(self, observe_mock, execute):
        a,b=self.world.agents.values()
        ctrl=Controller(a)
        obs=dict(request_id="committed")
        ctrl.agent.outbox=dict(observe=obs,feedback={"success":True})
        ctrl.agent.confirmed=True
        ctrl.pipe=Mock()
        ctrl.pipe.incoming.get_nowait.return_value=dict(count=4,request_id="committed")
        scheduler=self.runtime.controllers=Controllers(self.world)
        scheduler.controllers[a.id]=ctrl
        untouched=scheduler.controllers[b.id]=Controller(b)
        untouched.pump=Mock()
        self.runtime.thread=Mock()
        self.runtime.__exit__(None,None,None)
        scheduler.drain(self.store)
        self.assertFalse(a.outbox)
        self.assertEqual(a.memory_count,4)
        self.assertEqual(self.store.save.call_count,2)
        untouched.pump.assert_not_called()

    def test_shutdown_preserves_pending_route_and_reports_failure(self):
        a=next(iter(self.world.agents.values()))
        a.outbox={"observe":{"request_id":"route"}}
        a.feedback={"target":[5,13]}
        self.runtime.thread=Mock()
        with self.assertRaisesRegex(Interrupted,"Unfinished route"):
            self.runtime.__exit__(None,None,None)
        self.assertEqual(a.outbox["observe"]["request_id"],"route")
