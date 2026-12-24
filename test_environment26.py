import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg

from database import Store, WriterBusy
from environment import Calendar, configure, config, edit_settings, validate
from interactions import World
from recovery import snapshot, restore
from resources import ResourceManager
from runtime import Runtime
from simulation import Cycle
from terrain import make_map


def fresh(settings=None):
    return World.demo(ResourceManager(make_map()),cycle=Calendar(settings or config()))


def resume(w):
    return restore(json.loads(json.dumps(snapshot(w))),w.events)


class CalendarTests(unittest.TestCase):
    def test_schedule(self):
        c = fresh().clock
        self.assertEqual(c.cycle.day_seconds,86400)
        for time,label in [("00:00","Night"),("05:29","Night"),("05:30","Dawn"),
                           ("06:00","Morning"),("09:00","Daytime"),("12:00","Afternoon"),
                           ("18:00","Evening"),("18:59","Evening"),("19:00","Night")]:
            c.offset = int(time[:2])*60+int(time[3:])
            self.assertEqual((c.world_time,c.phase_name),(time,label))
            light = c.daylight
            c.offset += .01
            self.assertLess(abs(c.daylight-light),.0001)

    def test_midnight(self):
        w = fresh()
        w.clock.offset = 1439
        w.update(60)
        self.assertEqual((w.clock.day,w.clock.world_time),(2,"00:00"))
        self.assertEqual([ev.action for ev in w.events].count("day"),1)

    def test_speed_apply_pause(self):
        w = fresh()
        w.update(60.25)
        self.assertEqual(w.clock.world_time,"08:01")
        before = w.clock.absolute
        d = edit_settings(w.clock)
        d["time"].update(world_day_real_seconds=1440,simulation_speed=60)
        configure(w,d)
        self.assertEqual(w.clock.absolute,before)
        w.clock.pause()
        w.update(100)
        self.assertEqual(w.clock.elapsed_seconds,60.25)
        w.clock.run()
        w.update(1)
        self.assertEqual((w.clock.elapsed_seconds,w.clock.world_time),(120.25,"09:01"))
        self.assertEqual(resume(w).clock.record(),w.clock.record())

    def test_invalid(self):
        for section,key,v in [("time","simulation_speed",-1),("time","simulation_speed",float("nan")),
                              ("time","dawn","25:00"),("time","night","17:00"),
                              ("time","world_day_real_seconds",0),("time","sync_with_real_clock",1),
                              ("weather","manual_condition","Snow"),("weather","mode","auto"),
                              ("weather","minimum_duration_world_minutes",300),
                              ("seasons","season_duration_world_days",True),
                              ("operations","retries",99),("operations","retention_days",0)]:
            d = config()
            d[section][key] = v
            with self.assertRaises(ValueError):
                validate(d)
        d = config()
        d["weather"]["weights"]["Summer"] = [0,0,0]
        with self.assertRaises(ValueError):
            Calendar(d)

    def test_sync_explicit_only(self):
        with patch("environment.local_seconds",return_value=900) as now:
            w = fresh()
            now.assert_not_called()
            d = config()
            d["time"]["sync_with_real_clock"] = True
            self.assertEqual(Calendar(d).world_time,"00:15")
            configure(w,d)
            self.assertEqual(w.clock.world_time,"08:00")
            d["time"]["simulation_speed"] = 10
            with self.assertRaises(ValueError):
                Calendar(d)

    def test_legacy(self):
        w = World.demo(ResourceManager(make_map()),cycle=Cycle())
        w.update(300)
        data = snapshot(w)
        del data["calendar"]
        other = restore(data,w.events)
        self.assertEqual(other.clock.cycle.day_seconds,720)
        other.update(180)
        self.assertEqual(other.clock.world_time,"00:00")
        self.assertEqual(other.clock.day,2)

    def test_weather_farm(self):
        w = fresh()
        site = (3,14)
        w.interact("s","E1","forage",site)
        w.interact("p","E1","plant",site,item="Grain")
        w.clock.offset = 1200
        p = w.farm.plots[site]
        for sky in ("Sunny","Cloudy","Rainy"):
            data = edit_settings(w.clock)
            data["weather"].update(mode="manual",manual_condition=sky)
            configure(w,data)
            self.assertEqual((w.clock.tick,w.clock.weather,w.clock.period),(0,sky,"Night"))
            self.assertEqual(p.progress,0)
        w.update(5)
        self.assertEqual((p.progress,p.moisture),(5,5))
        self.assertEqual(resume(w).clock.weather,"Rainy")
        data["weather"]["manual_condition"] = "Sunny"
        configure(w,data)
        w.update(10)
        self.assertEqual((p.progress,p.moisture),(10,0))

    def test_rotation_weight_and_restore(self):
        d = config()
        d["time"]["world_day_real_seconds"] = 240
        d["seasons"]["season_duration_world_days"] = 1
        d["weather"]["weights"].update(Summer=[1,0,0],Monsoon=[0,0,1])
        w = fresh(d)
        w.update(159)
        self.assertEqual(w.clock.weather,"Sunny")
        w.update(1)
        self.assertEqual((w.clock.season,w.clock.weather),("Monsoon","Rainy"))
        self.assertTrue(any(ev.action=="season" for ev in w.events))
        other = resume(w)
        w.update(900)
        for _ in range(90):
            other.update(10)
        self.assertEqual(snapshot(w),snapshot(other))
        self.assertEqual(w.events,other.events)

    def test_rotation_disabled_and_seeded(self):
        d = config()
        d["seasons"].update(automatic_rotation=False,season_duration_world_days=1)
        d["time"].update(world_day_real_seconds=120,simulation_speed=120)
        a,b = fresh(d),fresh(d)
        a.update(3)
        for _ in range(180):
            b.update(1/60)
        self.assertEqual(a.events,b.events)
        self.assertEqual(a.clock.season,"Summer")
        self.assertEqual(a.clock.day,4)

    def test_panel_apply_cancel(self):
        import pygame as pg
        from environment_panel import EnvironmentPanel
        w = fresh()
        panel = EnvironmentPanel(w)
        click = lambda pos: pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=pos)
        panel.handle(click((878,270)))
        panel.handle(click((878,270)))
        self.assertEqual(panel.preview.weather,"Cloudy")
        self.assertEqual(w.clock.mode,"automatic")
        self.assertTrue(panel.handle(click((810,604))))
        self.assertEqual((w.clock.mode,w.clock.weather),("manual","Cloudy"))
        panel = EnvironmentPanel(w)
        panel.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_r))
        panel.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertEqual(w.clock.weather,"Cloudy")


@unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.name = "calendar-"+uuid4().hex

    def store(self):
        return Store(self.name,test=True,configured=True)

    def test_reconnect_pending_and_resume(self):
        with self.store() as s:
            d = config()
            d["weather"].update(mode="manual",manual_condition="Rainy")
            d["time"]["simulation_speed"]=10
            configure(s.world,d)
            s.world.interact("a","E1","collect",(2,15))
            s.world.update(1.5)
            s.db.close()
            s.save(True,recover=True)
            self.assertEqual(s.recoveries,1)
            with self.assertRaises(WriterBusy):
                with self.store():
                    pass
            expected = snapshot(s.world)
        with self.store() as s:
            self.assertEqual(snapshot(s.world),expected)
            self.assertEqual(s.world.interact("a","E1","collect",(2,15)).reason,"Duplicate request")
            self.assertEqual(s.last_log,1)

    def test_ambiguous_commit(self):
        from contextlib import contextmanager
        with self.store() as s:
            s.world.interact("a","E1","collect",(2,15))
            original = s.db.transaction
            @contextmanager
            def drop_ack():
                with original():
                    yield
                raise psycopg.OperationalError("lost acknowledgement")
            with patch.object(s.db,"transaction",drop_ack):
                s.save(True,recover=True)
            self.assertEqual(s.last_log,1)
            self.assertFalse(s.pending)
            self.assertEqual(s.db.execute("select count(*) from world_events where run_id=%s",
                                          (self.name,)).fetchone()[0],2)

    def test_retry_bound(self):
        with self.store() as s:
            s.world.debug_collect((2,15))
            s.db.close()
            with patch("database.connect",side_effect=psycopg.OperationalError("offline")) as attempt, patch("database.sleep") as delay:
                with self.assertRaises(psycopg.Error):
                    s.save(True,recover=True)
            self.assertEqual(attempt.call_count,3)
            self.assertEqual([c.args[0] for c in delay.call_args_list],[.25,.5,1])
            self.assertEqual(len(s.pending),1)
        with self.store() as s:
            self.assertEqual(s.last_log,0)

    def test_retention_disabled_and_active_writer(self):
        from maintenance import retain
        from database import connect, TEST
        with self.store() as s, connect(TEST) as db:
            s.save(True)
            with self.assertRaises(ValueError):
                retain(db,self.name,False)
            d = config()
            d["operations"]["retention_days"] = 30
            with patch("maintenance.config",return_value=d),self.assertRaises(RuntimeError):
                retain(db,self.name,False)
            self.assertEqual(s.last_log,1)

    def test_stale_checkpoint(self):
        with self.store() as s:
            s.db.close()
            with self.store() as other:
                other.world.update(5)
                other.save()
            with self.assertRaises(WriterBusy):
                s.save(recover=True)
        with self.store() as s:
            self.assertEqual(s.world.clock.tick,5)

    def test_shutdown_paused_and_delayed(self):
        from time import monotonic
        with self.store() as s:
            s.world.clock.pause()
            with Runtime(s) as rt:
                with rt.lock:
                    rt.previous = monotonic()-4.01
                    rt.deadline = rt.previous+1
                    rt._sync(monotonic())
            self.assertEqual(rt.monitor.missed,0)
            self.assertEqual((s.last_log,s.world.clock.tick),(4,0))
        with self.store() as s:
            self.assertFalse(s.world.clock.running)
            self.assertEqual(s.last_log,4)
