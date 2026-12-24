"""Provider-neutral observation and authoritative command boundary."""
from dataclasses import asdict
from time import time
from uuid import uuid4

from navigation import find_path, manhattan

MAX_AGE = 25


def legal(world, entity):
    if not world.clock.running or entity.incapacitated or entity.movement.path:
        return []
    if entity.resting:
        choices = [dict(action="rest", target="wake")]
        if entity.owner and entity.owner.provider == "shivmurti":
            choices.append(dict(action="wait"))
        return choices
    actions = [dict(action="move", target=list(p)) for p in world.walkable_neighbors(entity.id)]
    if entity.energy < world.rules.maximum or not actions:
        actions.append(dict(action="rest", target="start"))
    for kind in ("collect","drink"):
        for r in world.accessible_resources(entity.id, kind):
            actions.append(dict(action=kind, target=list(r.position), item=r.item_name))
    for item, qty in entity.inventory.items():
        if qty and item in ("Apple","Berry","Grain") and entity.hunger > 0:
            actions.append(dict(action="eat", item=item))
    for key, pos in world.nearby_entities(entity.id).items():
        other = world.entities[key]
        if other.incapacitated:
            continue
        actions.append(dict(action="talk", target=key))
        if manhattan(pos,entity.position)==1 and not other.resting and not other.movement.path:
            actions.extend(dict(action="share",target=key,item=item)
                           for item,n in entity.inventory.items() if n)
    if entity.owner and entity.owner.provider == "shivmurti":
        actions.append(dict(action="wait"))
    return actions


SIGHT = 6


def routes(entity, sites):
    """One shortest approach per resource kind, using observed locations only."""
    origin = entity.position
    view = entity.movement.world
    nearest = {}
    for site in sites.values():
        item, pos = site["item"], tuple(site["position"])
        kind = "water" if item=="Water" else "food"
        if not site["stock"]:
            continue
        if manhattan(origin,pos) <= 1:
            path = []
        else:
            path = find_path(view,origin,pos)
        if path is not None and (kind not in nearest or len(path)<len(nearest[kind][0])):
            nearest[kind] = path, item
    return [dict(action="move",target=list(path[-1]),item=item)
            for path,item in nearest.values() if path]


def observe(world, agent):
    entity = world.entities[agent.entity]
    view = world.observe(entity.id,SIGHT)
    # Keep last sightings, including depleted sites. Offscreen stock is never refreshed.
    for r in view["resources"]:
        if r.resource_type in ("Food","Water"):
            agent.sites.pop(r.id,None)
            agent.sites[r.id] = dict(position=list(r.position),item=r.item_name,
                                     stock=r.quantity,tick=world.clock.tick)
    while len(agent.sites)>64:
        del agent.sites[min(agent.sites,key=lambda key:agent.sites[key]["tick"])]
    choices = legal(world,entity)
    if choices and not entity.resting:
        choices.extend(routes(entity,agent.sites))
    x,y = entity.position
    terrain = [dict(position=[i,j], kind=cell)
               for j,row in enumerate(world.resources.grid)
               for i,cell in enumerate(row) if abs(x-i)+abs(y-j)<=SIGHT]
    return dict(agent_id=agent.id, entity_id=entity.id, observation_id=uuid4().hex,
                request_id=uuid4().hex, timestamp=time(), tick=world.clock.tick,
                position=list(entity.position), inventory=view["inventory"],
                survival=view["survival"], maximum=world.rules.maximum,
                survival_effects={"food":{"Apple":world.rules.apple,"Berry":world.rules.berry,
                                          "Grain":world.rules.grain},
                                  "water":world.rules.water},
                terrain=terrain, resources=[asdict(r) for r in view["resources"]],
                reachable=view["walkable"], visible=view["entities"],
                messages=list(entity.inbox)[-3:], moving=bool(entity.movement.path),
                resting=entity.resting, previous=agent.feedback, legal=choices, goal=entity.control.goal,
                known=[s.copy() for s in agent.sites.values()], severe=world.rules.severe, low=world.rules.low)


def execute(world, agent, obs, request, age):
    """Called once per outstanding observation, under the simulation lock."""
    def fail(reason):
        return dict(success=False, reason=reason)
    if world.agents.get(agent.id) is not agent or not agent.active:
        return fail("Unregistered or inactive")
    entity = world.entities[agent.entity]
    if entity.owner is not agent or not entity.accepts(agent):
        return fail("Control mode mismatch")
    if not isinstance(request,dict) or any(request.get(k)!=obs[k] for k in
            ("agent_id","request_id","observation_id")) or obs["agent_id"]!=agent.id:
        return fail("Mismatched observation or identity")
    rid = request["request_id"]
    if rid in world._completed:
        return fail("Duplicate request")
    if not world.clock.running:
        return fail("Paused")
    if (age > MAX_AGE or not 0 <= world.clock.tick-obs["tick"] <= MAX_AGE
            or list(entity.position)!=obs["position"] or entity.resting!=obs["resting"]):
        return fail("Stale observation")
    if entity.incapacitated:
        return fail("Incapacitated")
    if entity.movement.path:
        return fail("Already moving")
    allowed = {"action","item","target","agent_id","request_id","observation_id","reason","message"}
    if request.keys()-allowed:
        return fail("Unexpected command arguments")
    cmd = {k:request[k] for k in ("action","item","target") if k in request}
    action, target = cmd.get("action"), cmd.get("target")
    if isinstance(target,list):
        if len(target)!=2 or any(type(n) is not int for n in target):
            return fail("Invalid coordinates")
        target = tuple(target)
    if cmd not in obs["legal"] or ("message" in request and action!="talk"):
        return fail("Action or target was not offered")
    if action=="wait":
        world._completed.add(rid)
        return dict(success=True,reason="Waited")
    if action in ("collect","drink"):
        reason = world.resource_reason(entity.id,action,target)
        if reason:
            return fail(reason)
    if action=="move":
        if not entity.movement.world.is_walkable(target):
            return fail("Destination blocked")
        if not cmd.get("item") and target not in world.walkable_neighbors(entity.id):
            return fail("Destination no longer adjacent")
        if cmd.get("item") and not any(r.item_name==cmd["item"] and r.quantity
                and manhattan(r.position,target)<=1 for r in world.nearby_resources(entity.id,SIGHT)):
            # Out-of-sight targets are estimates. Reject only when visibly depleted.
            if manhattan(entity.position,target)<SIGHT:
                return fail("Resource depleted")
    if action in ("talk","share") and target not in world.nearby_entities(entity.id):
        return fail("Recipient no longer visible")
    if action=="talk" and "\x00" in str(request.get("message")):
        return fail("Invalid message")
    if action=="move":
        if not entity.movement.navigate(target,controller=agent):
            return fail("Unreachable")
        world._completed.add(rid)
        world._event("route",entity.id,f"Moving to {target}")
        return dict(success=True,reason=f"Moving to {target}",target=list(target))
    kind = {"talk":"message","share":"transfer"}.get(action,action)
    result = world.interact(rid,entity.id,kind,target,item=cmd.get("item"),
                            text=request.get("message"),controller=agent)
    feedback = dict(success=result.success,reason=result.events[0].text if result.success else result.reason)
    if result.success and action in ("collect","drink"):
        source = world.resources.at(target)
        feedback["stock"] = source.quantity
        if source.id in agent.sites:
            agent.sites[source.id]["stock"] = source.quantity
    return feedback
