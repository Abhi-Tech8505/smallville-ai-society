# Smallville World

A local Python 3.12 world simulation with an optional Pygame window and PostgreSQL recovery. The 30 × 20 map uses 32 px tiles inside a 1280 × 688 logical window.

## Phase 4 local Qwen and Llama

Fresh GUI and headless CLI runs default to `--population duo`. Shivmurti
(`agent_1`, Q1, qwen2.5:1.5b) and Indrajeet (`agent_2`, L1, llama3.2:1b)
have separate external controllers. Existing saved runs keep their population.
Choose a new run ID for a two-agent world. Use `--population qwen` or
`--population llama` to isolate a provider.

![Two registered agents in Smallville](phase4_duo.png)

Complete the world and Llama setup below. For Qwen, use the imported Starsh
runtime from revision `b778261` under `agents/shivmurti/starsh_ai`. Its README
describes the upstream standalone world. For Smallville use the following
PowerShell commands from the world root. Use a new database with pgvector
available, owned by a dedicated role with schema creation privileges.
Install the vector extension as administrator first if necessary.

```powershell
py -3.12 -m venv agents\shivmurti\.venv
agents\shivmurti\.venv\Scripts\python.exe -m pip install -r agents\shivmurti\starsh_ai\requirements.txt
ollama pull qwen2.5:1.5b
# Example for a local PostgreSQL server with a provisioned qwen_role
createdb -h localhost -p 5432 -U postgres -O qwen_role phase4_qwen
psql -h localhost -p 5432 -U postgres -d phase4_qwen -c "CREATE EXTENSION IF NOT EXISTS vector"
$cred = Get-Credential -UserName qwen_role -Message "Private Qwen database"
$env:QWEN_DATABASE_URL = "postgresql://qwen_role:$([uri]::EscapeDataString($cred.GetNetworkCredential().Password))@localhost:5432/phase4_qwen"
.\.venv\Scripts\python.exe main.py --population duo --run first-duo
.\.venv\Scripts\python.exe headless.py --population duo --run first-duo --seconds 60
```

Close the GUI before resuming the same run in headless mode. Keep credentials
in the environment or ignored world .env. Use separate private databases per
experiment to avoid sharing history across runs. N or number keys select
the monitored character. V toggles the event log and decisions. I cycles items.

Each worker uses its own interpreter and communicates with the controller via
JSON lines. Qwen's planner ranks needs, and Ollama selects one of the current
legal actions using constrained JSON. No model has a direct world connection.
The world revalidates identity, age, inventory, routes and stock. A wait consumes
only a request ID. Movement finishes on arrival or interruption. The Qwen
worker initializes its private schema on connection and records confirmed
outcomes, observations, plans, embedded facts and periodic or failure reflections.
World checkpoints hold undelivered results until acknowledged. After interruption
only feedback is redelivered, keyed by the original request. Pending actions
from the upstream standalone runner require manual reconciliation in that
world before using its database. Prefer a fresh private database.
Offline mode skips durable world checkpoints but still uses the model databases.

Run the world tests with `python -m unittest discover` in the world environment.
For Qwen use the following from the root. Set TEST_DATABASE_URL only to an
isolated fourth database for the upstream database tests.

```powershell
Push-Location agents\shivmurti
$env:PYTHONPATH = "$PWD;$PWD\starsh_ai"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
Remove-Item Env:PYTHONPATH
Pop-Location
```

## Phase 3 local Llama controller

The explicit llama population registers Indrajeet alone (`agent_2` mapped to `L1`). Existing run IDs
restore their saved population and control modes. Use a fresh run ID to try Llama.
No migrations or automatic conversions of saved characters are necessary.

![One local Llama character in the running window](phase3_llama.png)

### Setup

Complete the world setup below. Use Python 3.12 and a second virtual environment
for the worker. From the repository root run these PowerShell commands.

```powershell
py -3.12 -m venv agents\indarjeet\.venv
agents\indarjeet\.venv\Scripts\python.exe -m pip install -r agents\indarjeet\requirements.txt
ollama pull llama3.2:1b
ollama pull all-minilm
ollama list
```

Start Ollama locally. Set `OLLAMA_HOST` for a nondefault endpoint. These commands
use the configured Ollama model directory. A custom cache requires `OLLAMA_MODELS`
in the server's environment before starting it.

Create a **dedicated empty agent database** with pgvector available, e.g.
`createdb -h localhost -p 5432 -U postgres phase3_llama`. Use a role that can create
the vector extension or have an administrator install it first. Set these variables
in the launching shell, separately from the world's `PG*` settings.

```powershell
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "5432"
$env:DB_NAME = "phase3_llama"
$env:DB_USER = "agent_role"
$env:DB_PASSWORD = (Get-Credential -UserName $env:DB_USER -Message "Private database").GetNetworkCredential().Password
.\.venv\Scripts\python.exe main.py --population llama --run llama-first
# Resume the same run after closing the window
.\.venv\Scripts\python.exe headless.py --population llama --run llama-first --seconds 60
# Other populations, selected only on first creation
.\.venv\Scripts\python.exe main.py --population empty --run empty-first
.\.venv\Scripts\python.exe main.py --population demo --run demo-first
```

Each private database holds the agent's `state` and `memories` tables. Use distinct
databases for independent experiments. Reusing one shares memories across runs.
The worker restores reflection goals and plan. Only the world checkpoint restores
physical state. World and agent writes commit independently, so a crash can
leave private memories ahead of or behind a world checkpoint. Stopping the app
discards unexecuted requests. Agent failures show Offline and retry after ten
seconds. Survival runs until the world is paused. The model never falls back to
Basic Auto. `--offline` disables world persistence only. Use `--offline --population
empty` or `--offline --population demo` to avoid all database and model calls.

### Contract and future providers

`registry.new_world` creates a population. `World(resources)` creates no entities.
`World.demo(resources)` supplies the old fixtures. Low-level `Store(test=True)`
defaults to demo fixtures unless given an explicit population. The CLI always
passes an explicit population. Select with 1-9 or cycle with N. V displays
events, Tab displays terrain, and I cycles inventory. Manual commands and A
apply only to unowned fixtures. Model explanations are unverified text.
The result line and event log reflect actual execution.

`contract.observe(world, registration)` returns JSON-compatible identity,
observation and request IDs, time, tick, zero-based position, survival values,
inventory, local terrain, nearby resources, visible entities, messages, movement,
rest, previous outcome and a list of legal action dictionaries. Worker input is
one JSON object per line containing `observe` and `model`. Reply with `command`
and optional `memories` (retrieved IDs). Copy one legal dictionary unchanged and
add its agent, observation and request IDs. For example, using illustrative IDs:

```json
{"command":{"agent_id":"agent_2","observation_id":"o","request_id":"r","action":"collect","target":[2,15],"item":"Berry","reason":"Gather food"},"memories":[]}
```

Move targets a walkable neighbor or an offered resource approach using A*. Collect and drink target resources
at distance 0 or 1. Eat specifies an item. Rest starts or ends a stationary
rest. Talk sends a message to a visible entity. Share transfers one inventory
unit to an adjacent recipient. No action has a duration argument in this version.
The worker receives a second packet with `feedback` and acknowledges with
`{"saved":[1,2,3]}` or returns `{"error":"reason"}`. The worker receives navigation feedback on arrival or blockage.
Only the locked runtime or local frame loop executes commands. Replies expire
after 25 real seconds or 25 simulation ticks. High speed can therefore invalidate
slow decisions. The default registration minimum is two real seconds.

For Shivmurti's future provider, add its trusted folder to `controllers.PROVIDERS`,
with an isolated `.venv` and `world_worker.py` implementing this protocol. Give
it distinct private storage and credentials. Pass its own stable IDs, display
name, provider key, model and interval to `registry.Registration`. Call
`registry.bind(world, registration, free_position)` during creation or under
`Runtime.frame()`. Update the population factory only if it should be present
in new sessions. Set `registration.active = False` to suspend decisions and retain
the body. Explicit `registry.unregister(world, id)` removes the body and its
inventory. No Qwen adapter or identity ships with this version.

Run `python -m unittest test_external` for world contract tests. From
`agents/indarjeet`, run `.\.venv\Scripts\python.exe -m pytest -q` for isolated
unit tests. To exercise real inference, point DB_NAME at a separate disposable
agent database and run `python verify_llama.py` from the root. This deliberately
tests an unreachable endpoint first and then reconnects. It prints actual and
expected actions separately and checks coverage and state changes. Model choices
can vary with context. It does not write to the Smallville database.

## Phase 3.1 survival and observation

![Agent monitor in the running application](phase31_llama.png)

The simulation still owns positions, resources, inventory, vitals and time.
The worker uses the existing Ollama model and private pgvector store. No
training or weight updates occur.

### How one decision works

1. The world supplies current vitals, previous execution feedback, legal
   actions, and sightings within six Manhattan steps. It retains up to 64
   food and water locations with last observed stock and tick. A* can offer
   an approach to the closest known reachable source in each category.
   A route does not grant food or water. Collection, eating and drinking each
   require their own validated decision.
2. The worker computes an attention goal from normalized hunger, thirst and
   exhaustion. At 60% it starts attending to a need. It normally continues
   until the need falls below 45% (25% exhaustion). A competing need at
   70% with a lead over ten points can interrupt. World critical thresholds
   take priority, and a failure releases the preference for the previous goal.
3. The worker retrieves up to three private memories for the goal, position and
   prior outcome. It distinguishes immediately edible inventory from supplies,
   drinking from storing water, and exploration from revisiting a recent tile.
   The previous rejected command is omitted for one turn when alternatives
   exist. Ollama chooses an exact option under a JSON schema. Goal selection
   and option labeling are deterministic. The system does not override an
   unhelpful model choice with a survival action.
4. The runtime validates identity, request, observation age, occupancy and
   resources again. A route counts as successful only when movement finishes.
   Blocked or interrupted moves count as failures. The worker receives the
   outcome and stores experience alongside discovery and depletion records.

The sidebar shows the current attention goal, decision, result, command
counts, agent's total private memory count and last chat latency.
The counters measure actual execution. A valid action can still be a poor
decision. Connection failures are shown separately. The live worker requests
a 12-second cooldown during exploration, three seconds during active needs,
and up to 30 seconds at the start of rest. These are real-time intervals
subject to the registration minimum. There is no inference while moving.

World checkpoints retain the registration, goal, counters, observed sites
and completed requests. Private state retains the last six movement origins,
a failed option, reflection plan and latest sightings. Identical world
experiences refresh their timestamp. Retention applies only to the latest
128 distinct `world` memories for this identity. Earlier memory categories
and the permanent Smallville event log are separate.

### Verification

Run the suites as described below. To include the agent database retention
test use a **fresh disposable database** named with prefix `p31_memory_`,
set `DB_NAME` to it and set `P31_MEMORY_TEST=1` for the agent pytest process.
The other agent tests do not require an inference service.

Use a separate empty private database with prefix `p31_` and an initialized
`smallville_world_test` for the accelerated benchmark. Configure the local
model and database variables as above. Run from the project root:

```powershell
.\.venv\Scripts\python.exe -u llama_soak.py
```

The benchmark creates a fresh world run ID and keeps the stock survival
settings, starting inventory and health. It advances the world during model
calls, then consumes the remaining simulation ticks until the next observation.
At the default 1x clock, decisions are spaced 450 simulated seconds apart
when all pressures are below 55%, otherwise 90 seconds apart. Intervals are
shortened to hit the exact 15-minute, one-hour, six-hour and 24-hour boundaries.
The run reopens PostgreSQL checkpoints and restarts the private worker between
milestones. It prints model timing, command counts, vitals and memory growth.
It reports incapacitation separately even when the world clock continues.
These measurements do not establish real-time uptime or guarantee survival.

[Final accelerated trace](phase31_benchmark.txt) contains 537 executed decisions
and the recovery checks. Each decision line starts with the end tick of the
observation interval, position, goal, choice and outcome, followed by hunger,
thirst, energy and health. Positions in parentheses are zero-based. The
display's column and row labels start at one. The final run took 519.49 wall
seconds including recovery. A separate tuning trial shared the Ollama service
during part of the benchmark.

## Basic Auto

![All three characters seeking food](basic_auto.png)

New demo fixtures start in **Manual**. Select a character with
**1**, **2** or **3** and press **A** to switch that character between Manual
and Basic Auto. Press **1 A 2 A 3 A** on a new demo world to enable all three.
**V** switches between the roster and live events. The highlighted row shows
the selected character. The sidebar shows each mode and goal, the selected
destination and the latest action. Coordinates in the UI start at 1.

Manual character commands are disabled while Basic Auto owns the character.
Switching modes cancels the remaining route after any step already in flight.
Use R to wake a resting character after taking manual control. Global controls,
including pause, F10 and F11, remain available. Pause freezes decisions,
movement, cooldowns and survival. Only registered external owners can submit model commands.

After database setup, use either shell from the project root with the virtual
environment active. Omit the mode flags to resume the saved modes unchanged.

```powershell
python main.py --population demo --run basic-demo
python headless.py --test --run basic-test --auto E1 E2 E3 --seconds 600
python headless.py --test --run basic-test --manual E2
python soak.py --auto
```

The last command runs a separate accelerated test in the test database using
the shipped clock defaults. It compares a full day with a halfway restart
against an uninterrupted run. It generates no synthetic heartbeats.

### Rules and configuration

`automation.py` contains the controller and validated `AutoRules`. The defaults
below are percentages of the survival scale. Timing uses active simulation
ticks. For example, this creates a temporary world with earlier drinking and
shorter exploration trips.

```python
from automation import AutoRules, BASIC_AUTO, MANUAL
from environment import Calendar, config
from interactions import World
from resources import ResourceManager
from terrain import make_map

world = World.demo(ResourceManager(make_map()), cycle=Calendar(config()),
              auto_rules=AutoRules(thirst=55, radius=3))
world.set_mode("E1", BASIC_AUTO)
world.update(180)
print(world.entities["E1"].control)
world.set_mode("E1", MANUAL)
```

- Thirst and hunger trigger at 60 and stay active until at or below 45.
  Critical needs at 75 come first. Water wins ties. Carried apples, grain
  and berries are eaten before gathering more food.
- At 30 energy or below, rest continues until at least 80. Nearby shelter
  and campfire recovery bonuses are preferred. Critical hunger or thirst can
  interrupt rest if a supply is accessible.
- A breadth-first search ranks reachable interaction tiles by walking distance.
  Existing A* movement routes to the chosen tile. The character checks stock
  again on arrival and uses normal collection, eating, drinking and resting.
- A satisfied Basic Auto character can step aside when an adjacent character
  is waiting for food or water and has no reachable source. This one-step
  move uses normal navigation even with exploration disabled. Manual characters
  stay under player control. A completely blocked exit still requires space.
- With no pressing needs, characters may explore up to four steps every 45
  ticks and sometimes gather nearby supplies. Set radius to zero to disable
  exploration and rest-site travel. A failed search waits eight ticks before
  retrying that need. At most one interaction is issued per character per tick.
- No automatic farming, building, crafting or trade occurs. Blocked or depleted
  supplies can still prevent survival. Incapacitated characters take no actions.

Snapshots include rules, mode, goal, target, active needs, cooldowns, exploration
counter and last action alongside movement, inventory and accepted requests.
The controller reserves request IDs of the form `basic:E1:140`. Do not reuse
these for manual commands. Decisions do not consume weather randomness.

![Environment settings and live preview](phase26_settings.png)

## Window size and fullscreen

Press **F11** to switch immediately between fullscreen on the current monitor
and a resizable window. Drag a window edge or use the maximize button. In
**F10** settings, click **Display** below the preview and choose **Apply**.
Keyboard users can press Up from the first row, use Left or Right and press
Enter. Cancel discards a pending display choice. F11 always acts immediately.

The selected mode is shared by graphical runs on this installation in
`display.local.json`, including offline sessions. It is separate from the world
and PostgreSQL. A missing or unreadable preference starts in windowed mode.
Only the mode persists across launches. Returning from fullscreen restores the
previous window size within the session.

The world and controls use a 1280 × 688 logical canvas. Nearest-neighbor
scaling keeps the pixel art sharp. The scene is centered with unused margins
when the window has a different aspect ratio. Margins ignore mouse clicks.
On very small windows text becomes smaller along with the map. Maximize or
press F11 to improve readability.

## Clock and atmosphere

New graphical and headless runs use [environment.json](environment.json).
New worlds begin at 08:00 in Summer. Time advances independently of the
computer clock at one simulation tick per real second by default. A normal
day lasts 86,400 seconds. The local clock is never sampled for world time
unless you opt in. PostgreSQL timestamps always use real time.

| Time | Lighting |
|---|---|
| 00:00 | Deep midnight, day number advances |
| 05:30 | Dawn |
| 06:00 | Golden morning |
| 09:00 | Natural daylight |
| 12:00 | Bright afternoon |
| 18:00 | Orange evening |
| 19:00 | Moonlit night |

**F10** opens Environment Settings. Click the arrows beside a value or use
Up/Down or Tab to choose a row and Left/Right to adjust it. Preview hour
affects the preview only. The header shows the running world. Pause before
opening the editor to freeze the world. R reloads file defaults into the
draft. Enter or Apply commits the validated draft to the current world.
Escape, Cancel or F10 discards it. An invalid schedule blocks Apply.
The next checkpoint or clean close saves the applied settings. Offline
sessions are temporary. The editor never writes the shared JSON file.

- `time.world_day_real_seconds` accepts 60–31,536,000 whole seconds at 1×.
  The clock uses that duration divided by `simulation_speed` in real seconds.
  Allowed speeds range from 0.01× to 120×. At 10×, 60× and 120× a normal
  day takes 144, 24 and 12 real minutes. Speed scales movement, survival,
  farming and regeneration ticks too. Day length alone changes the calendar.
  Heartbeats continue at real-time speed, including during pause.
- `start_hour` is 0–23 and applies at creation. Enter strictly increasing
  HH:MM values from dawn through night between midnight and 23:59. Use
  the JSON file for precise minutes, custom durations and probabilities.
  Applying a new rate preserves the current date, time and fractional tick.
- `sync_with_real_clock` requires 86,400 seconds and 1×. Enabling it takes
  effect on the next unpaused startup. It aligns time of day to local time
  once, retaining the world day number and remaining weather duration.
  Paused saves remain frozen. There is no offline growth or ongoing clock
  correction for daylight saving changes.
- Existing saves supply their own calendar. Phase 2.5 and earlier saves
  without a calendar keep the original cycle, including a saved 720-second
  day and Clear/Cloudy/Rainy sequence. Applying F10 explicitly upgrades a
  legacy world to the new lighting and weather model at the displayed day
  length. Review custom legacy schedules before applying. A fresh run name
  is the simplest way to try the defaults.

### Weather and seasons

Automatic weather draws from the seeded generator every 60–240 world
minutes by default. The same condition can be drawn again. The JSON
`weather.weights` arrays are relative Sunny, Cloudy and Rainy weights.
Set `minimum_duration_world_minutes`, `maximum_duration_world_minutes`
and `seed` in the weather section. Manual mode holds `manual_condition`
until changed. Changing weather does not generate growth ticks.

| Season | Sunny | Cloudy | Rainy |
|---|---:|---:|---:|
| Summer | 75 | 20 | 5 |
| Monsoon | 10 | 25 | 65 |
| Winter | 25 | 65 | 10 |
| Spring | 45 | 35 | 20 |

Rotation follows table order at midnight after 30 day boundaries. Change
`season_duration_world_days`, `current` and `automatic_rotation` in
`seasons`. Disabling seasons removes the tint and uses equal weights.
Monsoon brings more frequent rain, which uses the existing soil moisture
rule. Weather leaves collision, shelter, campfire and survival rules intact.
Unattended characters can still become incapacitated.

For a new Phase 2.6 world in Python use the following code. The low-level
`World(resources)` and `Store(name)` retain their legacy cycle duration
for existing callers. Use `Store(name, configured=True)` for the CLI policy.

```python
from environment import Calendar, config, configure, edit_settings
from interactions import World
from resources import ResourceManager
from terrain import make_map

world = World.demo(ResourceManager(make_map()), cycle=Calendar(config()))
draft = edit_settings(world.clock)
draft["weather"].update(mode="manual", manual_condition="Rainy")
draft["time"]["simulation_speed"] = 10
configure(world, draft)
world.update(6)
print(world.clock.world_time, world.clock.period, world.clock.active_season)
```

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
.\.venv\Scripts\python.exe main.py --offline --population demo
```

The desktop and headless commands use smallville_world by default. Add --test for smallville_world_test. Stop the console runner with Ctrl+C. A saved pause survives restart. Use the Run button or start headless.py with --resume-at 0. The headless runner imports no Pygame modules. There is no simulated catch-up for time when the process was stopped.

### Controls

| Input | Effect |
|---|---|
| A | Switch the selected character between Manual and Basic Auto |
| V | Switch between character controls and world events |
| F10 | Open or close Environment Settings |
| 1-9, N | Select a character or cycle through all |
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

Start a demo with E1. Open **F** and hover the berry bush immediately west of E1.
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

world = World.demo(ResourceManager(make_map()))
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
| Hunger | 20 | 0 full, 100 starving | +60/3600 per second, apple −20, berry −8, grain −12 |
| Thirst | 25 | 0 hydrated, 100 dehydrated | +55/3600 per second, drink −20 per unit |
| Energy | 100 | 0 exhausted, 100 rested | −0.0625 per completed tile, −1 per collection unit, −0.5 per item transferred, +0.5/s resting |
| Health | 100 | 0 incapacitated, 100 healthy | −0.01/s for prolonged hunger and −0.015/s for prolonged thirst |

Without food or water, both needs first reach 80 after 3,600 active ticks.
That takes 60 minutes at 1×, 6 minutes at 10×, 1 minute at 60× or 30 seconds
at 120×. Changing the calendar day length alone has no effect. Basic Auto
normally intervenes at 60. At four tiles per second, continuous walking
uses 15 energy per minute. Resting from 30 to 80 takes 100 seconds without
bonuses, 50 inside a shelter or 40 with both shelter and warmth.

Each need at or above 80 has its own 300-tick grace period. Penalties start on
the 301st consecutive severe tick and stack to 1.5 health per minute when both
remain critical. Relief below 80 resets that need's timer.
Energy and health warn at 20 or below. Energy bottoms out at zero without blocking
access to food or water. Zero health cancels the route and rest, blocks movement
and interactions, and leaves the character occupying its last completed tile.
There is no automatic healing or revival. Manual characters require user input.

Defaults live in survival.py. SurvivalRules.maximum sets the scale. Thresholds,
starting needs, costs, relief and rates are percentages of that maximum.
Timers count active simulation seconds. For a new headless world:

```python
from interactions import World
from resources import ResourceManager
from survival import SurvivalRules
from terrain import make_map

world = World.demo(ResourceManager(make_map()), rules=SurvivalRules(grace_seconds=90))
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
Unmarked version 2 snapshots matching the entire former factory preset adopt
the new rates on load, keeping current vitals and timers. Customized presets
retain their saved values. New snapshots mark the balance revision so even an
explicit recreation of the original preset round-trips unchanged.

## Architecture

- terrain.py defines deterministic terrain. resources.py owns stock, walkability and renewal. navigation.py supplies Manhattan A* and fractional movement.
- interactions.py owns the World, independent entity positions, occupied tiles, inventories, delivered messages, request IDs and event creation.
- simulation.py advances 128 fixed movement steps per tick. environment.py extends this clock with the calendar, seasonal rotation and weighted weather. environment_panel.py edits a draft. Water, berries, apples and wood renew one unit every 10, 60, 120 and 600 ticks respectively. Rock does not renew.
- rendering.py, atmosphere.py, walker.py, interface.py and main.py draw the map, weather, test sprites, sidebar and controls. build_art.py rebuilds the original PNGs in assets. Rebuilding is optional.
- database.py owns migrations, session locking, the pending event queue and transactions. recovery.py encodes and reconstructs versioned JSON snapshots. runtime.py uses monotonic deadlines independent of FPS. A worker handles heartbeats between frames and while paused. A lock serializes frame access and checkpointing. After a stall all simulation steps are processed, with one record for the latest due interval. Missed intervals are reported. recorded_at is the actual insertion time.
- headless.py uses the same Runtime and Store as the persistent window. The imported main.main() entry point without a runtime remains an in-memory harness for the original tests and capture scripts.

### Commit and recovery rules

The first writer creates the run, spawn event and snapshot atomically. A session advisory lock keyed by run name excludes other application writers in the same database. Keep a direct PostgreSQL session. Another process can write a different run. Each heartbeat inserts the pending events and one compact log, and replaces the latest snapshot in one transaction. The pending queue is independent of the 80-event UI history. No automatic event pruning occurs. Clean shutdown also checkpoints fractional progress without adding a heartbeat.

The snapshot stores the map and renewal settings, quantities in map order, ordered countdowns, entity IDs and positions, inventories, inboxes, consumption, destination, facing, speed, remaining path and step fraction, cycle settings, tick, phase, accumulator, pause flag, weather, RNG state, event counter and accepted request IDs. The most recent 80 events are read back from SQL. UI toggles, held keys, hover and active selection are session-local.

Version 2 snapshots also carry the optional calendar, time anchor, season
start day, next weather deadline, farm and structures. Live saves add a
commit token and restart counter. No SQL schema change is required.
The live runtime retries connection failures three times by default, with
delays of 0.25, 0.5 and 1 second. Set `operations.retries` (0–10) and
`backoff_seconds` (0.01–30) before launch. Each wait is capped at 30s.
Connection and statement timeouts add to this delay. Reconnection reacquires
the writer lock and compares the committed token and log ID. A confirmed
commit is acknowledged once. An unchanged predecessor allows retry of the
same pending batch. A different checkpoint or owner stops the writer.

On interruption, check PostgreSQL, disk space, credentials and run ownership.
After the previous process exits, reopen the same run in the same database.
Reuse original request IDs when checking uncertain actions. The runtime
reports unconfirmed writes. Uncommitted memory can be lost during a crash
or exhausted retries. There is no durable local queue or automatic failover.
Only committed records survive. Long runs grow the event and request-ID sets.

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

world = World.demo(ResourceManager(make_map()))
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

## Monitoring and 24-hour operation

Use the same virtual environment in both shells. These examples assume the
project .env is configured and the database is ready. Use a new run name
for each soak. Omit `--seconds` to run until Ctrl+C. Stop the window before
opening the same run headlessly. Use a separate name for production.

PowerShell

```powershell
.\.venv\Scripts\python.exe main.py --run willow26
.\.venv\Scripts\python.exe headless.py --run willow26
.\.venv\Scripts\python.exe headless.py --test --run soak26 --seconds 86400 | Tee-Object soak26.txt
.\.venv\Scripts\python.exe maintenance.py audit --test --run soak26
```

Windows CMD

```bat
call .venv\Scripts\activate.bat
python main.py --run willow26
python headless.py --run willow26
python headless.py --test --run soak26cmd --seconds 86400 > soak26cmd.txt
python maintenance.py audit --test --run soak26cmd
set SMALLVILLE_DB_TESTS=1
python -m unittest
python soak.py
```

For the existing isolated local cluster set `$env:SMALLVILLE_LOCAL='1'` in
PowerShell or `set SMALLVILLE_LOCAL=1` in CMD first. Always include `--test`
when targeting the test database. No runner installs PostgreSQL.

`monitor.py` prints JSON every `operations.status_seconds` (default 30) and
on clean shutdown. CPU is process time divided by elapsed time, RAM is working
set in MiB on Windows, TPS and FPS are interval averages. Headless FPS is
null. Write time in ms includes retries. Heartbeat and checkpoint confirmation
times are Unix seconds. Compare database bytes over time, allowing for other
runs, table reuse and maintenance. Restart count is checkpointed. Reconnect
and error counts cover the current process. Check stderr for interruptions.
Use audit to compare row counts with uptime and inspect wall-time gaps.
Contiguous IDs alone do not prove one record per second. Delays, suspension,
database contention and OS scheduling can change intervals.

## Backup, restore and retention

Use PostgreSQL client tools on PATH compatible with the server. The backup
command uses the same database configuration as the runner. It creates a
consistent custom archive under `backups/<database>/`, then validates its
catalog. A partial file is not a verified backup. Restrict access to these
files and store a separate protected copy outside the workspace. The dump
contains world data, not server roles or the .env file.

```powershell
.\.venv\Scripts\python.exe maintenance.py backup --test
.\.venv\Scripts\python.exe maintenance.py backup
```

For recovery, first verify the source archive and database name. Use a
fresh, empty database on an isolated restore server. Set PGHOST, PGPORT
and PGUSER for that server in a separate shell and use PostgreSQL's password
prompt or password file. The native tools do not read the project .env.
The following example restores a test archive only. Supply the real filename.

```powershell
pg_restore --list "backups\smallville_world_test\ARCHIVE.dump"
createdb smallville_world_test
pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -d smallville_world_test "backups\smallville_world_test\ARCHIVE.dump"
psql -d smallville_world_test -c "SELECT run_id,last_log_id,saved_at FROM world_state"
```

If creation fails, stop before restore. Verify event IDs, state and a test
restart against the isolated server. For production use a production archive
and the matching database name on a separate empty server. Quiesce writers
before switching the application connection. Never restore over a live run.

Heartbeat deletion is disabled when `operations.retention_days` is null.
After backing up, explicitly set a positive whole number of days and stop
all writers on the target database. Preview one run with
`python maintenance.py retain --test --run soak26`. Only append `--apply`
after reviewing the count. A transaction-scoped exclusive advisory lock
rejects cleanup while Phase 2.6 writers hold shared locks. Legacy clients
must also be stopped. Cleanup never removes events, snapshots or sequence
counters. Return retention to null when done.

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
# Nine native scenarios plus a 360-interval rainy benchmark using the test DB
.\.venv\Scripts\python.exe capture26.py
```

The integration tests create unique runs and retain records in smallville_world_test. They exercise process exclusion, abrupt exit inside a transaction, rollback, disconnection, recovery, duplicate rejection, event overflow and paused logging. Use the shipped environment.json for regression, screenshot and accelerated tests. soak.py advances one 86,400-tick day with hourly checkpoints, a halfway restart and an independent control. It checks crop maturity, survival and event continuity without synthetic heartbeats. Only a completed wall-clock run can demonstrate 24 hours of real uptime.
