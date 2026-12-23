"""CLI for the memory comparison experiment and heartbeat simulation."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import time
from typing import Any

from agent import AgentState
from database import Database
from inference import choose as decide
from memory import MemoryService
from mock_world import MockWorld
from prompts import build_prompt, mock_choices
from reflection import make_private_conversation_memory, reflect_on_outcome
from retrieval import MemoryRetriever
from validation import validate_starting_state


logger = logging.getLogger("agent_2")


def _needs(state: AgentState) -> dict[str, int]:
    return {
        "hunger": state.hunger,
        "thirst": state.thirst,
        "energy": state.energy,
        "health": state.health,
    }


def _format_experiment_details(label: str, decision: dict[str, str | int]) -> str:
    details = f"  {label:<10} reason: {decision['reason']}"
    if decision["message"]:
        details += f" | message: {decision['message']!r}"
    return details


def _observation(world: MockWorld, state: AgentState) -> str:
    return (
        f"Position {state.position}; needs {_needs(state)}; "
        f"visible tiles {world.visible_tiles(state.position)}"
    )


def run_experiment(database: Database) -> None:
    database.initialize()
    state = AgentState()
    validate_starting_state(state)
    memory_service = MemoryService(database)
    retriever = MemoryRetriever(database)

    found_water = memory_service.create_memory(
        "observation",
        "Agent_2 found drinkable water at tile: 3,2 beside the rocks at tile: 2,2.",
        0.95,
    )
    saved_ids = memory_service.save_turn(state.to_dict(), [found_water])
    logger.info("Recorded experiment water memory with ID %s.", saved_ids[0])

    high_thirst_state = AgentState(thirst=95)
    observation = (
        "High thirst: 95/100. Choose a target where the agent can relieve thirst. "
        f"Current position: {high_thirst_state.position}."
    )
    memories = retriever.retrieve(observation)
    visible = MockWorld().visible_tiles(high_thirst_state.position)

    memory_on_prompt = build_prompt(
        visible_tiles=visible,
        needs=_needs(high_thirst_state),
        memories=memories,
        position=high_thirst_state.position,
    )
    memory_off_prompt = build_prompt(
        visible_tiles=visible,
        needs=_needs(high_thirst_state),
        memories=(),
        position=high_thirst_state.position,
    )
    memory_on = decide(mock_choices(MockWorld(), high_thirst_state, memory_on_prompt))
    memory_off = decide(mock_choices(MockWorld(), high_thirst_state, memory_off_prompt))

    print("Memory ON vs. Memory OFF")
    print(f"{'Condition':<14} {'Action':<10} {'Chosen target':<20} {'Memory IDs'}")
    print(
        f"{'Memory ON':<14} {memory_on['action']:<10} {memory_on['target']:<20} "
        f"{[memory.id for memory in memories]}"
    )
    print(f"{'Memory OFF':<14} {memory_off['action']:<10} {memory_off['target']:<20} []")
    print(_format_experiment_details("Memory ON", memory_on))
    print(_format_experiment_details("Memory OFF", memory_off))


def run_heartbeat(database: Database, duration_s: int, log_path: Path) -> None:
    if duration_s < 1:
        raise ValueError("Heartbeat duration must be at least one second.")
    database.initialize()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    world = MockWorld()
    state = AgentState()
    validate_starting_state(state)
    memory_service = MemoryService(database)
    retriever = MemoryRetriever(database)
    messages: list[str] = []

    with log_path.open("a", encoding="utf-8") as log_file:
        for snapshot in range(duration_s):
            started = time.perf_counter()
            timestamp = datetime.now(timezone.utc).isoformat()
            observation = _observation(world, state)
            memories = retriever.retrieve(observation)
            prompt = build_prompt(
                visible_tiles=world.visible_tiles(state.position),
                needs=_needs(state),
                messages=messages,
                memories=memories,
                position=state.position,
                goals=state.goals,
                plan=state.plan,
            )
            decision = decide(mock_choices(world, state, prompt))
            action_result = world.apply_action(state, decision)
            state.history.append(
                {
                    "timestamp": timestamp,
                    "action": decision,
                    "outcome": action_result.outcome,
                }
            )
            reflect_on_outcome(state, str(decision["action"]), action_result.outcome)
            conversation_memory = make_private_conversation_memory(
                str(decision["action"]), str(decision["message"])
            )
            drafts = memory_service.create_turn_memories(
                observation=observation,
                decision=decision,
                outcome=action_result.outcome,
            )
            if conversation_memory is not None:
                drafts.append(conversation_memory)
            memory_service.save_turn(state.to_dict(), drafts)
            elapsed = time.perf_counter() - started

            entry = {
                "timestamp": timestamp,
                "snapshot": snapshot + 1,
                "retrieved_memory_ids": [memory.id for memory in memories],
                "context_length": len(prompt),
                "response_time_s": round(elapsed, 6),
            }
            log_file.write(json.dumps(entry, ensure_ascii=True) + "\n")
            log_file.flush()
            message = (
                f"\n  Message: {decision['message']}"
                if decision["message"]
                else ""
            )
            print(
                f"Snapshot {snapshot + 1}/{duration_s}\n"
                f"  Decision: {decision['action']} -> {decision['target']}\n"
                f"  Reason: {decision['reason']}{message}\n"
                f"  Outcome: {action_result.outcome}\n"
                f"  State: position={state.position}, needs={_needs(state)}\n"
                f"  Retrieved memory IDs: {[memory.id for memory in memories]}\n"
                f"  Response time: {elapsed:.2f}s"
            )
            if snapshot + 1 < duration_s:
                time.sleep(max(0.0, 1.0 - (time.perf_counter() - started)))

    print(f"Heartbeat complete: {duration_s} snapshots written to {log_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the agent_2 memory experiments.")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--experiment", action="store_true", help="Compare decisions with memory on/off.")
    modes.add_argument("--heartbeat", action="store_true", help="Run periodic one-second snapshots.")
    parser.add_argument(
        "--duration",
        type=int,
        default=3600,
        help="Heartbeat duration in one-second snapshots (default: 3600).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("logs") / "heartbeat.jsonl",
        help="JSONL output path for heartbeat snapshots.",
    )
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args()
    database = Database()
    if args.experiment:
        run_experiment(database)
    else:
        run_heartbeat(database, args.duration, args.log_file)


if __name__ == "__main__":
    main()
