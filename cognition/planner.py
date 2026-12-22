"""Short plans generated from current needs; each action is revalidated at execution."""
import re
try:
    from ..validation import validate
except ImportError:
    from validation import validate

def plan(observation, memories=(), previous_outcome=None):
    needs = observation.get("needs", {})
    visible = observation.get("visible", [])
    failed_target = (previous_outcome or {}).get("target") if previous_outcome and not previous_outcome.get("success") else None
    resources = {x.get("type"): x.get("id") for x in visible
                 if x.get("available", True) and x.get("id") != failed_target}
    steps = []
    blocked = {(",".join(map(str,x.get("position"))) if isinstance(x.get("position"),(list,tuple))
                else str(x.get("position"))) for x in visible if not x.get("available", True)}
    if previous_outcome and not previous_outcome.get("success") and previous_outcome.get("action") == "move":
        blocked.add(str(previous_outcome.get("target")))
    for memory in memories:
        text = memory.get("text", "")
        match = re.search(r"(water|food) at (\d+,\d+)", text)
        if match and match.group(2) in observation.get("reachable", []) and match.group(2) not in blocked:
            resources.setdefault(match.group(1) + "_location", match.group(2))
    if needs.get("thirst", 0) >= 50 and resources.get("water"):
        steps.append({"action":"drink", "target":resources["water"]})
    elif needs.get("thirst", 0) >= 50 and resources.get("water_location"):
        steps.append({"action":"move", "target":resources["water_location"]})
    if needs.get("hunger", 0) >= 50 and resources.get("food"):
        steps.append({"action":"eat", "target":resources["food"]})
    elif needs.get("hunger", 0) >= 50 and resources.get("food_location"):
        steps.append({"action":"move", "target":resources["food_location"]})
    if needs.get("energy", 100) < 40:
        steps.append({"action":"rest"})
    if not steps:
        steps.append({"action":"wait"})
    steps.append({"action":"wait"})
    return [validate(step, observation) for step in steps[:3]]

def needs_replan(previous_outcome, observation):
    return (bool(previous_outcome and not previous_outcome.get("success")) or
            bool(observation.get("changed_needs")) or
            any(e.get("type") == "message" for e in observation.get("events", [])))
