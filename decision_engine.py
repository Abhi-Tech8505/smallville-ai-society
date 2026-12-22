"""Retrieval-augmented Qwen decisions, always validated against current observation."""
import logging
from memory.retrieval import retrieve
from prompts import decision_prompt
from validation import validate

log = logging.getLogger(__name__)

def validated_decision(proposed, observation, plan=None):
    checked = validate(proposed, observation)
    if (checked == {"action":"wait"} and proposed != {"action":"wait"} and
            plan and plan[0] != {"action":"wait"}):
        return validate(plan[0], observation)
    return checked

def decide(observation, repository, embedder, model, plan=None, use_memory=True):
    memories, latency = ([], 0.0)
    if use_memory:
        query = (f"Needs {observation.get('needs', {})}; visible {observation.get('visible', [])}; "
                 f"events {observation.get('events', [])}; previous outcome {observation.get('previous_outcome', {})}")
        memories, latency = retrieve(repository, embedder, query)
    log.info("memory_retrieval ids=%s scores=%s latency_ms=%.2f",
             [m["id"] for m in memories], [m["similarity"] for m in memories], latency)
    try:
        proposed = model.decide(decision_prompt(observation, memories, plan))
    except Exception:
        proposed = {"action": "wait"}
    return validated_decision(proposed, observation, plan), memories, latency
