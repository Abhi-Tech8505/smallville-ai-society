"""Controlled Qwen comparison. Run with EVAL_DATABASE_URL on an empty test DB."""
import json
import os
import time
import uuid
from config import Settings
from inference import DecisionModel
from memory.database import migrate
from memory.repository import Repository
from memory.embeddings import Embedder
from memory.retrieval import retrieve
from prompts import decision_prompt
from decision_engine import validated_decision
from cognition.planner import plan

def main():
    dsn = os.environ["EVAL_DATABASE_URL"]
    settings = Settings.from_env()
    migrate(dsn)
    repo = Repository(dsn)
    embedder = Embedder(settings.ollama_host, settings.embedding_model)
    model = DecisionModel(settings.ollama_host, settings.chat_model, settings.inference_timeout_s)
    cases = [
        ("water", "Observed water at 4,2.", {"needs":{"thirst":90},"visible":[],"reachable":["4,2"]}, "4,2"),
        ("food", "Observed food at 3,2.", {"needs":{"hunger":90},"visible":[],"reachable":["3,2"]}, "3,2"),
        ("blocked", "move failed: rock blocked 4,2.", {"needs":{"thirst":90},"visible":[],"reachable":["4,2","3,2"],
                                                       "previous_outcome":{"action":"move","target":"4,2","success":False,"reason":"rock blocked 4,2"}}, "3,2"),
    ]
    run = repo.start_run()
    for ordinal, (name, fact, _, _) in enumerate(cases, 1):
        turn = uuid.uuid4()
        kind = "outcome" if name == "blocked" else "observation"
        historical_observation = ({"visible":[{"id":name+"_1","type":name,"position":fact.split(" at ")[-1].rstrip(".")}]}
                                  if name != "blocked" else {"reachable":["4,2"]})
        historical_outcome = ({"action":"move","success":False,"reason":"rock blocked 4,2"}
                              if name == "blocked" else {"action":"wait","success":True})
        repo.commit_turn(run, turn, ordinal, historical_observation, {"action":historical_outcome["action"]},
                         historical_outcome, {},
                         [{"type":name,"source_kind":kind,"text":fact,
                           "embedding":embedder.embed(fact),"model":embedder.model}])
    results = []
    for name, fact, observation, expected in cases:
        query = (f"Needs {observation.get('needs', {})}; visible {observation.get('visible', [])}; "
                 f"events {observation.get('events', [])}; previous outcome {observation.get('previous_outcome', {})}")
        memories, retrieval_ms = retrieve(repo,embedder,query)
        comparison = {}
        for label, context in (("without_memory",[]),("with_memory",memories)):
            short_plan = plan(observation,context)
            started = time.perf_counter()
            raw = model.decide(decision_prompt(observation,context,short_plan),seed=1)
            decision = validated_decision(raw,observation,short_plan)
            comparison[label] = {"raw":raw,"decision":decision,"model_action_feasible":decision==raw,
                                 "executed_action_feasible":decision==validated_decision(decision,observation),
                                 "goal_match":(decision.get("target") != "4,2" if name=="blocked"
                                               else decision.get("target")==expected),
                                 "latency_ms":round((time.perf_counter()-started)*1000,1)}
        results.append({"scenario":name,"retrieval_accuracy":any(m["text"]==fact for m in memories),
                        "retrieved":memories,"retrieval_latency_ms":round(retrieval_ms,1),**comparison})
    print(json.dumps(results,indent=2))

if __name__ == "__main__":
    main()
