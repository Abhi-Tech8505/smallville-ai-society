"""Attention, location evidence and compact context for one Llama choice."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decision_quality import destination_visits, exploration_note, route_context, relief as food_relief
from time import perf_counter

FOOD = "Find food"
WATER = "Reach water"
REST = "Recover energy"
EXPLORE = "Explore"
EDIBLE = ("Berry","Apple","Grain")
DEFAULT_EFFECTS = {"food":{"Apple":20,"Berry":8,"Grain":12},"water":20}


def _need_percent(obs, needs, name):
    if needs and name in needs:
        return float(needs[name])
    value = obs.get("needs", {}).get(name)
    if value is not None:
        return float(value)
    maximum = obs.get("maximum", 100) or 100
    return 100 * float(obs.get("survival", {}).get(name, 0)) / maximum


def _effects(obs):
    configured = obs.get("survival_effects", {})
    food = dict(DEFAULT_EFFECTS["food"])
    food.update(configured.get("food", {}))
    return {"food":food,"water":configured.get("water",DEFAULT_EFFECTS["water"])}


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


def options(obs, needs=None):
    choices = {}
    needs = needs or obs.get("needs", {})
    hunger = _need_percent(obs, needs, "hunger")
    thirst = _need_percent(obs, needs, "thirst")
    severe = float(obs.get("severe", 80))
    effects = _effects(obs)
    food_count = sum(max(0, int(obs.get("inventory", {}).get(i, 0))) for i in EDIBLE)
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
        if action == "eat" and item in EDIBLE:
            relief = min(hunger, float(effects["food"].get(item, 0)))
            purpose = f"Hunger relief {relief:g} points"
            label = f"eat {item} (held {obs['inventory'].get(item, 0)}; hunger {hunger:g}->{max(0,hunger-relief):g})"
        elif action == "drink":
            relief = min(thirst, float(effects["water"]))
            purpose = f"Thirst relief {relief:g} points"
            label = f"drink nearby water (thirst {thirst:g}->{max(0,thirst-relief):g})"
        elif action == "move" and item == "Water":
            purpose = "Reach water"
            label = f"reach Water at {target} (drinking relieves up to {effects['water']:g} thirst)"
        elif action == "move" and item in EDIBLE:
            purpose = "Food reserve"
            label = f"reach {item} at {target} (food only; no immediate hunger relief)"
        elif action == "collect" and item in EDIBLE:
            purpose = "Hunger supply" if hunger >= 50 and food_count == 0 else "Food reserve"
            label = f"gather {item} at {target} (+1 held; no immediate hunger relief)"
        if action=="move" and not item and target in obs.get("recent",[])[-6:]:
            purpose = "Revisit"
        if action == "move" and not item:
            visits = destination_visits(cmd, obs.get("route_tiles", []))
            if visits:
                label += f" (recent visits: {visits})"
        label = purpose + " - " + label
        if label in choices:
            label += f" at {target}"
        choices[label] = cmd
    if obs.get("previous",{}).get("reason","").startswith("To ") and any(
            c["action"]!="talk" for c in choices.values()):
        choices = {k:v for k,v in choices.items() if v["action"]!="talk"}
    failed = obs.get("failed")
    if failed and len(choices)>1:
        choices = {k:v for k,v in choices.items() if v!=failed}
    if any(label.startswith("Explore -") for label in choices):
        choices = {k:v for k,v in choices.items() if not k.startswith("Revisit -")}
    # With severe hunger and a legal meal, make immediate relief the model's
    # available food choice. Once eaten, the next fresh observation restores
    # collection choices, including when reserves have run out.
    eat_legal = any(c.get("action") == "eat" and c.get("item") in EDIBLE
                    for c in choices.values())
    drink_legal = any(c.get("action") == "drink" for c in choices.values())
    urgent = set()
    if hunger >= severe and eat_legal:
        urgent.add("eat")
    if thirst >= severe and drink_legal:
        urgent.add("drink")
    if urgent:
        # The LLM still selects among available urgent care actions (and among
        # food types). It cannot spend a critical decision collecting or
        # exploring while a legal severe-need action is available.
        choices = {k:v for k,v in choices.items()
                   if v.get("action") in urgent or
                   (v.get("action")=="move" and v.get("item")=="Water")}
    elif hunger >= 60 and food_count == 0 and any(
            c.get("action")=="collect" and c.get("item") in EDIBLE
            for c in choices.values()):
        # If food is needed and an edible source is already reachable, avoid
        # spending the choice on a generic step away from that source.
        choices = {k:v for k,v in choices.items()
                   if not (v.get("action")=="move" and
                           (not v.get("item") or v.get("item") in EDIBLE))}
    elif food_count >= 2 and eat_legal:
        choices = {k:v for k,v in choices.items()
                   if not (v["action"]=="collect" and v.get("item") in EDIBLE)}
    return choices


def query(obs, goal):
    return f"{goal} near {obs['position']} after {obs['previous'].get('reason','start')}"


def decide(client, model, obs, needs, goal, memories, plan):
    needs = {name:_need_percent(obs, needs, name) for name in ("health","energy","thirst","hunger")}
    tiles, cycle = route_context(obs.get("recent", []), obs["position"])
    choices = options(dict(obs, route_tiles=tiles), needs)
    # Prefer timely relief when already seeking food, then prioritize fresh routes.
    def priority(choice):
        command = choice[1]
        if goal == FOOD and command["action"] == "eat":
            return (-1, -food_relief(command["item"], needs["hunger"], _effects(obs)["food"]))
        if goal == EXPLORE:
            if command["action"] == "move" and not command.get("item"):
                return (0, destination_visits(command, tiles))
            if command["action"] == "eat" and needs["hunger"] < _effects(obs)["food"].get(command["item"], 0) / 2:
                return (2, 0)
        return (1, 0)
    choices = dict(sorted(choices.items(), key=priority))
    # Keep the benefit and verb in the model response. Tile-specific details
    # stay in the prompt, with an index distinguishing equivalent moves.
    labels = {}
    for index,label in enumerate(choices):
        name = label.split(" [")[0].split(" at ")[0]
        labels[f"{name} #{index}"] = label
    schema = {"type":"object","properties":{
        "choice":{"type":"string","enum":list(labels)}},
        "required":["choice"],"additionalProperties":False}
    effects = _effects(obs)
    food = {item:obs.get("inventory",{}).get(item,0) for item in EDIBLE
            if obs.get("inventory",{}).get(item,0)}
    eat_options = [f"eat {c['item']}" for c in obs.get("legal", ())
                   if c.get("action")=="eat" and c.get("item") in EDIBLE]
    hunger_state = "SEVERE" if needs["hunger"] >= float(obs.get("severe",80)) else "not severe"
    thirst_state = "SEVERE" if needs["thirst"] >= float(obs.get("severe",80)) else "not severe"
    context = (
        "Survive. Hunger and thirst rise over time. Severe needs before exploration. "
        "Low energy needs rest. If hunger is severe and an eat action is legal, eat before "
        "collecting or moving toward more food. Food collection adds inventory but does not "
        "reduce hunger. If no food is held, gathering nearby stocked food is useful. "
        "Drink at accessible water; reaching river water enables a later drink. Stored water "
        "does not relieve thirst. Reach means walk "
        "to a resource. Invalid actions waste time. Prefer useful progress over backtracking. "
        "Current evidence overrides history. Choose one exact option.\n"
        f"At {obs['position']}, needs % {needs}, inventory {obs['inventory']}, resting {obs['resting']}. "
        f"Hunger is {hunger_state} at {needs['hunger']:g}% (severe threshold {obs.get('severe',80):g}%). "
        f"Thirst is {thirst_state} at {needs['thirst']:g}%. Held edible food: {food or 'none'}. "
        f"Legal eating actions: {eat_options or 'none'}. Survival relief: "
        f"Apple {effects['food'].get('Apple',0):g}, Berry {effects['food'].get('Berry',0):g}, "
        f"Grain {effects['food'].get('Grain',0):g} hunger points; river drink "
        f"{effects['water']:g} thirst points. "
        f"{exploration_note(tiles, cycle)} "
        f"Prior result {obs['previous']}. {plan}. "
        f"Past evidence: {[m.text[:100] for m in memories]}. "
        f"Last sightings (item, tile, stock): "
        f"{[(s['item'],s['position'],s['stock']) for s in obs['known'][-10:]]}. "
        f"Other entities: {obs['visible']}. Messages: {obs['messages']}.")
    messages = [{"role":"system","content":context}]
    held = ", ".join(f"{i} x{obs['inventory'].get(i,0)}" for i in EDIBLE
                      if obs["inventory"].get(i)) or "none"
    task = {FOOD:"Hunger", WATER:"Thirst", REST:"Energy", EXPLORE:"Explore"}[goal]
    preference = ""
    if goal == FOOD and eat_options:
        preference = "For the current hunger goal, prefer eating held food now, especially the greatest useful relief."
    elif goal == EXPLORE:
        preference = "Choose an unvisited or less-visited exploration tile. Save held food if it would give little relief."
    messages.append(dict(role="user",content="Available options by benefit:\n"+"\n".join(f"{key}: {value}" for key,value in labels.items())
                         + f"\nHeld food: {held}. Hunger {needs['hunger']:g}% ({hunger_state}); "
                         f"thirst {needs['thirst']:g}% ({thirst_state}). If an eat action is listed, "
                         "it provides immediate relief; gathering food does not. At severe hunger, "
                         "choose a listed eat action before any non-food need unless an immediate "
                         "safety issue applies. Return the exact option name including its index "
                         "for the most urgent need. "
                         f"Needed benefit: {task}. {preference}"))
    start = perf_counter()
    for budget in (64,128):
        result = client.chat(model=model,messages=messages,format=schema,
                             options={"temperature":0,"num_predict":budget})
        try:
            answer = json.loads(result["message"]["content"])
            break
        except json.JSONDecodeError:
            if budget==128:
                # A fresh short prompt avoids repeating the same incomplete JSON.
                labels = {chr(65+i):label for i,label in enumerate(choices)}
                compact = {"type":"object","properties":{"choice":{
                    "type":"string","enum":list(labels)}},"required":["choice"],
                    "additionalProperties":False}
                retry = (f"Choose one letter for {task}. Needs {needs}; held food {held}; "
                         f"hunger state {hunger_state}; thirst state {thirst_state}. "
                         "At severe hunger, choose eat if listed. Gathering gives no immediate relief. "
                         f"Choices: {labels}")
                result = client.chat(model=model,messages=[dict(role="user",content=retry)],
                                     format=compact,options={"temperature":0,"num_predict":48})
                code = json.loads(result["message"]["content"])["choice"]
                answer = {"choice":labels[code]}
    label = labels.get(answer["choice"],answer["choice"])
    command = dict(choices[label],reason=goal)
    if command["action"]=="talk":
        response = client.chat(model=model,messages=messages+[dict(role="user",content=
            f"You chose talk to {command['target']}. Return just a short message under 120 characters.")],
            options={"temperature":0,"num_predict":40})
        command["message"] = response["message"]["content"].strip()[:120]
    elapsed = round((perf_counter()-start)*1000,2)
    return command, elapsed
