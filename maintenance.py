"""Backup and explicit, run-scoped heartbeat retention. No background deletion."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess

from database import TEST, LIVE, connect
from environment import config


def backup(db):
    name = db.info.dbname
    folder = Path("backups") / name
    folder.mkdir(exist_ok=True,parents=True)
    path = folder / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".dump")
    pending = path.with_suffix(".partial")
    env = dict(os.environ,PGHOST=db.info.host,PGPORT=str(db.info.port),PGUSER=db.info.user)
    subprocess.run(["pg_dump","-w","-Fc","--lock-wait-timeout=3000","-f",str(pending),name],
                   env=env,check=True)
    subprocess.run(["pg_restore","--list",str(pending)],stdout=subprocess.DEVNULL,check=True)
    pending.rename(path)
    print("Archive catalog verified",path)


def retain(db,run,apply):
    days = config()["operations"]["retention_days"]
    if not days or not run:
        raise ValueError("Set retention_days and specify --run first")
    with db.transaction():
        if not db.execute("SELECT pg_try_advisory_xact_lock(2600,1)").fetchone()[0]:
            raise RuntimeError("Active database writers. Maintenance cancelled.")
        if not db.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,7))",(run,)).fetchone()[0]:
            raise RuntimeError("Run busy")
        where = " WHERE run_id=%s AND recorded_at < now()-make_interval(days=>%s)"
        if apply:
            print("Deleted heartbeats",db.execute("DELETE FROM world_logs"+where,(run,days)).rowcount)
        else:
            print("Eligible heartbeats",db.execute("SELECT count(*) FROM world_logs"+where,(run,days)).fetchone()[0])


def audit(db,run):
    if not run:
        raise ValueError("Specify --run")
    row = db.execute("""WITH samples AS (
        SELECT log_id,paused,extract(epoch FROM recorded_at -
          lag(recorded_at) OVER (ORDER BY log_id)) AS dt
        FROM world_logs WHERE run_id=%s)
        SELECT count(*),count(*)-count(DISTINCT log_id),
               max(log_id)-min(log_id)+1-count(DISTINCT log_id),
               count(*) FILTER (WHERE paused),min(dt),avg(dt),max(dt),
               count(*) FILTER (WHERE dt > 1.5),pg_database_size(current_database())
        FROM samples""",(run,)).fetchone()
    print(dict(zip(("rows","duplicates","internal_id_gaps","paused","min_s","mean_s",
                    "max_s","gaps_over_1.5s","db_bytes"),row)))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action",choices=("backup","retain","audit"))
    p.add_argument("--test",action="store_true")
    p.add_argument("--run")
    p.add_argument("--apply",action="store_true")
    args = p.parse_args()
    with connect(TEST if args.test else LIVE) as db:
        if args.action=="backup":
            backup(db)
        elif args.action=="audit":
            audit(db,args.run)
        else:
            retain(db,args.run,args.apply)
