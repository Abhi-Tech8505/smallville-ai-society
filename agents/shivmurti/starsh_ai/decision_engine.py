"""Retrieval-augmented Qwen decisions, always validated against current observation."""
import logging
import time
try:
    from .memory.retrieval import retrieve
    from .prompts import decision_prompt
    from .validation import validate
except ImportError:  # direct script execution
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

def decide(observation, repository, embedder, model, plan=None, use_memory=True, diagnostics=None):
    memories, latency = ([], 0.0)
    if use_memory:
        query = (f"Needs {observation.get('needs', {})}; visible {observation.get('visible', [])}; "
                 f"events {observation.get('events', [])}; previous outcome {observation.get('previous_outcome', {})}")
        memories, latency = retrieve(repository, embedder, query)
    log.info("memory_retrieval ids=%s scores=%s latency_ms=%.2f",
             [m["id"] for m in memories], [m["similarity"] for m in memories], latency)
    started = time.monotonic()
    diagnostics = diagnostics if diagnostics is not None else {}
    prompt = decision_prompt(observation, memories, plan)
    proposed = None
    for attempt in range(2):
        try:
            candidate = model.decide(prompt)
            if attempt == 0:
                diagnostics["proposed_decision"] = candidate
                diagnostics["first_json_valid"] = isinstance(candidate, dict)
                diagnostics["first_action_valid"] = isinstance(candidate, dict) and validate(candidate, observation) == candidate
            if isinstance(candidate, dict) and validate(candidate, observation) == candidate:
                proposed = candidate
                break
            prompt += "\nYour previous response was invalid for the current observation. Return one valid JSON action."
        except Exception as exc:
            if attempt == 0:
                diagnostics["first_json_valid"] = False
                diagnostics["first_action_valid"] = False
            diagnostics["error_type"] = type(exc).__name__
        diagnostics["retried"] = True
    diagnostics["inference_latency_ms"] = (time.monotonic() - started) * 1000
    diagnostics["final_action_valid"] = proposed is not None
    if proposed is None:
        proposed = {"action": "wait"}
        diagnostics["idle_fallback"] = True
    return validated_decision(proposed, observation, plan), memories, latency
