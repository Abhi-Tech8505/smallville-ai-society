import unittest
from dataclasses import replace

import pygame as pg

from rendering import render_map
from resources import ResourceManager
from terrain import make_map


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.grid = make_map()
        self.manager = ResourceManager(self.grid)
        self.positions = {(x,y): kind for y,row in enumerate(self.grid)
                          for x,kind in enumerate(row)}
        self.examples = {kind: pos for pos,kind in self.positions.items()}
        self.tree = self.examples["Fruit tree"]

    def test_map_and_ids(self):
        items = {"Fruit tree":"Apple", "Berry bush":"Berry", "Woodland":"Log",
                 "River":"Water", "Rock":"Stone"}
        ids = set()
        other = ResourceManager(self.grid)
        for pos, kind in self.positions.items():
            resource = self.manager.at(pos)
            if kind == "Meadow":
                self.assertIsNone(resource)
                continue
            self.assertEqual(resource.position, pos)
            self.assertEqual(resource.item_name, items[kind])
            self.assertEqual(resource.quantity, resource.max_quantity)
            self.assertNotIn(resource.id, ids)
            self.assertEqual(resource.id, other.at(pos).id)
            ids.add(resource.id)
        self.assertEqual(len(ids), 140)

    def test_walkability(self):
        for pos, kind in self.positions.items():
            self.assertEqual(self.manager.is_walkable(pos), kind in ("Meadow","Berry bush"))
        self.assertFalse(self.manager.is_walkable((-1,0)))

    def test_collection_is_local(self):
        before = self.manager.at(self.tree)
        updated = self.manager.collect(self.tree, 2)
        self.assertEqual(updated.quantity, before.quantity - 2)
        self.assertEqual(self.manager.at(self.tree), updated)
        self.assertFalse(self.manager.depleted_positions())
        for pos,kind in self.positions.items():
            if kind == "Fruit tree" and pos != self.tree:
                self.assertEqual(self.manager.at(pos).quantity, before.quantity)

    def test_invalid_requests_are_atomic(self):
        original = self.manager.at(self.tree)
        for amount in (0,-1,1.5,True,"2",None,original.quantity+1):
            with self.assertRaises(ValueError):
                self.manager.collect(self.tree,amount)
        for pos in (None,[],(-1,0),(30,20),(False,0),(1.0,0),self.examples["Meadow"]):
            with self.assertRaises(ValueError):
                self.manager.collect(pos)
        self.assertEqual(original,self.manager.at(self.tree))

    def test_quantity_bounds(self):
        resource = self.manager.at(self.tree)
        for quantity in (-1,resource.max_quantity+1,False,1.0):
            with self.assertRaises(ValueError):
                replace(resource,quantity=quantity)
        with self.assertRaises(ValueError):
            replace(resource,max_quantity=0)

    def test_depletion_and_rendering(self):
        base = render_map(self.grid,False)
        for kind,pos in self.examples.items():
            if kind == "Meadow":
                continue
            resource = self.manager.at(pos)
            updated = self.manager.collect(pos,resource.quantity)
            self.assertTrue(updated.depleted)
            self.assertEqual(self.manager.is_walkable(pos),resource.walkable)
            with self.assertRaises(ValueError):
                self.manager.collect(pos)
            self.assertEqual(self.manager.at(pos).quantity,0)
        empty = self.manager.depleted_positions()
        self.assertEqual(len(empty),5)
        changed = render_map(self.grid,False,empty)
        for x,y in empty:
            point = (x*32+16,y*32+16)
            self.assertNotEqual(changed.get_at(point),base.get_at(point))
        self.assertEqual(pg.image.tobytes(base,"RGB"),
                         pg.image.tobytes(render_map(self.grid,False),"RGB"))
