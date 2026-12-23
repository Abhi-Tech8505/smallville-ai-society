"""Private JSON-lines process. No Smallville imports or direct world access."""
import json
import os
import sys

import ollama
from agent import AgentState
from database import AGENT_ID, Database
from memory import MemoryService
from reflection import reflect_on_outcome
from retrieval import MemoryRetriever
from survival_context import decide, focus, query


class Session:
    def __init__(self):
        self.db = Database()
        name = self.db.connection_settings["dbname"]
        if not os.getenv("DB_NAME") or name in ("smallville_world","smallville_world_test","postgres"):
            raise ValueError("Set DB_NAME to a dedicated private memory database")
        self.db.initialize()
        self.client = ollama.Client(timeout=15)
        self.memory = MemoryService(self.db)
        self.retriever = MemoryRetriever(self.db)
        self.state = AgentState()
        self.failed = None
        self.sites = []
        with self.db.connect() as c:
            row = c.execute("SELECT state FROM state WHERE agent_id=%s",(AGENT_ID,)).fetchone()
            if row:
                self.state.goals = row[0].get("goals",[])[:5]
                self.state.plan = row[0].get("plan","")
                self.state.history = row[0].get("recent",[])[-6:]
                self.failed = row[0].get("failed")
                self.sites = row[0].get("sites",[])[-64:]

    def decide(self, obs, model):
        if obs["agent_id"] != AGENT_ID or model!="llama3.2:1b":
            raise ValueError("Unsupported Indrajeet identity or model")
        s = self.state
        s.position = tuple(obs["position"])
        s.inventory = obs["inventory"]
        needs = {k: round(100*obs["survival"][k]/obs["maximum"],1)
                 for k in ("health","energy","thirst","hunger")}
        for k,v in needs.items():
            setattr(s,k,v)
        goal = focus(obs,needs)
        memories = self.retriever.retrieve(query(obs,goal))
        obs["failed"] = self.failed
        obs["recent"] = s.history
        self.command, elapsed = decide(self.client,model,obs,needs,goal,memories,s.plan)
        known = {tuple(r["position"]):bool(r["stock"]) for r in self.sites}
        self.discoveries = [r for r in obs["known"] if
                            known.get(tuple(r["position"])) != bool(r["stock"])]
        self.sites = obs["known"]
        self.state.goals = [goal]
        ids = {k:obs[k] for k in ("agent_id","request_id","observation_id")}
        delay = 12 if goal=="Explore" else 3
        if self.command.get("target")=="start":
            delay = min(30,max(3,100-needs["energy"]))
        return dict(command=dict(self.command,**ids), memories=[r.id for r in memories],
                    inference_ms=elapsed,goal=goal,delay=delay)

    def remember(self, feedback):
        outcome = ("" if feedback["success"] else "Action failed: ") + feedback["reason"]
        cmd = self.command
        reflect_on_outcome(self.state,cmd["action"],outcome)
        text = (f"{self.state.goals[0]} at {self.state.position}: "
                f"{cmd['action']} {cmd.get('item','')} {cmd.get('target','')} -> {outcome}")
        self.failed = None
        if not feedback["success"]:
            self.failed = {k:cmd[k] for k in ("action","item","target") if k in cmd}
        elif cmd["action"]=="move":
            self.state.history = (self.state.history+[list(self.state.position)])[-6:]
        if "stock" in feedback:
            for site in self.sites:
                if site["position"]==cmd["target"]:
                    site["stock"] = feedback["stock"]
                    if not site["stock"]:
                        text += " (depleted)"
        drafts = [self.memory.create_memory("world",text,0.7 if feedback["success"] else 0.95)]
        for site in self.discoveries:
            status = "available" if site["stock"] else "depleted"
            note = f"{site['item']} at {site['position']} observed {status}"
            drafts.append(self.memory.create_memory("world",note,0.8))
        state = dict(self.state.to_dict(),sites=self.sites,recent=self.state.history,failed=self.failed)
        ids = self.memory.save_turn(state,drafts)
        return dict(saved=ids,count=self.db.memory_count)


if __name__ == "__main__":
    session = None
    for line in sys.stdin:
        try:
            packet = json.loads(line)
            session = session or Session()
            if "feedback" in packet:
                reply = session.remember(packet["feedback"])
            else:
                reply = session.decide(packet["observe"],packet["model"])
        except Exception as exc:
            reply = {"error": type(exc).__name__ + ": " + str(exc).split("\n")[0][:140]}
        print(json.dumps(reply),flush=True)
