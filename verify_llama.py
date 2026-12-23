"""Explicit real inference checks. Use a disposable DB_NAME and a running Ollama."""
from time import monotonic, sleep
from os import environ
from controllers import Controller
from registry import Registration, bind, new_world


def turn(c, world):
    start = monotonic()
    c.next = 0
    while True:
        if c.routing:
            world.update(1)
        c.pump(world,monotonic())
        if not c.pending:
            break
        sleep(.02)
    return round(monotonic()-start,2)


def run():
    if not environ.get("DB_NAME"):
        raise SystemExit("Set DB_NAME to a disposable private agent database first")
    w = new_world("empty")
    c = Controller(bind(w,Registration("agent_2","Indrajeet","L1","indarjeet","llama3.2:1b"),(5,12)))
    host = environ.get("OLLAMA_HOST","127.0.0.1:11434")
    try:
        environ["OLLAMA_HOST"]="127.0.0.1:1"
        turn(c,w)
        print(c.agent.status,c.agent.error)
        assert c.agent.status=="Offline" and not w._completed
        environ["OLLAMA_HOST"]=host
        cases = [
            ((5,12),90,25,100,0,"collect"),
            ((3,15),90,25,100,0,"collect"),
            ((3,15),90,25,100,1,"eat"),
            ((11,10),20,95,100,0,"drink"),
            ((4,15),20,25,5,0,"rest"),
            ((5,12),20,25,5,0,"rest"),
            ((4,15),20,25,100,0,"move"),
        ]
        seen = set()
        for index,(pos,h,t,en,food,expected) in enumerate(cases):
            if index:
                w = new_world("empty")
                c.agent = bind(w,Registration("agent_2","Indrajeet","L1","indarjeet","llama3.2:1b"),pos)
            a = c.agent
            e = w.entities[a.entity]
            if food:
                e.inventory["Berry"]=1
            e.hunger,e.thirst,e.energy=h,t,en
            elapsed = turn(c,w)
            assert a.status=="Online",a.error
            assert a.feedback["success"] and len(w._completed)==1
            if seen:
                assert a.memory_ids
            action = a.decision.split()[0]
            seen.add(action)
            w.update(2)
            print(elapsed,"s",pos,"expected",expected,"actual",a.decision,a.feedback,
                  "memory",a.memory_ids,"after",e.position,dict(e.inventory),
                  round(e.hunger,2),round(e.thirst,2),e.energy,e.drunk)
            if action=="drink":
                assert e.drunk==1 and e.thirst<t
            if action=="eat":
                assert e.inventory["Berry"]==0 and e.hunger<h
            if action=="rest":
                assert e.resting and e.energy>en
            if action=="move":
                assert e.position!=pos
            if action=="collect":
                assert sum(e.inventory.values())>food
        print("Observed",sorted(seen))
        assert {"drink","eat","move","collect","rest"} <= seen
    finally:
        environ["OLLAMA_HOST"]=host
        c.close()


if __name__=="__main__":
    run()
