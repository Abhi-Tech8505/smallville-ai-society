"""Recompute Stage 3C behavior and restart evidence from read-only Stage 3B data."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / ".pg-test/phase42-stage3-7d25b979fe8e"
FAILED = "604cd1bac9a44f46b1d66588fd001f34"


def rows(name):
    return [json.loads(line) for line in (HISTORY / (name + ".jsonl")).read_text(encoding="utf8").splitlines()]


def main(output):
    actions = rows("actions")
    statuses = rows("status")
    dispatch = next(row for row in rows("transport") if row["request_id"] == FAILED)
    outage = next(row for row in statuses if row["agent"] == "agent_1" and row["tick"] == 3484
                  and row["status"] == "Offline")
    # Stage 3B instrumented response validation and timing, without content.
    malformed = [row for row in rows("shivmurti-ollama") if row.get("valid_choice") is False]
    state = json.loads((HISTORY / "final.json").read_text(encoding="utf8"))
    result = dict(failed_dispatch=dispatch, child_error=outage, invalid_responses=malformed,
                  next_statuses=[row for row in statuses if row["agent"] == "agent_1"
                                 and 3484 < row["tick"] <= 3497],
                  failed_request_completed=FAILED in state["completed"],
                  failed_request_in_actions=any(r["request_id"] == FAILED for r in actions),
                  movement={})
    load_dotenv(ROOT / ".pg-test/.env",override=True,interpolate=False)
    with psycopg.connect(host="127.0.0.1",port=55437,dbname="p42s3_qwen_7d25b979fe8e",
                         connect_timeout=5,options="-c default_transaction_read_only=on") as db:
        result["failed_request_receipts"] = db.execute(
            "select count(*) from completed_turns where turn_id=%s",(FAILED,)).fetchone()[0]
        result["private_sessions"] = [
            dict(session=str(run), receipts=count, started=start.astimezone(timezone.utc).isoformat(),
                 ended=end.astimezone(timezone.utc).isoformat() if end else None)
            for run,count,start,end in db.execute(
                """select r.run_id,count(t.turn_id),r.started_at,r.ended_at
                   from simulation_runs r left join completed_turns t on t.run_id=r.run_id
                   group by r.run_id order by r.started_at""")]
    for agent in ("agent_1","agent_2"):
        good = [r for r in actions if r["agent_id"] == agent and r["feedback"]["success"]]
        moves = [r for r in good if r["action"] == "move"]
        edges = [(tuple(r["before"]["position"]),tuple(r["target"])) for r in moves]
        counts = Counter(edges)
        loops = {n: sum(edges[i][0] == edges[i+n-1][1] and
                        all(edges[j][1] == edges[j+1][0] for j in range(i,i+n-1))
                        for i in range(len(edges)-n+1)) for n in range(2,17)}
        result["movement"][agent] = dict(moves=len(edges),distinct_directed_edges=len(counts),
            most_frequent_edges=[dict(origin=a,target=b,uses=n) for (a,b),n in counts.most_common(10)],
            overlapping_closed_move_windows=loops,
            low_hunger_meals=[dict(tick=r["tick"],item=r["item"],hunger=r["before"]["hunger"],
                                   effective_relief=r["before"]["hunger"]-r["after"]["hunger"])
                              for r in good if r["action"]=="eat" and r["before"]["hunger"]<2])
    output.write_text(json.dumps(result,indent=2),encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
