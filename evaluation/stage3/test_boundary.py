import unittest
from queue import SimpleQueue
from types import SimpleNamespace
from unittest.mock import patch, Mock

from controllers import Controller
from registry import new_world
from contract import observe
from test_external import request
from evaluation.stage3.boundary import heartbeat, drain


class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.w = new_world("duo")
        self.store = SimpleNamespace(world=self.w, save=Mock())
        self.controllers = [Controller(a) for a in self.w.agents.values()]

    def test_deadline_and_exact_cap(self):
        self.assertFalse(heartbeat(self.store, 10, 10.9, 1))
        self.assertTrue(heartbeat(self.store, 10, 11.1, 1))
        self.assertFalse(heartbeat(self.store, 10, 9999, 1))
        self.assertEqual(self.w.clock.tick, 1)
        self.store.save.assert_called_once_with(heartbeat=True, recover=True)

    def test_missing_deadline_fails_explicitly(self):
        with self.assertRaises(RuntimeError):
            heartbeat(self.store, 10, 19, 10)
        self.assertEqual(self.w.clock.tick, 0)

    def test_transient_lag_catches_up_in_order(self):
        for expected in (1, 2):
            self.assertTrue(heartbeat(self.store, 10, 12.68, 3))
            self.assertEqual(self.w.clock.tick, expected)
        self.assertFalse(heartbeat(self.store, 10, 12.68, 3))
        self.assertEqual(self.store.save.call_count, 2)

    def test_failed_commit_propagates_without_second_update(self):
        self.store.save.side_effect = ConnectionError("interrupted")
        with self.assertRaises(ConnectionError):
            heartbeat(self.store, 10, 11, 10)
        self.store.save.assert_called_once()
        self.assertEqual(self.w.clock.tick, 1)

    def queue_result(self, c):
        obs = observe(self.w, c.agent)
        cmd = request(obs, "collect")
        c.agent.outbox = dict(observe=obs, command=cmd, feedback=dict(success=True), result=obs)
        c.agent.feedback = c.agent.outbox["feedback"]
        c.agent.confirmed = True
        c.pipe = SimpleNamespace(incoming=SimpleQueue(), outgoing=Mock())
        return obs["request_id"]

    @patch("controllers.execute", side_effect=AssertionError("world action during drain"))
    @patch("controllers.observe", side_effect=AssertionError("new observation during drain"))
    def test_delayed_ack_and_idempotent_repeat(self, obs, execute):
        receipts = []
        ids = [self.queue_result(c) for c in self.controllers]
        for c in self.controllers:
            def save(packet, controller=c):
                rid = packet["observe"]["request_id"]
                self.assertIn("feedback", packet)
                receipts.append(rid)
                controller.pipe.incoming.put(dict(count=1, request_id=rid))
            c.pipe.outgoing.put.side_effect = save
        # First worker finishes before second becomes eligible for delivery.
        from time import monotonic
        self.controllers[1].next = monotonic() + .15
        for _ in range(2):
            drain(self.store, self.controllers)
        self.assertCountEqual(ids, receipts)
        self.assertTrue(all(not c.agent.outbox for c in self.controllers))
        self.assertEqual(self.w.clock.tick, 0)

    def test_disconnected_ack_is_preserved(self):
        c = self.controllers[0]
        rid = self.queue_result(c)
        c.pipe.close = Mock()
        c.pipe.incoming.put(dict(error="unavailable"))
        with self.assertRaises(TimeoutError):
            drain(self.store, self.controllers, .2)
        self.assertEqual(c.agent.outbox["observe"]["request_id"], rid)
        self.assertEqual(c.agent.status, "Offline")

    def test_unexecuted_decision_never_applied(self):
        c = self.controllers[0]
        c.pending = observe(self.w, c.agent)
        c.pump = Mock(side_effect=AssertionError("decision executed"))
        drain(self.store, self.controllers)
        c.pump.assert_not_called()
