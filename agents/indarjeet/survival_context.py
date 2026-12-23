"""Attention, location evidence and compact context for one Llama choice."""
import json
from time import perf_counter

FOOD = "Find food"
WATER = "Reach water"
REST = "Recover energy"
EXPLORE = "Explore"
EDIBLE = ("Berry","Apple","Grain")


def focus(obs, needs):
    """Hysteresis affects attention only. Never select or execute an action."""
    levels = {WATER:needs["thirst"], FOOD:needs["hunger"], REST:100-needs["energy"]}
    limits = {WATER:obs["severe"], FOOD:obs["severe"], REST:100-obs["low"]}
    old = obs.get("goal",EXPLORE)
    danger = [g for g in levels if levels[g] >= limits[g]]
    if danger:
        return max(danger,key=lambda g: (levels[g]-limits[g],g==old))
    highest = max(levels,key=levels.get)
    if levels[highest]>=70 and levels[highest]-levels.get(old,0)>10:
        return highest
    if old in levels and levels[old] >= (25 if old==REST else 45):
        if obs["previous"].get("success",True):
            return old
    return highest if levels[highest]>=60 else EXPLORE


def options(obs):
    choices = {}
    # Additional food is a reserve when a meal is already in the inventory.
    supply = "Food supply" if any(obs["inventory"].get(i) for i in EDIBLE) else "Hunger"
    for cmd in obs["legal"]:
        action,item,target = cmd["action"],cmd.get("item"),cmd.get("target")
        if action=="move":
            label = "reach "+item if item else f"explore {target}"
        elif action=="collect":
            label = "gather "+item if item in EDIBLE else "store "+item
        elif action=="eat":
            label = "eat "+item
        elif action=="rest":
            label = "rest" if target=="start" else "wake"
        elif action=="drink":
            label = "drink"
        else:
            label = f"{action} {item or ''} {target}"
        purpose = {"eat":"Hunger","drink":"Thirst","rest":"Energy",
                   "talk":"Talk","share":"Share","collect":"Storage"}.get(action,"Explore")
        if action=="move" and item:
            purpose = "Thirst" if item=="Water" else supply
        if action=="collect" and item in EDIBLE:
            purpose = supply
        if action=="move" and not item and target in obs.get("recent",[]):
            purpose = "Revisit"
        label = purpose + " - " + label
        if label in choices:
            label += f" at {target}"
        choices[label] = cmd
    failed = obs.get("failed")
    if failed and len(choices)>1:
        choices = {k:v for k,v in choices.items() if v!=failed}
    return choices


def query(obs, goal):
    return f"{goal} near {obs['position']} after {obs['previous'].get('reason','start')}"


def decide(client, model, obs, needs, goal, memories, plan):
    choices = options(obs)
    schema = {"type":"object","properties":{
        "choice":{"type":"string","enum":list(choices)}},
        "required":["choice"],"additionalProperties":False}
    if any(c["action"]=="talk" for c in choices.values()):
        schema["properties"]["message"] = {"type":"string"}
        schema["required"].append("message")
    context = (
        "Survive. Hunger and thirst rise over time. Severe needs before exploration. "
        "Low energy needs rest. Eat held food for hunger. Gather only nearby stocked food. "
        "Drink at accessible water. Storing water does not relieve thirst. Reach means walk "
        "to a resource. Invalid actions waste time. Prefer useful progress over backtracking. "
        "Current evidence overrides history. Choose one exact option.\n"
        f"At {obs['position']}, needs % {needs}, inventory {obs['inventory']}, resting {obs['resting']}. "
        f"Prior result {obs['previous']}. {plan}. "
        f"Past evidence: {[m.text[:100] for m in memories]}. "
        f"Last sightings (item, tile, stock): "
        f"{[(s['item'],s['position'],s['stock']) for s in obs['known'][-10:]]}. "
        f"Other entities: {obs['visible']}. Messages: {obs['messages']}.")
    messages = [{"role":"system","content":context}]
    held = ", ".join(i for i in EDIBLE if obs["inventory"].get(i)) or "none"
    task = {FOOD:"Hunger", WATER:"Thirst", REST:"Energy", EXPLORE:"Explore"}[goal]
    messages.append(dict(role="user",content="Available options by benefit:\n"+"\n".join(choices)
                         + f"\nHeld food: {held}. If you have food, eating is faster than gathering. "
                         "Select the exact option starting with the needed benefit when available. "
                         f"Needed benefit: {task}"))
    start = perf_counter()
    result = client.chat(model=model,messages=messages,format=schema,
                         options={"temperature":0,"num_predict":64})
    elapsed = round((perf_counter()-start)*1000,2)
    answer = json.loads(result["message"]["content"])
    label = answer["choice"]
    command = dict(choices[label],reason=goal)
    if command["action"]=="talk":
        command["message"] = answer["message"]
    return command, elapsed
