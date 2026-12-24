"""Nonblocking local worker transport. Only pump() applies model replies."""
import json
import os
from pathlib import Path
from queue import SimpleQueue, Empty
import subprocess
from threading import Event, Thread
from time import monotonic, sleep
from math import isfinite

from contract import observe, execute, MAX_AGE

PROVIDERS = {p: Path(__file__).resolve().parent/"agents"/p for p in ("indarjeet","shivmurti")}


class Pipe:
    def __init__(self, provider):
        self.incoming = SimpleQueue()
        self.outgoing = SimpleQueue()
        self.process = None
        self.cancelled = Event()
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
            if provider == "shivmurti":
                env = {k:v for k,v in env.items() if not k.upper().startswith("DB_")}
                if trace_dir := os.getenv("SMALLVILLE_QWEN_TRACE_DIR"):
                    env["SMALLVILLE_QWEN_TRACE_DIR"] = trace_dir
                env["QWEN_DATABASE_URL"] = os.getenv("QWEN_DATABASE_URL","")
                env["LLAMA_DATABASE_NAME"] = os.getenv("DB_NAME","sv_agent_2")
            env.update(PGCONNECT_TIMEOUT="5",PYTHONIOENCODING="utf-8")
            with subprocess.Popen([str(python),"-u","world_worker.py"],cwd=folder,
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  text=True,encoding="utf8",env=env) as child:
                self.process = child
                try:
                    while (packet := self.outgoing.get()) is not None and not self.cancelled.is_set():
                        child.stdin.write(json.dumps(packet)+"\n")
                        child.stdin.flush()
                        reply = json.loads(child.stdout.readline())
                        if not isinstance(reply,dict):
                            raise ValueError("Malformed worker message")
                        self.incoming.put(reply)
                    child.stdin.close()
                    child.wait(timeout=3)
                finally:
                    if child.poll() is None:
                        child.terminate()
        except Exception as exc:
            self.incoming.put({"error": f"Worker unavailable: {exc}"})

    def close(self, abort=False):
        if abort:
            self.cancelled.set()
        self.outgoing.put(None)
        if abort and self.process and self.process.poll() is None:
            self.process.terminate()


class Controller:
    def __init__(self, agent):
        self.agent = agent
        self.decision_pipe = None
        self.pipe = None
        self.next = 0
        self.pending = None
        self.saving = False
        self.routing = False

    def close(self):
        if self.pipe:
            self.pipe.close(abort=bool(self.pending and not self.saving))
        self.decision_pipe = self.pipe = self.pending = None
        self.routing = False
        self.saving = False

    def disconnect(self, reason, now):
        self.saving = False
        self.close()
        self.agent.status = "Offline"
        self.agent.error = reason[:160]
        self.next = now + 10

    def pump(self, world, now, *, allow_new=True, feedback_only=False):
        a = self.agent
        if feedback_only and not a.outbox:
            return
        e = world.entities[a.entity]
        if not a.active:
            self.close()
            a.status = "Inactive"
            return
        # Restored routes continue in the world. Only their terminal result
        # goes to the worker. Never retry a command to repair private memory.
        if a.outbox and not self.saving:
            if e.movement.path or a.feedback.get("target"):
                return
            if "feedback" not in a.outbox:
                a.outbox.update(feedback=a.feedback, result=observe(world,a))
                a.confirmed = world.event_sink is None
                self.routing = False
            if a.confirmed and (self.pending or now >= self.next):
                if not self.pipe:
                    self.pipe = Pipe(a.provider)
                self.pending = a.outbox["observe"]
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
                legacy = a.provider == "indarjeet" and "saved" in reply and "request_id" not in reply
                if not legacy and (type(reply.get("count")) is not int
                                   or reply.get("request_id") != self.pending["request_id"]):
                    self.disconnect("Unconfirmed memory receipt",now)
                    return
                self.saving = False
                a.outbox = {}
                a.confirmed = False
                a.memory_count = reply.get("count",a.memory_count)
                a.error = ""
                self.pending = None
                a.status = "Online"
                return
            cmd = reply.get("command")
            if (not isinstance(cmd,dict) or not isinstance(cmd.get("reason",""),str)
                    or any(isinstance(v,str) and "\x00" in v for v in cmd.values())):
                self.disconnect("Malformed command",now)
                return
            target = cmd.get("item") or cmd.get("target","")
            if cmd.get("action") in ("share","talk"):
                target = f"{cmd.get('item','')} to {cmd.get('target','')}".strip()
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
            a.outbox = dict(observe=self.pending, command=cmd, goal=e.control.goal,
                            plan=reply.get("plan",[]))
            a.confirmed = False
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
                a.outbox.update(feedback=a.feedback, result=observe(world,a))
                a.confirmed = world.event_sink is None
                if a.confirmed:
                    self.send_feedback(now)
            delay = reply.get("delay",a.interval)
            if type(delay) not in (int,float) or not isfinite(delay):
                delay = a.interval
            self.next = now + max(a.interval,min(30,delay))
            return
        if not allow_new or not world.clock.running or e.incapacitated or e.movement.path or now < self.next:
            return
        obs = observe(world,a)
        if not obs["legal"]:
            return
        if not self.pipe:
            self.pipe = Pipe(a.provider)
        a.status = "Thinking"
        self.pending = obs
        self.started = now
        self.decision_pipe = self.pipe
        self.pipe.outgoing.put(dict(observe=obs, model=a.model))

    def send_feedback(self, now):
        self.routing = False
        self.saving = True
        self.started = now
        packet = self.agent.outbox
        if self.agent.provider == "indarjeet" and self.pipe is self.decision_pipe:
            packet = dict(feedback=self.agent.feedback)
        self.pipe.outgoing.put(packet)


class Controllers:
    def __init__(self, world):
        self.world = world
        self.controllers = {}

    def pump(self, *, allow_new=True):
        now = monotonic()
        for key,controller in list(self.controllers.items()):
            if self.world.agents.get(key) is not controller.agent:
                self.controllers.pop(key).close()
        for key,agent in self.world.agents.items():
            if key not in self.controllers:
                self.controllers[key] = Controller(agent)
            self.controllers[key].pump(self.world,now,allow_new=allow_new)

    def cancel_unexecuted(self):
        for controller in self.controllers.values():
            if controller.pending and not controller.agent.outbox:
                controller.close()

    def drain(self, store, timeout=45):
        """Confirm executed feedback only. Leave unfinished routes for restart."""
        for key, agent in self.world.agents.items():
            if agent.outbox and key not in self.controllers:
                self.controllers[key] = Controller(agent)
        drain_feedback(store, self.controllers.values(), timeout)

    def close(self):
        for controller in self.controllers.values():
            pipe = controller.pipe
            controller.close()
            if isinstance(getattr(pipe,"thread",None),Thread):
                pipe.thread.join(timeout=4)
                if pipe.thread.is_alive():
                    pipe.close(abort=True)


def drain_feedback(store, controllers, timeout=45):
    """Use the regular acknowledgement path without accepting or starting decisions."""
    world = store.world
    controllers = tuple(controllers)
    deadline = monotonic() + timeout
    while any(c.agent.outbox for c in controllers):
        if monotonic() >= deadline:
            raise TimeoutError("Feedback acknowledgement timed out; checkpoint retains the outbox")
        terminal = False
        for c in controllers:
            a = c.agent
            if not a.outbox or a.feedback.get("target") or world.entities[a.entity].movement.path:
                continue
            terminal = True
            c.pump(world, monotonic(), feedback_only=True)
            if not a.outbox or ("feedback" in a.outbox and not a.confirmed):
                store.save(recover=True)
        if not terminal:
            raise RuntimeError("Unfinished route remains in checkpoint; resume it before draining feedback")
        if any(c.agent.outbox for c in controllers):
            sleep(.025)
