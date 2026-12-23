"""Regression coverage for external decisions. No Ollama service required."""
import json
import unittest
from unittest.mock import patch

from contract import observe, execute, MAX_AGE
from controllers import Controller
from registry import new_world
from recovery import snapshot, restore


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.w = new_world()
        self.a, = self.w.agents.values()
        self.e = self.w.entities[self.a.entity]
        self.c = Controller(self.a)
        self.addCleanup(self.c.close)

    def reply(self, cmd):
        envelope = {k:self.c.pending[k] for k in ("request_id","agent_id","observation_id")}
        self.c.pipe.incoming.get_nowait.return_value = dict(command=envelope | cmd,goal="Find food",
                                                           inference_ms=274, memories=[2])

    def test_resources_and_depletion(self):
        obs = observe(self.w,self.a)
        self.assertIn("Water",[s["item"] for s in obs["known"]])
        self.assertTrue(any(c["action"]=="move" and c.get("item")=="Water" for c in obs["legal"]))
        self.w.resources.collect((2,15),3)
        next_obs = observe(self.w,self.a)
        self.assertFalse(any(c.get("target")==[2,15] and c["action"]=="collect"
                             for c in next_obs["legal"]))
        self.assertEqual(next(r["stock"] for r in next_obs["known"] if r["position"]==[2,15]),0)
        self.w.update(60)
        self.assertGreater(next(r["stock"] for r in observe(self.w,self.a)["known"]
                                if r["position"]==[2,15]),0)

    @patch("controllers.Pipe")
    def test_blocked_after_dispatch(self, pipe):
        self.c.pump(self.w,1)
        self.reply(dict(action="move",target=[4,15]))
        self.c.pump(self.w,2)
        self.assertEqual(self.a.successes,0)
        self.w.spawn("blocker",(4,15))
        self.w.update(1)
        self.c.pump(self.w,3)
        self.assertEqual(self.a.failures,1)
        self.assertEqual(self.a.successes,0)
        self.assertEqual(self.a.feedback,dict(success=False,reason="Blocked"))
        pipe.return_value.outgoing.put.assert_called_with(dict(feedback=self.a.feedback))

    @patch("controllers.Pipe")
    def test_approach_recovery_and_no_duplicates(self, pipe):
        self.c.pump(self.w,1)
        obs = self.c.pending
        cmd = next(c for c in obs["legal"] if c.get("item")=="Water" and c["action"]=="move")
        self.reply(cmd)
        request = pipe.return_value.incoming.get_nowait.return_value["command"]
        self.c.pump(self.w,2)
        self.w.update(2)
        self.c.pump(self.w,4)
        pipe.return_value.incoming.get_nowait.return_value = dict(saved=[3],count=3)
        self.c.pump(self.w,4.1)
        restored = restore(json.loads(json.dumps(snapshot(self.w))),self.w.events)
        a = restored.agents[self.a.id]
        self.assertEqual(a.record(),self.a.record())
        self.assertEqual(a.memory_count,3)
        self.assertEqual(a.successes,1)
        self.assertEqual(restored.entities[a.entity].control.goal,"Find food")
        self.assertEqual(execute(restored,a,obs,request,1)["reason"],"Duplicate request")
        self.assertTrue(restored.accessible_resources(a.entity,"drink"))

    @patch("controllers.Pipe")
    def test_timeout_reconnect_and_late_reply(self, pipe):
        self.c.pump(self.w,1)
        old = self.c.pending["observation_id"]
        self.reply(dict(action="collect",item="Berry",target=[2,15]))
        self.c.pump(self.w,MAX_AGE+2)
        self.assertFalse(self.e.inventory)
        self.assertEqual(self.a.status,"Offline")
        self.c.pump(self.w,MAX_AGE+3)
        self.assertEqual(pipe.call_count,1)
        self.c.pump(self.w,MAX_AGE+13)
        self.assertNotEqual(old,self.c.pending["observation_id"])
        self.c.pump(self.w,MAX_AGE+14)
        self.assertFalse(self.e.inventory)
        self.assertEqual(self.a.failures,1)
        self.assertIn("Mismatched",self.a.feedback["reason"])

    @patch("controllers.Pipe")
    def test_interrupted_route_fails_once(self, pipe):
        self.c.pump(self.w,1)
        self.reply(dict(action="move",target=[4,15]))
        self.c.pump(self.w,2)
        self.e.movement.speed = 0.1
        self.e.health = 0
        self.w.update(2)
        self.c.pump(self.w,3)
        self.assertEqual(self.a.feedback,dict(success=False,reason="Incapacitated"))
        self.assertEqual(self.a.failures,1)
        self.assertEqual(self.a.successes,0)

    def test_long_run_repeated_observations(self):
        for _ in range(240):
            observe(self.w,self.a)
            self.w.update(15)
        self.assertEqual(self.w.clock.tick,3600)
        self.assertEqual((self.e.hunger,self.e.thirst),(80,80))
        self.assertLessEqual(len(self.a.sites),64)
        self.assertFalse(self.w._completed)
