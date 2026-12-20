"""Monotonic real-time scheduling shared by the window and console."""
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic
import sys


class Interrupted(RuntimeError):
    pass


class Runtime:
    def __init__(self, store):
        self.store = store
        self.world = store.world
        self.lock = Lock()
        self.stop = Event()
        self.failure = None

    def __enter__(self):
        self.previous = monotonic()
        self.deadline = self.previous + 1
        self.thread = Thread(target=self._heartbeat, name="world-heartbeat", daemon=True)
        self.thread.start()
        return self

    def _sync(self, now):
        # Split delayed frames at each real-second boundary, even when paused.
        if self.failure:
            raise Interrupted("Heartbeat failed; restart from last commit") from self.failure
        if now >= self.deadline + 1:
            print(f"LOGGING DELAY: {now-self.deadline:.2f}s behind", file=sys.stderr)
        while now >= self.deadline:
            self.world.update(self.deadline - self.previous)
            self.previous = self.deadline
            self.store.save(heartbeat=True)
            self.deadline += 1
        self.world.update(now - self.previous)
        self.previous = now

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
        if kind is None:
            self._sync(monotonic())
            self.store.save()
