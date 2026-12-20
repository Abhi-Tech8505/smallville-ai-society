# Smallville World · Phase 2.5

A local Python 3.12 world simulation with an optional Pygame window and PostgreSQL recovery. The 30 × 20 map uses 32 px tiles inside a 1280 × 688 window. Three test entities accept manual or scripted inputs. No external services other than local PostgreSQL are needed.

![Mature berry and grain plots by the river](phase25_mature.png)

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
| C / D | Collect nearby resources / drink from adjacent water, no hover required |
| K | Open or close crafting for the selected character |
| B | Open or close construction. Choose a blueprint with [ or ] or click its row |
| Left-click map in construction | Build at the previewed location. This replaces debug stock removal while building |
| I / J over a nearby chest | Cycle carried items / deposit one |
| O / L over a nearby chest | Cycle stored items / withdraw one |
| [ and ] / Enter | Browse recipes / craft one item while the menu is open |
| Shift+C / Shift+D | Require the exact hovered source |
| I / T | Cycle inventory item / transfer one to hovered adjacent recipient |
| E | Eat one selected apple, berry or grain from the inventory |
| F | Toggle farming. While open, left-click plants instead of removing debug stock |
| S in farming | Gather seed from a hovered adjacent berry bush or wild meadow |
| [ or ] in farming | Choose Berry or Grain. Clicking the crop card also works |
| W / H in farming | Water / harvest the hovered adjacent plot |
| R | Start resting while stationary or stop resting |
| Tab | Switch between selected character vitals and terrain counts |
| M | Deliver a test greeting to hovered recipient |
| Left-click resource | Debug stock removal without inventory credit |
| Header Run / Pause | Resume or freeze simulation while logging continues |
| G / P | Toggle tile grid / route overlay |
| Esc or close window | Save and exit |

Gold marks the selected entity and inventory slot. Mint corners mark accessible
resources and blue corners mark available water. Orange marks an unavailable hovered
tile. Press C or D while stationary. A valid hovered source takes priority, followed
by the current tile, then north, west, east and south. D only considers water.
The selected entity must be on the source or
one horizontal or vertical tile away. The movement-blocked label refers to walking,
so drinking from the adjacent riverbank is allowed. Left-click only removes stock
for debugging. Resource tiles take priority under overlapping artwork. On meadow
tiles, hovering a visible sprite or river edge selects its logical source. Navigation
and recipient selection use the grid cell under the cursor.

## Inventory and crafting

Click **K Crafting** or press **K**. Select a row with the mouse or bracket keys,
then click the craft button or press **Enter**. Ingredient numbers show available
stock followed by the required quantity. The menu displays how many of each item
the selected character owns and updates while the simulation runs. Use 1–3 to
change characters. The menu does not pause time. Press K or click X to close it.

| Item | Stone | Wood | Use |
|---|---:|---:|---|
| Stone Axe | 2 | 2 | Up to two wood per collection |
| Stone Pickaxe | 3 | 2 | Up to two stone per collection |
| Wooden Spear | 1 | 3 | Inventory and transfer only |
| Campfire Kit | 2 | 3 | Build one campfire |

Crafting requires a stationary, conscious character who is not resting and a
running world. One request makes one item. The selected character pays the entire
cost. Missing ingredients or duplicate requests never remove inventory. Successful
crafts are logged as `craft`. Rejections follow the existing interaction rules.
Use I to select a crafted item and T to transfer it. No equipment slot is needed.
The strongest matching tool in the collector's inventory applies automatically.
Bonuses do not stack. Tools do not wear out.

The UI calls the legacy inventory key `Log` **Wood**. Recipes use that same key.
The registry in `crafting.py` accepts ordered Recipe definitions. Pass a sequence
as `World(..., recipes=...)` to override it. New checkpoints include this ordered
registry in the existing version 2 JSON snapshot. Older snapshots use the defaults.
Raw and crafted items share the same inventory and PostgreSQL transaction.

```python
from interactions import World
from resources import ResourceManager

# A small headless example with adjacent wood and stone sources.
world = World(ResourceManager([["Woodland", "Meadow", "Rock"]]), [(1, 0)])
world.interact("logs", "E1", "collect", (0, 0), amount=2)
world.interact("stone", "E1", "collect", (2, 0), amount=2)
if world.craft_reason("E1", "Stone Axe") is None:
    result = world.interact("make-axe", "E1", "craft", item="Stone Axe")
    print(result.success, result.changes)
world.interact("chop", "E1", "collect", (0, 0))
print(world.observe("E1")["inventory"])
```

Omitting `amount` enables tool yield at the energy cost of one collection. The
source loses exactly the quantity credited, capped by available stock. Supplying
an explicit amount requests that exact quantity at the original per-unit cost.

## Farming and food

Start with E1. Open **F** and hover the berry bush immediately west of E1.
Press **S** for one Berry Seed at the cost of one bush stock. Hover empty
meadow north of E1 and press **S** for one Grain Seed. Each wild meadow tile
can supply grain seed only once across all characters and restarts. No seeds
or farms are supplied on spawn.

Move to the river and hover water. Press **Shift+C** four times to carry
four units of water from that river tile. Drinking with **D** is separate.
Choose a crop and click a green adjacent tile to spend one matching seed.
Repeat on a different tile for the second crop. Hover each plot and press
**W** twice. Use **H** on each mature crop, then **I** and **E** to eat.

Each farm action costs 2% of maximum energy. Stand still and awake one
cardinal step from the target. Occupied tiles, reserved steps, structures
and natural resources cannot be planted. Plots remain walkable. Construction
can replace harvested plots, and replanting starts fresh with dry soil.

| Crop | Seeded | Sprouting | Growing | Mature | Harvest |
|---|---|---|---|---|---|
| Berry | 0–5 | 6–11 | 12–17 | 18 | 3 berries + 2 Berry Seeds |
| Grain | 0–7 | 8–15 | 16–23 | 24 | 4 grain + 2 Grain Seeds |

Each wet simulation tick consumes one moisture and adds one growth point.
Dry crops wait indefinitely. Watering spends one inventory Water for up to
12 moisture. Rain adds two before growth, capped at 24. Pause freezes both.
Harvested plots remain visible until reused. Adjust defaults with
`World(..., farm=Farm(FarmRules(grain_ticks=36)))` from `farming.py`.

### Headless farming example

```python
from interactions import World
from resources import ResourceManager
from terrain import make_map

world = World(ResourceManager(make_map()))
site = (3, 14)
world.interact("seed-1", "E1", "forage", site)
if world.farm_reason("E1", "plant", site, "Grain") is None:
    world.interact("plant-1", "E1", "plant", site, item="Grain")
world.entities["E1"].movement.navigate((5, 15))
world.update(1)
world.interact("fill-1", "E1", "collect", (6, 15), amount=2)
world.entities["E1"].movement.navigate((3, 15))
world.update(1)
world.interact("water-1", "E1", "water", site)
world.interact("water-2", "E1", "water", site)
world.update(24)
print(world.observe("E1")["plots"])
result = world.interact("harvest-1", "E1", "harvest", site)
print(result.success, result.changes)
```

Use a unique ID per operation. The PostgreSQL runtime saves farm rules, used
wild seed locations, plots, inventory and completed requests in the existing
snapshot. Older snapshots load with empty farming state. The event stream
records forage, plant, water, maturity and harvest. Only the transition to
maturity emits a growth event. `farm_menu.py` contains the original cached
pixel sprites and interactive previews. `test_farming.py` covers the rules
and database recovery.

## Construction and shared storage

New worlds start without structures. Stop moving and resting, open **B** and
hover one tile north, east, south or west of the selected character. Green
means ready to build. Red shows a rejected placement with a reason. A click
checks the full footprint again, including occupied tiles and pending steps.
Construction and storage require a running world and a conscious character.

| Blueprint | Cost | Effect |
|---|---|---|
| Campfire | 1 Campfire Kit | Blocks movement. Warmth adds 50% of base rest recovery within two cardinal steps |
| Basic Shelter | 6 Wood, 2 Stone | Walk onto the shelter and press R for double rest recovery |
| Wooden Bridge | 5 Wood | A flat price covers the straight span of river to a walkable opposite bank |
| Storage Chest | 3 Wood, 1 Stone | Blocks movement. Any adjacent character may store or retrieve raw or crafted items |

Land structures require clear meadow. For a bridge, stand on the bank and click
the first water tile. The deck immediately supports movement and routing while
retaining the underlying river resource. Warmth and shelter combine for 2.5×
base recovery during rest. Multiple fires do not stack. Chests have no capacity limit.

`construction.py` defines the ordered blueprint registry, footprint validation
and storage rules. Supply `World(..., blueprints=...)` to customize costs.
`build_menu.py` draws the menu, preview and cached original pixel art.
For example, with E1 beside an empty meadow at (4, 15) and enough inventory,
use a fresh request ID for each action and reuse it only for retries.

```python
site = (4, 15)
plan = world.build_preview("E1", "Storage Chest", site)
if plan.reason is None:
    result = world.interact("chest-1", "E1", "build", site, item="Storage Chest")
    if result.success:
        world.interact("store-1", "E1", "deposit", site, item="Log", amount=1)
        world.interact("take-1", "E1", "withdraw", site, item="Log", amount=1)
```

The version 2 snapshot stores blueprint costs, footprints, builders, orientation
and chest contents. Recovery reinstalls footprints before placing characters so
a save taken mid-crossing is valid. Older saves default to an empty structure
list and the standard blueprints. The existing PostgreSQL transaction records
build, deposit, withdraw and warmth or shelter changes alongside the snapshot.

## Character survival

Each character has separate needs. Select a character with 1, 2 or 3. Press C to collect
fruit, I to select an inventory item and E to eat it. Drink from the river with D.
Resting continues until R is pressed again, even at full energy. A resting character
cannot move or initiate other interactions. Hunger and thirst keep increasing during
rest. Pause freezes all survival progression and blocks actions.

| Bar | Start | Meaning on the default 0–100 scale | Change per active simulation second or action |
|---|---:|---|---|
| Hunger | 20 | 0 full, 100 starving | +0.125/s, apple −25, berry −10, grain −15 |
| Thirst | 25 | 0 hydrated, 100 dehydrated | +0.25/s, drink −30 per unit |
| Energy | 100 | 0 exhausted, 100 rested | −1 per completed tile, −2 per item collected, −1 per item transferred, +2/s resting |
| Health | 100 | 0 incapacitated, 100 healthy | −0.125/s for prolonged hunger and −0.25/s for prolonged thirst |

Each need at or above 80 has its own 60-tick grace period. Penalties start on
the 61st consecutive severe tick and stack. Relief below 80 resets that need's timer.
Energy and health warn at 20 or below. Energy bottoms out at zero without blocking
access to food or water. Zero health cancels the route and rest, blocks movement
and interactions, and leaves the character occupying its last completed tile.
There is no automatic healing, revival or automatic action selection.

Defaults live in survival.py. SurvivalRules.maximum sets the scale. Thresholds,
starting needs, costs, relief and rates are percentages of that maximum.
Timers count active simulation seconds. For a new headless world:

```python
from interactions import World
from resources import ResourceManager
from survival import SurvivalRules
from terrain import make_map

world = World(ResourceManager(make_map()), rules=SurvivalRules(grace_seconds=90))
world.interact("pick", "E1", "collect", nearby=True)
world.interact("snack", "E1", "eat", item="Berry")
world.interact("rest", "E1", "rest")
world.update(10)
world.interact("wake", "E1", "rest")
print(world.observe("E1")["survival"])
```

The world records actions, critical thresholds, damage onset, full recovery of
energy and incapacitation. Normal per-second attribute changes live in the state
snapshot. Version 2 snapshots store rules, four values, rest state and both timers.
Version 1 saves receive initial values on load with no retroactive damage. The next
checkpoint writes version 2 in the existing JSONB column. No SQL migration is needed.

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

For proximity targeting without a display, call `world.accessible_resources("E1")`
or `world.resource_target("E3", "drink")` to preview. Use
`world.interact("pickup-2", "E1", "collect", nearby=True)` or
`world.interact("drink-2", "E3", "drink", nearby=True)` to act. With
`nearby=True`, a supplied tile is a preference. Explicit targeting remains the default.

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
