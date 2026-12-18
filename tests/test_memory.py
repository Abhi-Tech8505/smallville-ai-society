from database import AGENT_ID
from memory import MemoryService
from reflection import make_private_conversation_memory, reflect_on_outcome, summarize_outcomes
from agent import AgentState


def fake_embedding(texts):
    return [[0.0] * 384 for _ in texts]


def test_turn_memories_contain_observation_decision_outcome_and_are_scoped(monkeypatch):
    monkeypatch.setattr("memory.embed_texts", fake_embedding)
    service = MemoryService(database=None)

    memories = service.create_turn_memories(
        observation="Thirst is high.",
        decision={"action": "drink", "target": "tile: 3,2", "reason": "Water is nearby."},
        outcome="Drank water; thirst decreased.",
    )

    assert [memory.memory_type for memory in memories] == [
        "observation",
        "decision",
        "outcome",
    ]
    assert all(memory.agent_id == AGENT_ID for memory in memories)
    assert all(len(memory.embedding) == 384 for memory in memories)


def test_failure_updates_plan_and_private_conversation_is_agent_scoped(monkeypatch):
    monkeypatch.setattr("reflection.embed_texts", fake_embedding)
    state = AgentState()
    reflect_on_outcome(state, "drink", "Drink failed: no water here.")
    assert "failed" in state.plan
    assert "Reassess the world before acting" in state.goals

    memory = make_private_conversation_memory("share", "Water is at tile 3,2.")
    assert memory is not None
    assert memory.agent_id == AGENT_ID
    assert make_private_conversation_memory("rest", "") is None


def test_summarizes_recent_outcomes():
    assert summarize_outcomes(["one", "two"]) == "Recent outcomes: one | two"
