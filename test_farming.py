import json
import os
import unittest
from uuid import uuid4

from farming import Farm, FarmRules
from interactions import World
from navigation import find_path
from recovery import snapshot, restore
from resources import ResourceManager

SITE = (2, 1)
BUSH = (0, 1)
RIVER = (1, 0)


def field(spawns=((1,1),), **options):
    kinds = {".":"Meadow", "~":"River", "b":"Berry bush", "#":"Rock"}
    return World(ResourceManager([[kinds[c] for c in row]
                                  for row in (".~..","b...","....","....")]),spawns,**options)


class FarmTests(unittest.TestCase):
    def setUp(self):
        self.w = field()
        self.e = self.w.entities["E1"]
        self.bag = self.e.inventory

    def act(self, action, pos=SITE, item="Grain", request=None, **kw):
        return self.w.interact(request or uuid4().hex,"E1",action,pos,item=item,**kw)

    def plant(self, crop="Grain"):
        self.assertTrue(self.act("forage", BUSH if crop == "Berry" else SITE).success)
        self.assertTrue(self.act("plant", item=crop).success)
        return self.w.farm.plots[SITE]

    def test_finite_seeds(self):
        self.assertFalse(self.w.farm.plots)
        self.assertFalse(self.act("plant").success)
        self.assertTrue(self.act("forage").success)
        self.assertFalse(self.act("forage").success)
        self.assertEqual(self.bag["Grain Seed"],1)
        for i in range(4):
            self.assertEqual(self.act("forage",BUSH).success,i < 3)
        self.assertEqual(self.w.resources.at(BUSH).quantity,0)
        self.assertEqual(self.bag["Berry Seed"],3)

    def test_site_and_quantity(self):
        self.act("forage")
        before = self.bag.copy()
        for p in (None, (-1,1), (1,1), (0,0), (1,3), [2,1], RIVER, BUSH):
            self.assertFalse(self.act("plant",p).success)
        for n in (True, 0, -1, 2):
            self.assertFalse(self.act("plant",amount=n).success)
        self.assertFalse(self.act("plant",item="Pear").success)
        self.assertEqual(self.bag,before)
        self.assertFalse(self.w.farm.plots)

    def test_survival_and_movement(self):
        self.act("forage")
        self.assertEqual(self.e.energy,98)
        self.e.energy = 1
        self.assertFalse(self.act("plant").success)
        self.act("rest")
        self.w.update(2)
        self.assertFalse(self.act("plant").success)
        self.act("rest")
        self.e.movement.navigate((1,2))
        self.assertFalse(self.act("plant").success)
        self.e.movement.stop("Stopped")
        self.e.health = 0
        self.assertFalse(self.act("plant").success)
        self.assertEqual(self.bag["Grain Seed"],1)

    def test_reservation_and_occupant(self):
        self.w = field(((1,1),(3,1)))
        self.act("forage")
        self.w.entities["E2"].movement.navigate(SITE)
        self.assertFalse(self.act("plant").success)
        self.w.update(1)
        self.assertFalse(self.act("plant").success)

    def test_navigation_and_construction(self):
        self.bag.update({"Campfire Kit":1})
        self.plant()
        self.assertFalse(self.act("build",item="Campfire").success)
        self.assertEqual(find_path(self.w.resources,(1,1),(3,1)),[SITE,(3,1)])
        self.w.clock.weather = "Rainy"
        self.w.update(24)
        self.assertTrue(self.act("harvest").success)
        self.assertTrue(self.act("build",item="Campfire").success)
        self.assertFalse(self.w.farm.plots)
        self.assertFalse(self.act("plant").success)

    def test_water_accounting_and_duplicate_requests(self):
        self.act("forage",request="s")
        self.act("forage",(1,2))
        self.act("plant",request="p")
        self.assertFalse(self.act("plant",(1,2),request="p").success)
        self.assertFalse(self.act("plant").success)
        self.assertEqual(self.bag["Grain Seed"],1)
        self.assertFalse(self.act("water").success)
        self.act("collect",RIVER,amount=3)
        self.assertEqual(self.w.resources.at(RIVER).quantity,17)
        self.assertTrue(self.act("water",request="w").success)
        self.assertFalse(self.act("water",request="w").success)
        self.assertTrue(self.act("water").success)
        self.assertFalse(self.act("water").success)
        self.assertEqual(self.bag["Water"],1)
        self.assertEqual(self.w.farm.plots[SITE].moisture,24)
        self.assertEqual(self.e.drunk,0)

    def test_stages_drought_pause_rain_and_harvest(self):
        p = self.plant()
        self.w.update(5)
        self.assertEqual(p.progress,0)
        self.act("collect",RIVER)
        self.act("water")
        self.w.update(8)
        self.assertEqual(self.w.observe("E1")["plots"][0]["stage"],"Sprouting")
        self.w.clock.pause()
        self.w.update(100)
        self.assertFalse(self.act("water").success)
        self.assertEqual((p.progress,p.moisture),(8,4))
        self.w.clock.run()
        self.w.update(10)
        self.assertEqual((p.progress,p.moisture),(12,0))
        self.w.clock.weather = "Rainy"
        self.w.update(4)
        self.assertEqual((p.progress,p.moisture),(16,4))
        self.assertEqual(p.stage(self.w.farm.rules),"Growing")
        self.assertFalse(self.act("harvest").success)
        self.w.update(12)
        self.assertEqual(p.stage(self.w.farm.rules),"Mature")
        self.assertEqual(sum(ev.action=="maturity" for ev in self.w.events),1)
        self.assertTrue(self.act("harvest",request="h").success)
        self.assertFalse(self.act("harvest",request="h").success)
        self.assertFalse(self.act("harvest").success)
        self.assertEqual((self.bag["Grain"],self.bag["Grain Seed"]),(4,2))
        self.assertEqual(p.stage(self.w.farm.rules),"Harvested")
        self.assertTrue(self.act("eat").success)
        self.assertEqual(self.bag["Grain"],3)
        self.assertTrue(self.act("plant").success)
        self.assertEqual(self.w.farm.plots[SITE].progress,0)

    def test_berry_configuration_and_observation(self):
        self.w = field(farm=Farm(FarmRules(berry_ticks=6,berry_yield=5)))
        p = self.plant("Berry")
        self.assertEqual(self.w.observe("E1",0)["plots"],[])
        self.w.observe("E1")["plots"][0]["progress"] = 9
        self.assertEqual(p.progress,0)
        self.w.clock.weather = "Rainy"
        self.w.update(6)
        self.assertTrue(self.act("harvest").success)
        self.assertEqual(self.w.entities["E1"].inventory["Berry"],5)
        with self.assertRaises(ValueError):
            FarmRules(capacity=0)

    def test_tick_determinism_and_legacy(self):
        data = snapshot(self.w)
        del data["farm"],data["rules"]["grain"]
        old = restore(data,self.w.events)
        self.assertFalse(old.farm.plots)
        self.plant()
        self.w.clock.weather = "Rainy"
        self.w.update(3.5)
        other = restore(json.loads(json.dumps(snapshot(self.w))),self.w.events)
        self.w.update(22)
        for _ in range(22*16):
            other.update(1/16)
        self.assertEqual(snapshot(self.w),snapshot(other))
        self.assertEqual(self.w.events,other.events)

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
    def test_postgres_restart(self):
        from database import Store
        key = "farm-"+uuid4().hex
        with Store(key,test=True) as s:
            w = s.world
            for req,act,p in [("s","forage",(10,10)),("s2","forage",(11,9)),
                              ("p","plant",(10,10)),("c","collect",(12,10)),
                              ("w","water",(10,10))]:
                self.assertTrue(w.interact(req,"E3",act,p,item="Grain").success)
            w.update(5)
            s.save(True)
            expected = snapshot(w)
        with Store(key,test=True) as s:
            w = s.world
            self.assertEqual(snapshot(w),expected)
            self.assertEqual(w.interact("w","E3","water",(10,10)).reason,"Duplicate request")
            self.assertFalse(w.interact("more","E3","forage",(11,9)).success)
            w.clock.weather = "Rainy"
            w.update(19)
            self.assertTrue(w.interact("h","E3","harvest",(10,10)).success)
            s.save(True)
        with Store(key,test=True) as s:
            self.assertEqual(s.world.entities["E3"].inventory["Grain Seed"],3)
            self.assertTrue(s.world.farm.plots[10,10].harvested)
            self.assertEqual(s.db.execute("SELECT count(*) FROM world_events WHERE run_id=%s "
                                         "AND action IN ('plant','water','maturity','harvest')",
                                         (key,)).fetchone()[0],4)
