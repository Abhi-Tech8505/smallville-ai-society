"""Run Agent 1 against an injected external world factory."""
import argparse
import importlib
import json
from pathlib import Path
try:
    from ..agent import create_agent
except ImportError:
    from agent import create_agent
from .continuous import ContinuousSimulation

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--world-factory", required=True, help="importable module:function returning a WorldInterface")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--heartbeats", type=int)
    parser.add_argument("--log", type=Path, default=Path("logs/agent_1_heartbeats.jsonl"))
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    module_name, function_name = args.world_factory.split(":", 1)
    world = getattr(importlib.import_module(module_name), function_name)()
    if not callable(getattr(world, "observe", None)) or not callable(getattr(world, "apply", None)):
        parser.error("World must implement observe(agent_id) and apply(decision)")
    runner = create_agent(world)
    try:
        result = ContinuousSimulation(runner, args.log).run(args.seconds, args.heartbeats)
        print(json.dumps(result))
    finally:
        runner.close()

if __name__ == "__main__":
    main()
