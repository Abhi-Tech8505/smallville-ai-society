"""Run deterministic scripted scenarios and write evidence, never model claims."""
import json
from pathlib import Path
from decision_engine import decide
from validation import validate
from evaluation.scenarios import EVALUATION, TRAINING
from evaluation.metrics import report
from evaluation.trajectory_export import export

class ScriptedModel:
    def __init__(self, responses):
        self.responses = iter(responses)
    def decide(self, prompt):
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response

def run_one(scenario):
    responses = [scenario.proposed, scenario.retry if scenario.retry is not None else scenario.proposed]
    diagnostics = {}
    decision, memories, retrieval_ms = decide(scenario.observation, None, None,
                                                ScriptedModel(responses), use_memory=False,
                                                diagnostics=diagnostics)
    outcome = {"action": decision["action"], "success": scenario.success,
               "reason": "scripted outcome"}
    return {"observation": scenario.observation, "relevant_memories": memories,
            "proposed_decision": (str(scenario.proposed) if isinstance(scenario.proposed, Exception) else scenario.proposed),
            "validation_feedback": diagnostics, "final_decision": decision,
            "action_outcome": outcome, "outcome_score": 1 if scenario.success else 0,
            "model_tag": "scripted-model", "scenario_id": scenario.id,
            "first_json_valid": diagnostics.get("first_json_valid", False),
            "first_action_valid": diagnostics.get("first_action_valid", False),
            "final_action_valid": validate(decision, scenario.observation) == decision,
            "feasible": validate(decision, scenario.observation) == decision,
            "success": scenario.success, "retried": diagnostics.get("retried", False),
            "idle_fallback": diagnostics.get("idle_fallback", False),
            "inference_latency_ms": diagnostics.get("inference_latency_ms"),
            "memory_retrieval_latency_ms": retrieval_ms}

def main():
    output = Path("evaluation/results")
    evaluation = [run_one(case) for case in EVALUATION]
    training = [run_one(case) for case in TRAINING]
    export(evaluation, output / "evaluation_trajectories.jsonl")
    export(training, output / "training_trajectories.jsonl")
    results = report(evaluation)
    (output / "scripted_report.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()
