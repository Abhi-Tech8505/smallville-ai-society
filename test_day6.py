import os
import unittest
from unittest.mock import patch

from interactions import World
from resources import ResourceManager, REGEN_SECONDS
from simulation import Cycle
from terrain import make_map


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.world = World.demo(ResourceManager(make_map()))
        self.clock = self.world.clock
        self.water = (12,10)

    def test_tick_accumulation_and_catchup(self):
        self.assertEqual((self.clock.day, self.clock.world_time), (1,"08:00"))
        for _ in range(59):
            self.world.update(1/60)
        self.assertEqual(self.clock.tick, 0)
        self.world.update(1/60)
        self.assertEqual(self.clock.tick, 1)
        self.world.update(9.5)
        self.assertEqual(self.clock.elapsed_seconds, 10.5)
        self.assertEqual(self.clock.world_time, "08:20")
        for invalid in (-1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                self.world.update(invalid)

    def test_frame_partition_independence(self):
        def replay(chunks):
            world = World.demo(ResourceManager(make_map()), cycle=Cycle(weather_seconds=2))
            world.debug_collect(self.water)
            world.entities["E1"].movement.navigate((17,2))
            for seconds in chunks:
                world.update(seconds)
            return (world.clock.tick, world.clock.weather, list(world.events),
                    world.entities["E1"].movement.location, world.resources.at(self.water))
        expected = replay([12])
        for fps in (30, 60, 144):
            self.assertEqual(replay([1/fps]*(fps*12)), expected)

    def test_pause_mid_step(self):
        self.world.debug_collect(self.water)
        self.world.update(9)
        motion = self.world.entities["E1"].movement
        motion.step((1,0))
        self.world.update(.125)
        self.clock.pause()
        state = (self.clock.elapsed_seconds, self.clock.daylight, motion.location,
                 self.world.resources.at(self.water), list(self.world.events))
        self.world.update(720)
        self.assertFalse(self.world.debug_collect(self.water).success)
        self.assertFalse(self.world.interact("d","E3","drink",self.water).success)
        self.assertEqual(state, (self.clock.elapsed_seconds, self.clock.daylight, motion.location,
                                 self.world.resources.at(self.water), list(self.world.events)))
        self.clock.run()
        self.world.update(.875)
        self.assertEqual(self.clock.tick, 10)
        self.assertEqual(motion.position, (4,15))
        self.assertEqual(self.world.resources.at(self.water).quantity,20)

    def test_all_regeneration_intervals(self):
        for kind, interval in REGEN_SECONDS.items():
            with self.subTest(kind=kind):
                resources = ResourceManager([[kind]])
                world = World(resources, spawns=())
                pos = (0,0)
                capacity = resources.at(pos).quantity
                resources.collect(pos,capacity)
                world.update((interval or 720)-1)
                self.assertEqual(resources.at(pos).quantity,0)
                world.update(1)
                self.assertEqual(resources.at(pos).quantity, int(interval is not None))
                if interval:
                    event = world.events[-1]
                    self.assertEqual((event.action,event.tick),("regeneration",interval))
                    # Check each interval before the 80-event display history rolls over.
                    for unit in range(2,capacity+3):
                        previous = world.events[-1].number
                        world.update(interval)
                        self.assertEqual(resources.at(pos).quantity,min(unit,capacity))
                        ticks = [e.tick for e in world.events
                                 if e.number > previous and e.action=="regeneration"]
                        self.assertEqual(ticks,[interval*unit] if unit <= capacity else [])

    def test_repeated_collection_and_timer_reset(self):
        resources = ResourceManager([["River"]], intervals={"River":3})
        world = World(resources, spawns=())
        world.debug_collect((0,0))
        world.update(2)
        world.debug_collect((0,0))
        world.update(1)
        self.assertEqual(resources.at((0,0)).quantity,19)
        world.update(10)
        world.debug_collect((0,0))
        world.update(2)
        self.assertEqual(resources.at((0,0)).quantity,19)
        world.update(1)
        self.assertEqual(resources.at((0,0)).quantity,20)

    def test_transitions_and_timestamps(self):
        self.world.update(300)
        self.assertFalse(self.clock.is_day)
        self.assertEqual(self.clock.daylight,.5)
        self.world.update(180)
        self.assertEqual((self.clock.day,self.clock.world_time),(2,"00:00"))
        self.assertEqual(self.clock.daylight,0)
        self.world.update(180)
        self.assertTrue(self.clock.is_day)
        transitions = [(e.tick,e.day,e.world_time,e.text) for e in self.world.events
                       if e.action in ("day","light")]
        self.assertEqual(transitions,[(300,1,"18:00","Sunset"),(480,2,"00:00","Day 2 begins"),
                                      (660,2,"06:00","Sunrise")])

    def test_custom_cycle_and_smooth_twilight(self):
        world = World.demo(ResourceManager(make_map()), cycle=Cycle(day_seconds=240,
                      start_hour=6,sunrise=7,sunset=17,twilight_hours=2))
        levels = [world.clock.daylight]
        for _ in range(40):
            world.update(.5)
            levels.append(world.clock.daylight)
        self.assertEqual(levels, sorted(set(levels)))
        self.assertEqual((levels[0], levels[20], levels[-1]), (0,.5,1))
        for invalid in (dict(day_seconds=0), dict(weather_seconds=-1),
                        dict(sunrise=19), dict(twilight_hours=20)):
            with self.assertRaises(ValueError):
                Cycle(**invalid)

    def test_seeded_weather(self):
        def history(seed):
            world = World.demo(ResourceManager(make_map()),cycle=Cycle(seed=seed,weather_seconds=5))
            world.update(60)
            return [(e.tick,e.text) for e in world.events if e.action=="weather"]
        events = history(41)
        self.assertEqual(events,history(41))
        self.assertNotEqual(events,history(7))
        self.assertEqual([t for t,_ in events],list(range(5,61,5)))
        self.assertEqual({w for _,w in events},{"Clear","Cloudy","Rainy"})

    def test_header_controls(self):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        import pygame as pg
        import main
        def click(x,y):
            return pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=(x,y))
        frames = [[click(1200,24),click(80,544),pg.event.Event(pg.KEYDOWN,key=pg.K_RIGHT)],
                  [click(1100,24)],[pg.event.Event(pg.QUIT)]]
        states = []
        draw = main.Panel.draw
        def inspect(panel,*args):
            draw(panel,*args)
            states.append((panel.world.clock.running,panel.resources.at((2,15)).quantity,
                           bool(panel.world.entities["E1"].movement.path)))
        with patch.object(pg.event,"get",side_effect=frames), patch.object(main.Panel,"draw",inspect):
            main.main(population="demo")
        self.assertEqual(states,[(False,3,False),(True,3,False)])
