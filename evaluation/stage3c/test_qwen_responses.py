"""Exercise the real Qwen parser and controller with deliberately malformed fixtures."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agents/shivmurti"))
from starsh_ai.inference import DecisionModel
from world_worker import choose, options
from controllers import Controller
from registry import new_world


def view():
    return dict(legal=[dict(action="move", target=[1, 0]), dict(action="wait")],
                position=[0, 0], inventory={}, needs={}, resting=False, peers=[], events=[])


def model(*outputs):
    client = Mock()
    client.chat.side_effect = [SimpleNamespace(message=SimpleNamespace(content=text)) for text in outputs]
    with patch("starsh_ai.inference.Client", return_value=client):
        return DecisionModel("http://127.0.0.1:11434", "qwen2.5:1.5b"), client


class MalformedResponses(unittest.TestCase):
    def test_empty_truncated_and_nonjson_responses_fail_after_one_retry(self):
        for raw in ("", '{"choice":', "Here is the action"):
            with self.subTest(raw=raw):
                qwen, client = model(raw, raw)
                with self.assertRaises(json.JSONDecodeError):
                    choose(qwen, view(), ["Explore"], [], {})
                self.assertEqual(client.chat.call_count, 2)
                self.assertNotIn("Previous answer invalid.", client.chat.call_args_list[0].kwargs["messages"][0]["content"])
                self.assertIn("Previous answer invalid.", client.chat.call_args_list[1].kwargs["messages"][0]["content"])
                self.assertEqual(client.chat.call_args_list[0].kwargs["format"], client.chat.call_args_list[1].kwargs["format"])

    def test_wrong_json_shape_is_rejected_even_when_json_parses(self):
        valid = next(iter(options(view())))
        for raw, error in (("[]", ValueError), ('{"choice":[]}', ValueError),
                           ('{"choice":"invented"}', KeyError),
                           (json.dumps({"choice": valid, "extra": 1}), ValueError)):
            with self.subTest(raw=raw):
                qwen, client = model(raw, raw)
                with self.assertRaises(error):
                    choose(qwen, view(), ["Explore"], [], {})
                self.assertEqual(client.chat.call_count, 2)

    def test_successful_retry_returns_model_choice_and_only_that_choice(self):
        v = view()
        label = next(iter(options(v)))
        qwen, client = model('{"choice":', json.dumps({"choice": label}))
        command, _ = choose(qwen, v, ["Explore"], [], {})
        self.assertEqual(command, options(v)[label])
        self.assertEqual(client.chat.call_count, 2)

    @patch("controllers.Pipe")
    def test_worker_error_starts_fresh_request_without_replay(self, pipe):
        world = new_world("duo")
        agent = world.agents["agent_1"]
        controller = Controller(agent)
        first, replacement = Mock(), Mock()
        pipe.side_effect = [first, replacement]
        controller.pump(world, 10)
        failed = controller.pending["request_id"]
        start_position = world.entities[agent.entity].position
        first.incoming.get_nowait.return_value = {"error": "JSONDecodeError: worker failed"}
        controller.pump(world, 11)
        self.assertEqual(agent.status, "Offline")
        first.close.assert_called_once_with(abort=True)
        self.assertFalse(agent.outbox)
        self.assertNotIn(failed, world._completed)
        self.assertEqual(world.entities[agent.entity].position, start_position)
        controller.pump(world, 20.9)
        self.assertEqual(pipe.call_count, 1)
        controller.pump(world, 21)
        obs = controller.pending
        self.assertNotEqual(obs["request_id"], failed)
        command = dict(action="wait", **{k:obs[k] for k in ("agent_id","request_id","observation_id")})
        replacement.incoming.get_nowait.return_value = {"command": command}
        controller.pump(world, 22)
        replacement.incoming.get_nowait.return_value = {"count": 1, "request_id": obs["request_id"]}
        controller.pump(world, 23)
        self.assertEqual(world._completed, {obs["request_id"]})
        self.assertFalse(agent.outbox)
        self.assertEqual(agent.status, "Online")
