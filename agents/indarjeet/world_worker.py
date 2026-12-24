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
from decision_quality import HISTORY_LIMIT, visited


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
                self.state.history = row[0].get("recent",[])[-HISTORY_LIMIT:]
                self.failed = row[0].get("failed")
                self.sites = row[0].get("sites",[])[-64:]

    def decide(self, obs, model):
        if obs["agent_id"] != AGENT_ID or model!="llama3.2:1b":
            raise ValueError("Unsupported Indrajeet identity or model")
        self.rid = obs["request_id"]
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

    def replay(self, packet):
        # Rebuild context only. The authoritative action has already finished.
        obs = packet["observe"]
        self.rid = obs["request_id"]
        with self.db.connect() as conn:
            row = conn.execute("SELECT state FROM state WHERE agent_id=%s",(AGENT_ID,)).fetchone()
            if (row and row[0].get("request_id") == self.rid) or conn.execute(
                    "SELECT 1 FROM world_receipts WHERE request_id=%s",(self.rid,)).fetchone():
                return dict(count=self.db.memory_count)
        self.command = packet["command"]
        self.state.position = tuple(obs["position"])
        self.state.inventory = obs["inventory"]
        for key in ("health","hunger","thirst","energy"):
            setattr(self.state,key,round(100*obs["survival"][key]/obs["maximum"],1))
        self.state.goals = [packet["goal"]]
        self.discoveries = [site for site in obs["known"] if site not in self.sites]
        self.sites = obs["known"]
        return self.remember(packet["feedback"], packet["result"]["position"])

    def remember(self, feedback, arrival=None):
        outcome = ("" if feedback["success"] else "Action failed: ") + feedback["reason"]
        cmd = self.command
        reflect_on_outcome(self.state,cmd["action"],outcome)
        text = (f"{self.state.goals[0]} at {self.state.position}: "
                f"{cmd['action']} {cmd.get('item','')} {cmd.get('target','')} -> {outcome}")
        self.failed = None
        if not feedback["success"]:
            self.failed = {k:cmd[k] for k in ("action","item","target") if k in cmd}
        elif cmd["action"]=="move":
            trail = visited(self.state.history, self.state.position)
            self.state.history = [list(tile) for tile in visited(trail, arrival or cmd["target"])]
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
        state = dict(self.state.to_dict(),request_id=self.rid,sites=self.sites,recent=self.state.history,failed=self.failed)
        ids = self.memory.save_turn(state,drafts)
        return dict(saved=ids,count=self.db.memory_count)


if __name__ == "__main__":
    session = None
    for line in sys.stdin:
        try:
            packet = json.loads(line)
            session = session or Session()
            if "feedback" in packet:
                reply = session.replay(packet) if "observe" in packet else session.remember(packet["feedback"])
                reply["request_id"] = session.rid
            else:
                reply = session.decide(packet["observe"],packet["model"])
        except Exception as exc:
            reply = {"error": type(exc).__name__ + ": " + str(exc).split("\n")[0][:140]}
        print(json.dumps(reply),flush=True)
