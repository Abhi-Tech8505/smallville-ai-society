"""Scripted boundary tests. No model or private database needed."""
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from automation import EXTERNAL_AGENT
from contract import observe, execute
from controllers import Controller, Controllers
from recovery import snapshot, restore
from registry import new_world, bind, Registration
from test_external import request


class Duo(unittest.TestCase):
    def setUp(self):
        self.w = new_world("duo")
        self.q, self.l = self.w.agents.values()

    def test_registered_owners_and_wait(self):
        self.assertEqual(set(self.w.entities), {"Q1","L1"})
        for a in (self.q,self.l):
            entity = self.w.entities[a.entity]
            self.assertIs(entity.owner,a)
            self.assertEqual(entity.control.mode,EXTERNAL_AGENT)
        obs = observe(self.w,self.q)
        cmd = request(obs,"wait")
        self.assertFalse(execute(self.w,self.l,obs,cmd,0)["success"])
        self.assertTrue(execute(self.w,self.q,obs,cmd,0)["success"])
        self.assertEqual(execute(self.w,self.q,obs,cmd,0)["reason"],"Duplicate request")
        self.assertEqual(obs["survival"],self.w.entities["Q1"].vitals())

    def test_contention(self):
        w = new_world("llama")
        q = bind(w,Registration("agent_1","Shivmurti","Q1","shivmurti","qwen2.5:1.5b"),(2,15))
        w.resources.collect((2,15),2)
        l = w.agents["agent_2"]
        a,b = observe(w,q),observe(w,l)
        self.assertTrue(execute(w,q,a,request(a,"collect"),0)["success"])
        self.assertFalse(execute(w,l,b,request(b,"collect"),0)["success"])
        self.assertEqual(sum(e.inventory["Berry"] for e in w.entities.values()),1)
        self.assertEqual(w.resources.at((2,15)).quantity,0)

    def test_peer_actions(self):
        w = new_world("llama")
        q = bind(w,Registration("agent_1","Shivmurti","Q1","shivmurti","qwen2.5:1.5b"),(4,15))
        w.entities["Q1"].inventory["Apple"]=1
        for action,args in [("talk",dict(message="Hello")),("share",{})]:
            obs = observe(w,q)
            self.assertTrue(execute(w,q,obs,request(obs,action,**args),0)["success"])
        self.assertEqual(w.entities["L1"].inbox[-1],("Q1","Hello"))
        self.assertEqual(w.entities["L1"].inventory["Apple"],1)
        self.assertFalse(w.entities["Q1"].inventory["Apple"])

    @patch("controllers.Pipe")
    def test_outage_isolated(self,pipe):
        from unittest.mock import MagicMock
        p1,p2 = MagicMock(),MagicMock()
        pipe.side_effect=[p1,p2]
        cs = Controllers(self.w)
        cs.pump()
        p1.incoming.get_nowait.return_value={"error":"lost"}
        obs = cs.controllers["agent_2"].pending
        p2.incoming.get_nowait.return_value={"command":request(obs,"collect")}
        cs.pump()
        self.assertEqual(self.q.status,"Offline")
        self.assertEqual(self.l.successes,1)
        self.assertFalse(self.q.successes)

    @patch("controllers.Pipe")
    def test_route_restart(self,pipe):
        c = Controller(self.q)
        c.pump(self.w,1)
        pipe.return_value.incoming.get_nowait.return_value={"command":request(c.pending,"move")}
        c.pump(self.w,2)
        w=restore(json.loads(json.dumps(snapshot(self.w))),self.w.events)
        a=w.agents["agent_1"]
        w.update(3)
        Controller(a).pump(w,6)
        packet=pipe.return_value.outgoing.put.call_args.args[0]
        self.assertEqual(packet["feedback"]["reason"],"Arrived")
        self.assertEqual(packet["result"]["position"],packet["command"]["target"])
        self.assertEqual(a.successes,1)

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","test database")
    @patch("controllers.Pipe")
    def test_replay_only_feedback_after_checkpoint(self,pipe):
        from database import Store
        run = "duo-"+uuid4().hex
        with Store(run,True,population="duo") as store:
            w = store.world
            c = Controller(w.agents["agent_1"])
            c.pump(w,1)
            cmd = request(c.pending,"collect")
            pipe.return_value.incoming.get_nowait.return_value={"command":cmd}
            c.pump(w,2)
            c.pump(w,3)
            self.assertEqual(pipe.return_value.outgoing.put.call_count,1)
            store.save()
        with Store(run,True) as store:
            w = store.world
            a = w.agents["agent_1"]
            c = Controller(a)
            c.pump(w,4)
            packet=pipe.return_value.outgoing.put.call_args.args[0]
            self.assertTrue(packet["feedback"]["success"])
            self.assertEqual(packet["command"],cmd)
            pipe.return_value.incoming.get_nowait.return_value=dict(count=2,request_id=cmd["request_id"])
            c.pump(w,5)
            self.assertFalse(a.outbox)
            self.assertEqual(w.entities["Q1"].inventory["Apple"],1)
            self.assertEqual(len(w._completed),1)

    @patch("controllers.Pipe")
    def test_wrong_receipt_keeps_feedback(self,pipe):
        c = Controller(self.l)
        c.pump(self.w,1)
        inbox=pipe.return_value.incoming.get_nowait
        inbox.return_value={"command":request(c.pending,"collect")}
        c.pump(self.w,2)
        inbox.return_value=dict(count=5,request_id="old")
        c.pump(self.w,3)
        self.assertTrue(self.l.outbox)
        self.assertEqual(self.l.status,"Offline")
        self.assertEqual(self.w.entities["L1"].inventory["Berry"],1)

    def test_day_intervals_use_clock_not_fps(self):
        from reliability import advance_to
        from environment import Calendar,config
        for speed in (1,10,60,120):
            settings=config()
            settings["time"]["simulation_speed"]=speed
            w=new_world("duo",Calendar(settings))
            advance_to(w,240)
            self.assertEqual(w.clock.tick,240)
            self.assertAlmostEqual(w.entities["Q1"].hunger,24)
            self.assertEqual(w.clock.cycle.day_seconds,86400)
