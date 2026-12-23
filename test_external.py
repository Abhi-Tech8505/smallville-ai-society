"""World boundaries without inference. Opt-in database check uses only the test store."""
import json
import os
import unittest
from uuid import uuid4
from unittest.mock import patch

from automation import BASIC_AUTO, MANUAL, EXTERNAL_AGENT
from contract import observe, execute
from controllers import Controllers
from registry import Registration, new_world, bind, unregister
from recovery import snapshot, restore


def request(obs, action, **kwargs):
    choice = next(c for c in obs["legal"] if c["action"] == action)
    return {k:obs[k] for k in ("agent_id","observation_id","request_id")} | choice | kwargs


class ExternalTests(unittest.TestCase):
    def setUp(self):
        self.w = new_world()
        self.a, = self.w.agents.values()
        self.e = self.w.entities["L1"]
        self.obs = observe(self.w,self.a)

    def send(self, action, **kwargs):
        return execute(self.w,self.a,self.obs,request(self.obs,action,**kwargs),0)

    def test_population(self):
        w = new_world("empty")
        w.update(5)
        self.assertFalse(w.entities)
        self.assertEqual(w.clock.tick,5)
        self.assertEqual(list(self.w.entities),["L1"])
        with self.assertRaises(ValueError):
            bind(self.w,self.a,(4,15))
        unregister(self.w,self.a.id)
        self.assertFalse(self.w.entities)
        self.assertFalse(self.send("collect")["success"])

    def test_reserved_mode_without_registration(self):
        w = new_world("demo")
        w.set_mode("E1",EXTERNAL_AGENT)
        self.assertNotEqual(w.entities["E1"].control.mode,EXTERNAL_AGENT)
        self.assertFalse(w.entities["E1"].movement.navigate((3,16),controller=EXTERNAL_AGENT))

    def test_ownership(self):
        for mode in (BASIC_AUTO,MANUAL,EXTERNAL_AGENT):
            self.assertFalse(self.e.movement.navigate((4,15),controller=mode))
            self.assertFalse(self.w.interact("x","L1","rest",controller=mode).success)
        with self.assertRaises(ValueError):
            self.w.set_mode("L1",BASIC_AUTO)
        self.assertTrue(self.send("move")["success"])
        self.w.update(1)
        self.assertNotEqual(self.e.position,(3,15))

    def test_invalid(self):
        for args in (dict(target=[2.0,15]),dict(target=[1,0]),dict(agent_id="wrong"),
                     dict(observation_id="wrong"),dict(amount=2),dict(message="hi")):
            self.assertFalse(self.send("collect",**args)["success"])
        self.w.update(26)
        self.assertEqual(self.send("collect")["reason"],"Stale observation")
        self.assertFalse(self.e.inventory)

    def test_failed_stock_pause_duplicate(self):
        self.w.clock.pause()
        self.assertEqual(self.send("collect")["reason"],"Paused")
        self.w.clock.run()
        self.assertTrue(self.send("collect")["success"])
        self.assertEqual(self.send("collect")["reason"],"Duplicate request")
        self.obs = observe(self.w,self.a)
        self.w.resources.collect((2,15),2)
        self.assertEqual(self.send("collect")["reason"],"Insufficient stock")
        self.assertEqual(self.e.inventory["Berry"],1)
        before = self.e.hunger
        self.assertTrue(self.send("eat")["success"])
        self.assertLess(self.e.hunger,before)

    def test_restore(self):
        self.send("collect")
        w = restore(json.loads(json.dumps(snapshot(self.w))),self.w.events)
        a, = w.agents.values()
        self.assertIs(w.entities["L1"].owner,a)
        self.assertEqual(execute(w,a,self.obs,request(self.obs,"collect"),0)["reason"],"Duplicate request")
        self.assertEqual(w.entities["L1"].inventory["Berry"],1)
        demo = new_world("demo")
        data = snapshot(demo)
        del data["agents"]
        old = restore(data,demo.events)
        self.assertFalse(old.agents)
        self.assertEqual(list(old.entities),["E1","E2","E3"])

    def test_communication(self):
        bind(self.w,Registration("second","Test recipient","T","test","test",False),(4,15))
        self.e.inventory["Berry"]=1
        self.obs = observe(self.w,self.a)
        self.assertTrue(self.send("talk",message="Hello")["success"])
        self.obs = observe(self.w,self.a)
        self.assertTrue(self.send("share")["success"])
        self.assertEqual(self.w.entities["T"].inventory["Berry"],1)
        self.assertEqual(self.w.entities["T"].inbox[0],("L1","Hello"))

    def test_disconnect_reconnect(self):
        controllers = Controllers(self.w)
        with patch("controllers.Pipe") as pipe:
            controllers.pump()
            c = controllers.controllers[self.a.id]
            pipe.return_value.incoming.get_nowait.return_value = {"error":"connection refused"}
            controllers.pump()
            self.assertEqual(self.a.status,"Offline")
            self.assertEqual(self.e.control.mode,EXTERNAL_AGENT)
            self.assertFalse(self.e.inventory)
            c.next = 0
            controllers.pump()
            pipe.return_value.incoming.get_nowait.return_value = {"command":request(c.pending,"collect")}
            controllers.pump()
            self.assertEqual(self.a.status,"Online")
            self.assertEqual(self.e.inventory["Berry"],1)
            controllers.pump()
            controllers.close()

    def test_feedback_after_stock_change(self):
        controllers = Controllers(self.w)
        with patch("controllers.Pipe") as pipe:
            controllers.pump()
            c = controllers.controllers[self.a.id]
            response = request(c.pending,"collect")
            self.w.resources.collect((2,15),3)
            inbox = pipe.return_value.incoming
            inbox.get_nowait.return_value = {"command":response}
            controllers.pump()
            self.assertEqual(self.a.feedback["reason"],"Insufficient stock")
            self.assertFalse(self.e.inventory)
            inbox.get_nowait.return_value = {"saved":[1,2,3]}
            controllers.pump()
            c.next = 0
            controllers.pump()
            self.assertEqual(c.pending["previous"],self.a.feedback)
            controllers.close()

    def test_empty_ui(self):
        os.environ["SDL_VIDEODRIVER"]="dummy"
        import main
        import pygame as pg
        frames = [[pg.event.Event(pg.MOUSEMOTION,pos=(80,544)),
                   pg.event.Event(pg.KEYDOWN,key=pg.K_a)],
                  [pg.event.Event(pg.QUIT)]]
        with patch.object(pg.event,"get",side_effect=frames):
            main.main(display_path=None,population="empty")

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL opt in")
    def test_database_reopen(self):
        from database import Store
        key = "registration-"+uuid4().hex
        with Store(key,test=True,population="llama") as s:
            w = s.world
            a, = w.agents.values()
            obs = observe(w,a)
            self.assertTrue(execute(w,a,obs,request(obs,"collect"),0)["success"])
            s.save()
        with Store(key,test=True,population="empty") as s:
            w = s.world
            a, = w.agents.values()
            self.assertEqual(list(w.entities),["L1"])
            self.assertEqual(execute(w,a,obs,request(obs,"collect"),0)["reason"],"Duplicate request")
