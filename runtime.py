"""Monotonic heartbeat scheduling shared by the window and console."""
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic
import sys

from monitor import Monitor
from controllers import Controllers


MAX_LAG_SECONDS = 8


class Interrupted(RuntimeError):
    pass


class Runtime:
    def __init__(self, store, *, heartbeat_limit=None, drain_window=0):
        self.store = store
        self.world = store.world
        self.controllers = Controllers(self.world)
        self.lock = Lock()
        self.stop = Event()
        self.failure = None
        self.monitor = Monitor(store)
        self.end_log = None if heartbeat_limit is None else store.last_log + heartbeat_limit
        self.drain_window = drain_window
        self.deadline_lag_ms = 0
        self.max_deadline_lag_ms = 0

    def __enter__(self):
        self.previous = monotonic()
        self.deadline = self.previous + 1
        self.thread = Thread(target=self._heartbeat, name="world-heartbeat", daemon=True)
        self.thread.start()
        return self

    def _sync(self, now):
        if self.failure:
            raise Interrupted("Heartbeat failed; restart from last commit") from self.failure
        if self.stop.is_set():
            return
        try:
            while now >= self.deadline:
                late = now - self.deadline
                if late >= MAX_LAG_SECONDS:
                    raise Interrupted(f"Heartbeat backlog exceeded {MAX_LAG_SECONDS}s after log {self.store.last_log}")
                self.deadline_lag_ms = round(1000 * late, 2)
                self.max_deadline_lag_ms = max(self.max_deadline_lag_ms, self.deadline_lag_ms)
                if late > .15:
                    print(f"LOGGING DELAY: {late:.3f}s behind; persisting every boundary", file=sys.stderr)
                self.world.update(self.deadline - self.previous)
                self.store.save(heartbeat=True, recover=True)
                self.previous = self.deadline
                self.deadline += 1
                self.monitor.report()
                now = max(now, monotonic())
                if self.end_log is not None and self.store.last_log >= self.end_log:
                    if now - self.previous >= MAX_LAG_SECONDS:
                        raise Interrupted("Final heartbeat exceeded the latency bound")
                    self.stop.set()
                    return
            self.world.update(now - self.previous)
            self.previous = now
            allow_new = self.end_log is None or self.store.last_log < self.end_log - self.drain_window
            self.controllers.pump(allow_new=allow_new)
        except Exception as error:
            self.failure = error
            self.stop.set()
            raise

    def _heartbeat(self):
        while not self.stop.wait(max(0, self.deadline - monotonic())):
            with self.lock:
                try:
                    self._sync(monotonic())
                except Exception as error:
                    print(f"LOGGING INTERRUPTED: {error}", file=sys.stderr)
                    return

    @contextmanager
    def frame(self):
        with self.lock:
            self._sync(monotonic())
            yield self.world

    def __exit__(self, kind, error, trace):
        with self.lock:
            self.stop.set()
        self.thread.join()
        try:
            if kind is None:
                if self.failure:
                    raise Interrupted("Heartbeat failed; restart from last commit") from self.failure
                self.controllers.cancel_unexecuted()
                # Freeze at the last serviced wall time. Persist executed actions
                # before releasing private feedback, then persist acknowledgements.
                self.store.save(recover=True)
                try:
                    self.controllers.drain(self.store)
                except (TimeoutError, RuntimeError) as exc:
                    raise Interrupted(str(exc)) from exc
                self.monitor.report(True)
        finally:
            self.controllers.close()
