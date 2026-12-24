"""Local real-time runner. Does not import Pygame."""
import argparse
import sys
from time import monotonic

import psycopg

from database import Store, WriterBusy
from runtime import Runtime, Interrupted
from automation import BASIC_AUTO, MANUAL


def serve(run, test=False, seconds=None, pause_at=None, resume_at=None, auto=(), manual=(), population="llama"):
    with Store(run, test, configured=True, population="demo" if auto or manual else population) as store:
        for actor in auto:
            store.world.set_mode(actor,BASIC_AUTO)
        for actor in manual:
            store.world.set_mode(actor,MANUAL)
        print(store.database, run, "starting at", store.world.clock.tick,
              "last log",store.last_log,flush=True)
        with Runtime(store) as runtime:
            start = runtime.previous
            try:
                for when, command in [(pause_at,store.world.clock.pause),
                                      (resume_at,store.world.clock.run)]:
                    if when is not None:
                        if runtime.stop.wait(max(0,start+when-monotonic())):
                            break
                        with runtime.frame():
                            command()
                runtime.stop.wait(None if seconds is None else max(0,start+seconds-monotonic()))
            except KeyboardInterrupt:
                print("Stopping at operator request")
        print("Elapsed",round(monotonic()-start,3),"s; tick",store.world.clock.tick,
              "last log",store.last_log)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",default="default")
    parser.add_argument("--population", choices=("duo","qwen","llama","demo","empty"),default="duo")
    parser.add_argument("--test",action="store_true")
    parser.add_argument("--seconds",type=int)
    parser.add_argument("--pause-at",type=float)
    parser.add_argument("--resume-at",type=float)
    for name in ("auto","manual"):
        parser.add_argument("--"+name,nargs="+",choices=("E1","E2","E3"),default=())
    args = parser.parse_args()
    if set(args.auto) & set(args.manual):
        parser.error("Select only one mode per character")
    times = [n for n in (args.pause_at,args.resume_at,args.seconds) if n is not None]
    if times != sorted(times) or any(n < 0 for n in times):
        parser.error("Use nonnegative pause, resume and end times in order")
    try:
        serve(**vars(args))
    except (psycopg.Error, Interrupted, WriterBusy, ValueError) as exc:
        print(f"LOGGING INTERRUPTED: {exc}",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
