import unittest

from interactions import World
from navigation import find_path
from resources import ResourceManager
from terrain import make_map


class InteractionTests(unittest.TestCase):
    def setUp(self):
        self.resources = ResourceManager(make_map())
        self.world = World.demo(self.resources)
        self.act = self.world.interact
        self.a, self.b, self.c = self.world.entities.values()
        self.berry = (2,15)
        self.water = (12,10)

    def test_spawns(self):
        self.assertEqual(len({e.id for e in self.world.entities.values()}),3)
        self.assertEqual(len({e.position for e in self.world.entities.values()}),3)
        for entity in self.world.entities.values():
            self.assertTrue(self.resources.is_walkable(entity.position))
            self.assertIsNotNone(find_path(self.resources,self.a.position,entity.position))
        for invalid in [self.a.position, self.water, (-1,1), (29,19)]:
            with self.assertRaises(ValueError):
                World(self.resources,[self.a.position, invalid])

    def test_observe(self):
        view = self.world.observe("E1",1)
        self.assertEqual(view["position"],(3,15))
        self.assertEqual(view["resources"],(self.resources.at(self.berry),))
        self.assertEqual(view["entities"],{})
        self.assertEqual(self.world.nearby_entities("E1",5),{"E2":(5,12)})
        self.assertNotIn(self.water,self.world.walkable_neighbors("E3"))
        self.assertIn(self.berry,view["walkable"])
        with self.assertRaises(ValueError):
            self.world.observe("E1",-1)

    def test_duplicate_and_depletion(self):
        result = self.act("a","E1","collect",self.berry,amount=2)
        self.assertTrue(result.success)
        self.assertIsNone(result.reason)
        self.assertEqual(result.events[0],self.world.events[-1])
        self.assertEqual(result.changes["inventory"]["E1"]["Berry"],2)
        self.assertEqual(self.act("a","E1","collect",self.berry).reason,"Duplicate request")
        self.assertEqual(self.resources.at(self.berry).quantity,1)
        self.assertTrue(self.act("b","E1","collect",self.berry).success)
        self.assertFalse(self.act("c","E1","collect",self.berry).success)
        self.assertEqual(self.a.inventory["Berry"],3)
        self.assertEqual(self.resources.at(self.berry).quantity,0)

    def test_invalid_collection(self):
        for amount in [False,0,-1,4,1.2,None,"1"]:
            result = self.act("bad","E1","collect",self.berry,amount=amount)
            self.assertFalse(result.success)
            self.assertTrue(result.reason)
            self.assertEqual(result.changes,{})
            self.assertEqual(result.events[0].action,"rejected")
        for target in [self.water,None,(-1,1),(3,15)]:
            self.assertFalse(self.act("bad","E1","collect",target).success)
        self.assertFalse(self.a.inventory)
        self.assertEqual(self.resources.at(self.berry).quantity,3)

    def test_moving_and_same_tile_collection(self):
        self.a.movement.navigate(self.berry)
        self.world.update(.1)
        self.assertFalse(self.act("a","E1","collect",self.berry).success)
        self.world.update(.2)
        self.assertTrue(self.act("b","E1","collect",self.berry).success)

    def test_drinking(self):
        self.assertFalse(self.act("bad","E1","drink",self.berry).success)
        self.assertFalse(self.act("bad","E1","drink",self.water).success)
        self.assertFalse(self.act("bad","E3","drink",self.water,amount=-1).success)
        self.assertTrue(self.act("d","E3","drink",self.water,amount=20).success)
        self.assertFalse(self.act("e","E3","drink",self.water).success)
        self.assertEqual(self.c.drunk,20)
        self.assertFalse(self.c.inventory)
        self.assertEqual(self.resources.at(self.water).quantity,0)

    def test_transfer(self):
        self.act("a","E1","collect",self.berry,amount=2)
        self.assertFalse(self.act("b","E1","transfer","E2",item="Berry").success)
        self.a.movement.navigate((4,12))
        self.world.update(2)
        for target,item,n in [("E1","Berry",1),("E4","Berry",1),("E2","Log",1),
                              ("E2","Berry",3),("E2","Berry",-1),("E2","Berry",True)]:
            self.assertFalse(self.act("bad","E1","transfer",target,item=item,amount=n).success)
        self.assertTrue(self.act("t","E1","transfer","E2",item="Berry").success)
        self.assertFalse(self.act("t","E1","transfer","E2",item="Berry").success)
        self.assertEqual((self.a.inventory["Berry"],self.b.inventory["Berry"]),(1,1))

    def test_delivery(self):
        for recipient,text in [("E1","Hi"),("E4","Hi"),("E2"," "),("E2",None),("E2","a"*257)]:
            self.assertFalse(self.act("bad","E1","message",recipient,text=text).success)
        self.assertTrue(self.act("m","E1","message","E3",text="Hello").success)
        self.assertFalse(self.act("m","E1","message","E3",text="Hello").success)
        self.assertEqual(list(self.c.inbox),[("E1","Hello")])
        self.assertFalse(self.b.inbox)

    def test_unknown_commands(self):
        for key,actor,action in [("","E1","collect"),("a","E0","collect"),("b","E1","other")]:
            self.assertFalse(self.act(key,actor,action,self.berry).success)

    def test_debug_isolation(self):
        self.assertTrue(self.world.debug_collect(self.water).success)
        self.assertEqual(self.resources.at(self.water).quantity,19)
        self.assertTrue(all(not e.inventory for e in self.world.entities.values()))
        self.assertEqual(self.world.events[-1].action,"debug")

    def test_competing_routes_and_occupied_tiles(self):
        grid = ResourceManager([["Meadow"]*3])
        world = World(grid,[(0,0),(2,0)])
        a,b = (e.movement for e in world.entities.values())
        self.assertFalse(a.navigate((2,0)))
        self.assertTrue(a.step((1,0)))
        self.assertTrue(b.step((-1,0)))
        world.update(.125)
        self.assertEqual(a.location,(.5,0))
        self.assertEqual(b.location,(2,0))
        self.assertEqual(world.walkable_neighbors("E2"),())
        world.update(.125)
        self.assertFalse(b.step((-1,0)))
        self.assertFalse(a.step((1,0)))
        self.assertNotEqual(a.position,b.position)

    def test_shared_stock(self):
        world = World(ResourceManager([["Meadow","Berry bush","Meadow"]]),[(0,0),(2,0)])
        self.assertTrue(world.interact("a","E1","collect",(1,0),amount=3).success)
        self.assertFalse(world.interact("b","E2","collect",(1,0)).success)
        self.assertFalse(world.entities["E2"].inventory)
