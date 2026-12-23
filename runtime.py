"""Monotonic real-time scheduling shared by the window and console."""
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic
import sys
from monitor import Monitor
from controllers import Controllers


class Interrupted(RuntimeError):
    pass


class Runtime:
    def __init__(self, store):
        self.store = store
        self.world = store.world
        self.controllers = Controllers(self.world)
        self.lock = Lock()
        self.stop = Event()
        self.failure = None
        self.monitor = Monitor(store)

    def __enter__(self):
        self.previous = monotonic()
        self.deadline = self.previous + 1
        self.thread = Thread(target=self._heartbeat, name="world-heartbeat", daemon=True)
        self.thread.start()
        return self

    def _sync(self, now):
        # Only the most recent due boundary gets a real heartbeat.
        if self.failure:
            raise Interrupted("Heartbeat failed; restart from last commit") from self.failure
        if now >= self.deadline:
            late = now-self.deadline
            missed = int(late)
            self.monitor.missed += missed
            if late > .15:
                print(f"LOGGING DELAY: {late:.3f}s behind, {missed} intervals missed", file=sys.stderr)
            boundary = self.deadline + missed
            self.world.update(boundary - self.previous)
            self.previous = boundary
            try:
                self.store.save(heartbeat=True,recover=True)
            except Exception as error:
                self.failure = error
                self.stop.set()
                raise
            self.monitor.report()
            end = monotonic()
            if end-boundary > .15:
                print(f"Delayed checkpoint by {end-boundary:.3f}s",file=sys.stderr)
            self.deadline = end+1 if end-boundary>.5 else boundary+1
            self.monitor.missed += int(max(0,end-boundary))
        self.world.update(now - self.previous)
        self.previous = now
        if not self.stop.is_set():
            self.controllers.pump()

    def _heartbeat(self):
        while not self.stop.wait(max(0, self.deadline - monotonic())):
            with self.lock:
                if self.stop.is_set():
                    return
                try:
                    self._sync(monotonic())
                except Exception as error:
                    self.failure = error
                    self.stop.set()
                    print(f"LOGGING INTERRUPTED: {error}", file=sys.stderr)
                    return

    @contextmanager
    def frame(self):
        with self.lock:
            self._sync(monotonic())
            yield self.world

    def __exit__(self, kind, error, trace):
        self.stop.set()
        self.thread.join()
        try:
            if kind is None:
                self._sync(monotonic())
                self.store.save(recover=True)
                self.monitor.report(True)
        finally:
            self.controllers.close()
