"""Nonblocking local worker transport. Only pump() applies model replies."""
import json
import os
from pathlib import Path
from queue import SimpleQueue, Empty
import subprocess
from threading import Thread
from time import monotonic
from math import isfinite

from contract import observe, execute, MAX_AGE

PROVIDERS = {"indarjeet": Path(__file__).resolve().parent/"agents"/"indarjeet"}


class Pipe:
    def __init__(self, provider):
        self.incoming = SimpleQueue()
        self.outgoing = SimpleQueue()
        self.process = None
        self.thread = Thread(target=self.run,args=(provider,),daemon=True)
        self.thread.start()

    def run(self, provider):
        try:
            folder = PROVIDERS[provider]
            python = folder/(".venv/Scripts/python.exe" if os.name=="nt" else ".venv/bin/python")
            if not python.is_file():
                raise RuntimeError("Agent virtual environment missing")
            env = {k:v for k,v in os.environ.items()
                   if k.upper().startswith(("DB_", "OLLAMA_")) or k.upper() in {
                       "PATH","SYSTEMROOT","WINDIR","TEMP","TMP","USERPROFILE","APPDATA",
                       "LOCALAPPDATA","HOME","LANG","COMSPEC","SYSTEMDRIVE"}}
            env.update(PGCONNECT_TIMEOUT="5",PYTHONIOENCODING="utf-8")
            with subprocess.Popen([str(python),"-u","world_worker.py"],cwd=folder,
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  text=True,encoding="utf8",env=env) as child:
                self.process = child
                try:
                    while (packet := self.outgoing.get()) is not None:
                        child.stdin.write(json.dumps(packet)+"\n")
                        child.stdin.flush()
                        reply = json.loads(child.stdout.readline())
                        if not isinstance(reply,dict):
                            raise ValueError("Malformed worker message")
                        self.incoming.put(reply)
                finally:
                    child.terminate()
        except Exception as exc:
            self.incoming.put({"error": f"Worker unavailable: {exc}"})

    def close(self):
        self.outgoing.put(None)
        if self.process and self.process.poll() is None:
            self.process.terminate()


class Controller:
    def __init__(self, agent):
        self.agent = agent
        self.pipe = None
        self.next = 0
        self.pending = None
        self.saving = False
        self.routing = False

    def close(self):
        if self.pipe:
            self.pipe.close()
        self.pipe = self.pending = None
        self.routing = False
        self.saving = False

    def disconnect(self, reason, now):
        self.close()
        self.agent.status = "Offline"
        self.agent.error = reason[:160]
        self.next = now + 10

    def pump(self, world, now):
        a = self.agent
        e = world.entities[a.entity]
        if not a.active:
            self.close()
            a.status = "Inactive"
            return
        if self.routing:
            if not e.movement.path:
                self.send_feedback(now)
            return
        if self.pending:
            if now-self.started > MAX_AGE:
                self.disconnect("Worker timeout",now)
                return
            try:
                reply = self.pipe.incoming.get_nowait()
            except Empty:
                return
            if "error" in reply:
                self.disconnect(str(reply["error"]),now)
                return
            if self.saving:
                self.saving = False
                if type(reply.get("count")) is int:
                    a.memory_count = reply["count"]
                self.pending = None
                a.status = "Online"
                return
            cmd = reply.get("command")
            if (not isinstance(cmd,dict) or not isinstance(cmd.get("reason",""),str)
                    or any(isinstance(v,str) and "\x00" in v for v in cmd.values())):
                self.disconnect("Malformed command",now)
                return
            target = cmd.get("item") or cmd.get("target","")
            if isinstance(target,list) and len(target)==2 and all(type(n) is int for n in target):
                target = f"Col {target[0]+1} Row {target[1]+1}"
            a.decision = f"{cmd.get('action')} {target}"[:80]
            goal = reply.get("goal")
            if not isinstance(goal,str) or "\x00" in goal:
                goal = cmd.get("reason","")
            e.control.goal = goal[:100] or a.decision
            ms = reply.get("inference_ms",0)
            a.inference_ms = ms if type(ms) in (int,float) and 0<=ms<=MAX_AGE*1000 else 0
            a.memory_ids = reply.get("memories",[])
            a.feedback = execute(world,a,self.pending,cmd,now-self.started)
            if not a.feedback["success"]:
                a.failures += 1
                world._event("refused",a.entity,a.feedback["reason"])
            elif cmd["action"]!="move":
                a.successes += 1
            e.control.last = a.feedback["reason"]
            a.error = ""
            a.status = "Online"
            self.routing = bool(a.feedback.get("target"))
            if not self.routing:
                self.send_feedback(now)
            delay = reply.get("delay",a.interval)
            if type(delay) not in (int,float) or not isfinite(delay):
                delay = a.interval
            self.next = now + max(a.interval,min(30,delay))
            return
        if not world.clock.running or e.incapacitated or e.movement.path or now < self.next:
            return
        obs = observe(world,a)
        if not obs["legal"]:
            return
        if not self.pipe:
            self.pipe = Pipe(a.provider)
        a.status = "Thinking"
        self.pending = obs
        self.started = now
        self.pipe.outgoing.put(dict(observe=obs, model=a.model))

    def send_feedback(self, now):
        self.routing = False
        self.saving = True
        self.started = now
        self.pipe.outgoing.put(dict(feedback=self.agent.feedback))


class Controllers:
    def __init__(self, world):
        self.world = world
        self.controllers = {}

    def pump(self):
        now = monotonic()
        for key,controller in list(self.controllers.items()):
            if self.world.agents.get(key) is not controller.agent:
                self.controllers.pop(key).close()
        for key,agent in self.world.agents.items():
            if key not in self.controllers:
                self.controllers[key] = Controller(agent)
            self.controllers[key].pump(self.world,now)

    def close(self):
        for controller in self.controllers.values():
            if controller.saving:
                try:
                    result = controller.pipe.incoming.get(timeout=3)
                    if "error" in result:
                        print("Private memory save failed",result["error"])
                except Empty:
                    print("Private memory save unconfirmed")
            controller.close()
