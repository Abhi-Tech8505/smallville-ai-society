from database import MemoryDraft, MemoryRecord
import runner


class FakeDatabase:
    def initialize(self):
        return None


class FakeMemoryService:
    def __init__(self, database):
        self.database = database

    def create_memory(self, memory_type, text, importance):
        return MemoryDraft(
            memory_type=memory_type,
            text=text,
            importance=importance,
            embedding=[0.0] * 384,
        )

    def create_turn_memories(self, *, observation, decision, outcome):
        return [
            MemoryDraft(
                memory_type="observation",
                text=observation,
                importance=0.55,
                embedding=[0.0] * 384,
            )
        ]

    def save_turn(self, state, drafts):
        return [1]


class FakeRetriever:
    def __init__(self, database):
        self.database = database

    def retrieve(self, query, limit=3):
        return [
            MemoryRecord(
                id=1,
                agent_id="agent_2",
                memory_type="observation",
                created_at=None,
                text="Agent_2 found drinkable water at tile: 3,2.",
                importance=0.95,
            )
        ]


def test_heartbeat_prints_decision_message_reason_and_outcome(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(runner, "MemoryService", FakeMemoryService)
    monkeypatch.setattr(runner, "MemoryRetriever", FakeRetriever)
    monkeypatch.setattr(
        runner,
        "make_private_conversation_memory",
        lambda action, message: None,
    )
    monkeypatch.setattr(
        runner,
        "decide",
        lambda prompt: {
            "action": "talk",
            "target": "current position",
            "duration_s": 2,
            "message": "Hello, looking for water.",
            "reason": "Share current search plan.",
        },
    )

    log_path = tmp_path / "heartbeat.jsonl"
    runner.run_heartbeat(FakeDatabase(), duration_s=1, log_path=log_path)

    output = capsys.readouterr().out
    assert "Snapshot 1/1" in output
    assert "Decision: talk -> current position" in output
    assert "Reason: Share current search plan." in output
    assert "Message: Hello, looking for water." in output
    assert "Outcome: Talk action recorded." in output
    assert "State: position=(0, 0)" in output
    assert "Retrieved memory IDs: [1]" in output
    assert log_path.exists()


def test_experiment_prints_reason_and_message_details(monkeypatch, capsys):
    monkeypatch.setattr(runner, "MemoryService", FakeMemoryService)
    monkeypatch.setattr(runner, "MemoryRetriever", FakeRetriever)
    decisions = iter(
        [
            {
                "action": "move",
                "target": "tile: 1,0",
                "duration_s": 1,
                "message": "",
                "reason": "Move toward remembered water.",
            },
            {
                "action": "talk",
                "target": "current position",
                "duration_s": 1,
                "message": "Where is water?",
                "reason": "Ask around when memory is off.",
            },
        ]
    )
    monkeypatch.setattr(runner, "decide", lambda prompt: next(decisions))

    runner.run_experiment(FakeDatabase())

    output = capsys.readouterr().out
    assert "Memory ON vs. Memory OFF" in output
    assert "Memory ON  reason: Move toward remembered water." in output
    assert "Memory OFF reason: Ask around when memory is off. | message: 'Where is water?'" in output
