"""Process counters sampled at status intervals, never per frame."""
import json
import os
from time import monotonic, process_time


def memory_mb():
    if os.name == "nt":
        import ctypes as ct
        class Counters(ct.Structure):
            _fields_ = [("cb",ct.c_ulong),("faults",ct.c_ulong),("peak",ct.c_size_t),
                        ("rss",ct.c_size_t),("rest",ct.c_size_t*6)]
        data = Counters()
        data.cb = ct.sizeof(data)
        if ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(-1),
                                               ct.byref(data),data.cb):
            return round(data.rss/1048576,2)
    elif os.path.exists("/proc/self/statm"):
        with open("/proc/self/statm") as f:
            return round(int(f.read().split()[1])*os.sysconf("SC_PAGE_SIZE")/1048576,2)


class Monitor:
    def __init__(self,store):
        self.store = store
        self.start = self.last = monotonic()
        self.cpu = process_time()
        self.tick = store.world.clock.tick
        self.frames = 0
        self.missed = 0

    def report(self, force=False):
        s = self.store
        now = monotonic()
        dt = now-self.last
        if not force and dt < s.policy["status_seconds"]:
            return
        cpu = process_time()
        c = s.world.clock
        print(json.dumps(dict(run=s.run_id,uptime=round(now-self.start,3),
            cpu_pct=round(100*(cpu-self.cpu)/dt,2),ram_mb=memory_mb(),tick=c.tick,
            tps=round((c.tick-self.tick)/dt,2),fps=round(self.frames/dt,2) if self.frames else None,
            db_bytes=s.db_bytes,write_ms=s.write_ms,log=s.last_log,heartbeat=s.last_heartbeat,
            checkpoint=s.last_checkpoint,restarts=s.restarts,reconnections=s.recoveries,
            errors=s.errors,missed=self.missed,weather=c.weather,season=getattr(c,"active_season","legacy"),
            day=c.day,clock=c.world_time)),flush=True)
        self.cpu,self.tick,self.last,self.frames = cpu,c.tick,now,0
