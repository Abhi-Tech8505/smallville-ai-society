# Smallville World · Day 7

A local Python 3.12 world simulation with an optional Pygame window and PostgreSQL recovery. The 30 × 20 map uses 32 px tiles inside a 1280 × 688 window. Three test entities accept manual or scripted inputs. No external services other than local PostgreSQL are needed.

![Database-backed desktop demonstration](day7.png)

## Windows setup

Run commands from the project root in PowerShell. The existing .venv already has dependencies. To install in a fresh checkout:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Use an existing PostgreSQL server. The installed Windows service here is PostgreSQL 17 on 127.0.0.1 port 5433. The psql client can be a different version.

```powershell
Get-Service *postgres*
pg_isready -h 127.0.0.1 -p 5433
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit .env locally. Set PGHOST, PGPORT, PGUSER and PGPASSWORD. Environment variables take precedence over file values. Use a role with CREATEDB for the initial setup or have the databases precreated with schema permissions. The role running the simulation needs connection, schema usage and read/write access to the four tables. Keep secrets out of version control and chat. The project is under OneDrive, so prefer process environment variables if file synchronization is a concern.

```powershell
.\.venv\Scripts\python.exe database.py
```

Setup connects to postgres to check and create only smallville_world and smallville_world_test. It applies the ordered, idempotent SQL files under migrations in a transaction per database. CREATE DATABASE is separate. No agent database is opened. Setup reports the host and port. Confirm the expected target before launching.

### Isolated verification cluster on this workstation

An independent cluster created with the installed PostgreSQL 17 binaries uses 127.0.0.1 port 55437 and the private .pg-test/.env file. It is separate from the Windows service and is not installed as a service. This option is specific to the current machine. In a fresh PowerShell session without other PG variables:

```powershell
$env:SMALLVILLE_LOCAL = '1'
$pg = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
$root = Join-Path $env:LOCALAPPDATA 'SmallvilleWorld'
& $pg -D "$root\pg17" status
# Only if stopped
& $pg -D "$root\pg17" -o '-h 127.0.0.1 -p 55437' -l "$root\postgres.log" -w start
```

The databases there are already migrated. To stop just this cluster after closing its clients, run `& $pg -D "$root\pg17" -m fast -w stop`. Use `Remove-Item Env:SMALLVILLE_LOCAL` to return to project .env settings. There is no automatic fallback or copying of records between clusters. A named run belongs to its particular database and cluster.

## Run and restart

```powershell
.\.venv\Scripts\python.exe main.py --run default
# After closing the window, resume that run without graphics
.\.venv\Scripts\python.exe headless.py --run default
# Choose a different name for an independent world
.\.venv\Scripts\python.exe main.py --run second
# Explicit temporary graphics session without database writes
.\.venv\Scripts\python.exe main.py --offline
```

The desktop and headless commands use smallville_world by default. Add --test for smallville_world_test. Stop the console runner with Ctrl+C. A saved pause survives restart. Use the Run button or start headless.py with --resume-at 0. The headless runner imports no Pygame modules. There is no simulated catch-up for time when the process was stopped.

### Controls

| Input | Effect |
|---|---|
| 1, 2, 3 | Select E1, E2, E3 |
| Arrow keys | Move selected entity |
| Right-click | Route via four-way A* to a tile or reachable neighbor of a blocked resource |
| Hover | Inspect the highlighted logical tile and see whether the selected entity can interact |
| C / D | Collect one item / drink water at hovered source |
| I / T | Cycle inventory item / transfer one to hovered adjacent recipient |
| M | Deliver a test greeting to hovered recipient |
| Left-click resource | Debug stock removal without inventory credit |
| Header Run / Pause | Resume or freeze simulation while logging continues |
| G / P | Toggle tile grid / route overlay |
| Esc or close window | Save and exit |

The inspector outlines an available resource in mint and an unavailable one in orange.
Hover the source and press C to add one item to the selected entity's bag, or D to
consume one unit of river water. The entity must be stationary on the source or
one horizontal or vertical tile away. The movement-blocked label refers to walking,
so drinking from the adjacent riverbank is allowed. Left-click only removes stock
for debugging. Resource tiles take priority under overlapping artwork. On meadow
tiles, hovering a visible sprite or river edge selects its logical source. Navigation
and recipient selection use the grid cell under the cursor.

## Architecture

- terrain.py defines deterministic terrain. resources.py owns stock, walkability and renewal. navigation.py supplies Manhattan A* and fractional movement.
- interactions.py owns the World, independent entity positions, occupied tiles, inventories, delivered messages, request IDs and event creation.
- simulation.py advances one tick per active second and 128 fixed movement steps per second. Defaults are seed 41, 08:00 start, 720 seconds per day, sunrise 06:00, sunset 18:00, two hours of twilight and weather changes every 75 seconds. Water, berries, apples and wood renew one unit every 10, 60, 120 and 600 ticks respectively. Rock does not renew.
- rendering.py, atmosphere.py, walker.py, interface.py and main.py draw the map, weather, test sprites, sidebar and controls. build_art.py rebuilds the original PNGs in assets. Rebuilding is optional.
- database.py owns migrations, session locking, the pending event queue and transactions. recovery.py encodes and reconstructs versioned JSON snapshots. runtime.py uses monotonic deadlines independent of FPS. A worker handles heartbeats between frames and while paused. A lock serializes frame access and checkpointing. Late intervals are processed in order. recorded_at reports actual insert time, so a slow system can produce clustered inserts and a delay warning.
- headless.py uses the same Runtime and Store as the persistent window. The imported main.main() entry point without a runtime remains an in-memory harness for the original tests and capture scripts.

### Commit and recovery rules

The first writer creates the run, spawn event and snapshot atomically. A session advisory lock keyed by run name excludes other application writers in the same database. Keep a direct PostgreSQL session. Another process can write a different run. Each heartbeat inserts the pending events and one compact log, and replaces the latest snapshot in one transaction. The pending queue is independent of the 80-event UI history. No automatic event pruning occurs. Clean shutdown also checkpoints fractional progress without adding a heartbeat.

The snapshot stores the map and renewal settings, quantities in map order, ordered countdowns, entity IDs and positions, inventories, inboxes, consumption, destination, facing, speed, remaining path and step fraction, cycle settings, tick, phase, accumulator, pause flag, weather, RNG state, event counter and accepted request IDs. The most recent 80 events are read back from SQL. UI toggles, held keys, hover and active selection are session-local.

A failed connection, lost writer or failed commit stops the persistent runner with an explicit error. Verify PostgreSQL availability and settings, then restart with the same run ID. Only committed work is recoverable. Normally up to one heartbeat of changes may be lost after abrupt failure, longer during I/O stalls. Offline gaps have no fabricated logs. Event and log numbers continue from the committed state. There is no automatic reconnection, retention job, failover or remote backup. Long runs grow event/log tables and accepted-ID sets. Back up the database separately.

## Schema

See [001_world.sql](migrations/001_world.sql). All child tables reference simulation_runs. IDs are scoped to run_id.

| Table | Key | Contents |
|---|---|---|
| simulation_runs | run_id | Stable text name and creation timestamp |
| world_state | run_id | Latest versioned JSONB snapshot, last_log_id and saved_at |
| world_logs | run_id, log_id | Actual timestamp, tick, day, world_time, paused, weather and last_event |
| world_events | run_id, event_id | Timestamp, tick, day, world_time, action, actor and detail |

Example read-only checks in the selected world database:

```sql
SELECT run_id, last_log_id, state->>'tick' AS tick, saved_at FROM world_state;
SELECT run_id, count(*), min(log_id), max(log_id), count(*) FILTER (WHERE paused)
FROM world_logs GROUP BY run_id;
SELECT event_id, tick, day, world_time, actor, action, detail
FROM world_events WHERE run_id='default' ORDER BY event_id DESC LIMIT 20;
```

## Python interfaces

Coordinates use zero-based (column, row). Display coordinates start at one. This in-memory example requires no database or display.

```python
from interactions import World
from resources import ResourceManager
from terrain import make_map

world = World(ResourceManager(make_map()))
view = world.observe("E1", radius=3)
print(view["position"], view["resources"], view["entities"], view["walkable"])
pickup = world.interact("demo-1", "E1", "collect", (2, 15), amount=1)
print(pickup.success, pickup.reason, pickup.changes, pickup.events)
world.interact("demo-2", "E3", "drink", (12, 10))
world.entities["E1"].movement.navigate((4, 12))
world.update(2)
world.interact("demo-3", "E1", "transfer", "E2", item="Berry", amount=1)
world.interact("demo-4", "E1", "message", "E3", text="Hello")
```

Use one unique request ID per intended action. Retry the same action with the same ID. Successful IDs are rejected on reuse, including after recovery. Physical interactions require stationary participants within one cardinal step. Messages can reach any other entity in the world.

For real-time persistence, use the frame lock for each short command and let Runtime advance time. Do not manually call world.update inside a live runtime.

```python
from database import Store
from runtime import Runtime

with Store("example", test=True) as store, Runtime(store) as runtime:
    with runtime.frame() as world:
        print(world.observe("E1"))
        print(world.interact("example-1", "E1", "collect", (2, 15)))
    runtime.stop.wait(2)
```

## Tests and performance

```powershell
# Run offline tests. Database tests are skipped unless opted in.
.\.venv\Scripts\python.exe -m unittest -v
# After setup, include PostgreSQL tests
$env:SMALLVILLE_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m unittest -v
# Accelerated 86,400 simulated seconds with restart and independent control
.\.venv\Scripts\python.exe soak.py
# Real seconds with a scheduled pause, using a fresh run
$run = 'realtime-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe headless.py --test --run $run --seconds 120 --pause-at 30.5 --resume-at 50.5
# Native 180-frame interval benchmark with scripted interactions
.\.venv\Scripts\python.exe -c "from capture import capture; capture(7)"
```

The integration tests create unique runs and retain records in smallville_world_test. They exercise process exclusion, abrupt exit inside a transaction, rollback, disconnection, recovery, duplicate rejection, event overflow and paused logging. soak.py commits hourly simulation checkpoints without synthetic real-time logs. It covers 120 compressed world days. The time-limited real runner measures wall-clock heartbeats separately. OS scheduling can shift pause boundaries by fractions of a second. Neither benchmark demonstrates 24 hours of real uptime.
