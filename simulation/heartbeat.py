"""Monotonic, one-second heartbeat independent of inference."""
import time
from threading import Event, Thread

class Heartbeat:
    def __init__(self, callback, interval=1.0):
        self.callback, self.interval = callback, interval
        self.stop_event = Event()
        self.thread = None
        self.tick = 0

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = Thread(target=self._run, name="starsh-heartbeat", daemon=True)
        self.thread.start()

    def _run(self):
        deadline = time.monotonic() + self.interval
        while not self.stop_event.wait(max(0, deadline - time.monotonic())):
            self.tick += 1
            self.callback(self.tick)
            deadline += self.interval

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
