## Why

Campaigns lead a party through a fixed graph of fights, and the graph is copied into the save on day one: nothing can
be added once a run has started, and the party never chooses where to go. The goal is a game that plays like a
tabletop campaign with a DM: a world the party walks, places it chooses to enter, a clock that moves as it travels,
and a world the DM keeps editing while a playthrough goes on. This change lays the base the later steps build on
(rest and risk, peace mode, loot, NPCs, arcs, DM tools): the world file, the save that holds only facts, walking the
world's maps and playing its places as fights.

## What Changes

- **World files** in the setting's `worlds/` folder (`--worlds DIR`): a name, a briefing, a party (as a campaign's),
  a start, a **tree of overworld maps** (each an ordinary map file with a `turn`: how many half-days one move turn
  takes, 14 for a region where a turn is a week, 1 for a city) and **places** (a scenario fight, like a campaign
  step). A map's **entries** are zones on it that lead down to a child map or into a place; a child map's
  exit-tagged cells lead back up. Stable snake_case ids for maps, entries and places.
- **World checks** (`balance.world_errors()`): ids unique, every link resolving, the maps a tree from the start
  map, zones and the start on standable cells, places' scenarios usable by the party, no levels on an overworld map.
- **The chronicle**: one playthrough of a world, a folder (`<date>_<time>_chronicle`) with a command log
  (`chronicle.commands`) and a state (`chronicle.state`), like a fight's. It keeps **only facts by id**: the party
  and their statuses and packs, where the party stands (map id and cell), the clock (an integer of half-days), the
  cells seen, the places done, the history, the place in progress. The world itself is read fresh on every load, so
  an edit to the world reaches a chronicle already going on.
- **Commands** (`move`, `enter`, `leave`, `place_result`) appended one entry each, with who gave them
  (`player` or `dm`) and the dice they rolled; **undo** of the last move, enter or leave; **replay** of the log; a
  second process may append to the same log (a later DM app) and the screen picks the entries up.
- **The load check**: a chronicle checked against the world as it is now, with a warning and a fallback for each
  fact the world no longer supports (the party's map or cell gone, a place in progress deleted, a fighter's sheet
  missing).
- **Walking**: the party is one token on the overworld map; a move turn goes up to the party's **pace** (the average
  base speed of the living party, rounded half up) and adds the map's `turn` to the clock. Entering an entry and
  leaving by an exit take no time. The clock reads "Day N, day" or "Day N, night".
- **Places as fights**: entering a place plays its scenario with the campaign step machinery (slot screen from the
  living party, a fight folder beside the chronicle, ends at its outcome). The party comes back to the map **as the
  fight left them**: HP and wounds as they ended (no between-fights heal: healing will be the rest change's), full
  stamina, no conditions, the held object and the pack kept; the dead out for good. A place with `once` (the
  default) is done after a win.
- **The world screen**: the overworld map with the party token, fog over the cells not yet seen, the clock, the
  party, the places, the log; `D` toggles a **DM view** that shows everything.
- `uv run fight --world NAME|PATH` starts a chronicle (party screen, then the world screen); `--resume` takes a
  chronicle's folder; the start menu gets "New world" and lists chronicles to resume.
- **The editor** gets a Worlds section: a form for the world's fields, its maps, their entries and its places, with
  the lint blocking a save.
- Campaigns stay as they are.

## Capabilities

### New Capabilities

- `worlds`: world files, overworld maps and their turn lengths, entries, exits, places, the world checks.
- `chronicles`: the chronicle's folder, state and command log, undo, replay and outside appends, the load check,
  walking and pace, the clock, fog, places played as fights and what the party keeps from them, the world screen and
  its DM view, starting and resuming.

### Modified Capabilities

- `fight-screen`: the start menu's New list gets "New world" and its Resume list chronicles (an ADDED requirement,
  like campaigns').
- `editor`: worlds in the editor (an ADDED requirement).

## Impact

- New: `src/fights/engine/world.py` (load, lint glue, the chronicle state, commands, the log, the load check),
  `src/fights/ui/fight/world.py` (the world screen, a place's fight, the loop), `paths.WORLDS`,
  `schema.World`, `balance.world_errors()`, `src/fights/ui/editor/worlds.py`.
- Reused: `campaign.PartyApp`/`candidates()`, the slot screen, `StepApp` (generalised so a place's fight records
  into a chronicle), `T.RunState`, `mapview`, `resolve.speed()`'s base formula, `resolve.load_scenario()`/`load_map()`.
- `src/fights/fight.py` (`--world`, `--worlds`, `--resume` on a chronicle), `src/fights/ui/fight/start.py`.
- Depends on the `settings` change: worlds live in a setting's `worlds/` folder and a chronicle names its setting.
  Leaves room for `rest-and-risk` (wait, sleep, encounters): the clock is public state, commands are open-ended and
  every entry records its dice.
- Fixtures: a small world in `tests/fixtures/data/worlds/` (a region map, a city map, two places).
- Docs: a new `docs/manual/worlds.md`, `command-line.md`, `editor.md`, `README.md`; `docs/dev/scenarios.md`.
