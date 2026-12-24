"""Focused preference and diagnostic regressions with isolated fixtures."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "agents/shivmurti"), str(ROOT / "agents/indarjeet"), str(ROOT / "agents")]
from decision_quality import route_context, destination_visits
from starsh_ai.decision_trace import DecisionTrace
from starsh_ai.inference import DecisionModel
from world_worker import choose, options
from survival_context import decide, FOOD


class ContextTests(unittest.TestCase):
    def test_trace_retains_retry_and_structure_without_private_text(self):
        tracer = DecisionTrace(ROOT / ".pg-test")
        self.addCleanup(tracer.path.unlink, missing_ok=True)
        client = Mock()
        client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content='{"choice": "password=hunter2",'), done_reason="length"),
            SimpleNamespace(message=SimpleNamespace(content='{"choice":"Explore - move  [1, 0] #0"}'), done_reason="stop"),
        ]
        model = DecisionModel("http://127.0.0.1:11434", "qwen2.5:1.5b", trace=tracer)
        model.client = client
        command = dict(action="move",target=[1,0])
        view = dict(request_id="test-request", legal=[command], position=[0,0],
                    needs={}, inventory={}, resting=False, peers=[], events=["private inbox"])
        selected, _ = choose(model, view, ["Explore"], [dict(text="password=private memory")],
                             {"reason": "private outcome"})
        log = tracer.path.read_text(encoding="utf8")
        rows = [json.loads(row) for row in log.splitlines()]
        self.assertEqual(selected, command)
        self.assertEqual([r["kind"] for r in rows], ["response","invalid","response","selection"])
        self.assertEqual(rows[0]["parse_error"], "JSONDecodeError")
        self.assertEqual(rows[0]["stop_reason"], "length")
        self.assertEqual(rows[1]["next_step"], "retry")
        self.assertEqual(rows[3]["attempt"], 2)
        self.assertTrue(all(r["request_id"]=="test-request" for r in rows))
        for private in ("hunter2","private memory","private inbox","private outcome"):
            self.assertNotIn(private, log)

    def test_low_benefit_meal_still_offered(self):
        meal = dict(action="eat",item="Apple")
        move = dict(action="move",target=[1,0])
        view = dict(legal=[meal,move],position=[0,0],needs={"hunger":1},inventory={"Apple":1},
                    resting=False,peers=[],events=[])
        model=Mock(trace=None)
        model.decide.return_value={"choice":"Explore - move  [1, 0] #1"}
        self.assertEqual(choose(model,view,["Explore"],[],{})[0], move)
        sent=model.decide.call_args
        self.assertIn("current relief 1/20",sent.args[0])
        self.assertTrue(any("eat Apple" in key for key in sent.kwargs["schema"]["properties"]["choice"]["enum"]))

    def test_multi_step_routes_and_resource_exemption(self):
        for period in (8,12):
            cycle=[(n,0) for n in range(period)]
            tiles, detected=route_context(cycle*2,cycle[-1])
            self.assertEqual(detected,period)
            self.assertEqual(destination_visits(dict(action="move",target=[0,0]),tiles),2)
            self.assertEqual(destination_visits(dict(action="move",target=[0,0],item="Water"),tiles),0)
        self.assertIsNone(route_context([(0,0),(1,0),(2,0)],(2,0))[1])

    def test_revisit_label_does_not_prevent_leaving_a_dead_end(self):
        revisited=dict(action="move",target=[0,0])
        meal=dict(action="eat",item="Apple")
        v=dict(legal=[revisited,meal],inventory={"Apple":1},needs={"hunger":1},
               position=[1,0],recent=[[0,0],[1,0]],resting=False)
        self.assertTrue(any(label.startswith("Revisit") for label in options(v)))
        self.assertIn(revisited, options(v).values())
        self.assertIn(meal, options(v).values())

    def test_resource_return_keeps_its_purpose(self):
        water=dict(action="move",target=[0,0],item="Water")
        fresh=dict(action="move",target=[2,0])
        v=dict(legal=[water,fresh],inventory={},needs={"thirst":70},
               position=[1,0],recent=[[0,0],[1,0]],resting=False)
        key=next(k for k, action in options(v).items() if action==water)
        self.assertTrue(key.startswith("Thirst -"))

    def test_llama_moderate_food_order_keeps_alternatives(self):
        client=Mock()
        meal=dict(action="eat",item="Apple")
        move=dict(action="move",target=[1,0])
        obs=dict(legal=[move,meal], inventory={"Apple":1},position=[0,0],known=[],visible={},messages=[],
                 previous={},resting=False)
        client.chat.return_value={"message":{"content":json.dumps(
            {"choice":"Hunger relief 20 points - eat Apple (held 1; hunger 65->45) #0"})}}
        command,_=decide(client,"llama3.2:1b",obs,dict(hunger=65),FOOD,[],"")
        self.assertEqual(command["action"],"eat")
        options=client.chat.call_args.kwargs["format"]["properties"]["choice"]["enum"]
        self.assertTrue(any(s.startswith("Explore") for s in options))
