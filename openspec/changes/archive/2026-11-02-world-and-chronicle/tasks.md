## 1. World files and checks

- [x] 1.1 `paths.WORLDS`: the setting's `worlds/` library folder (as the `settings` change lays out library folders);
  `--worlds DIR` on `fight` and `editor`
- [x] 1.2 `schema.World` (name, briefing, party, start, maps with entries, places), with `FIELD_HELP` for the manual's
  field reference
- [x] 1.3 `engine/world.py`: `load_world()` (maps and scenarios resolved, the parent of each map, the place of each
  entry), `world_catalog()`, `find_world()`
- [x] 1.4 `balance.world_errors()` / warnings: ids, links, the tree, zones, `arrive`, `start`, levels refused, turn,
  places' scenarios and sides, roster; no exit cell and overlapping zones as warnings
- [x] 1.5 Fixture world in `tests/fixtures/data/worlds/` (Ashford: `region` turn 14, `town` turn 1 with an exit,
  place `anchor` on a small scenario), its maps and scenario in the fixture folders
- [x] 1.6 Tests, one per scenario of `worlds`: a region and a town; a link to nowhere; two ways into the town; a loop
  back up; no way out; a blocked start; a river is slow

## 2. The chronicle

- [x] 2.1 The state value and its record (`chronicle.state`, version 1, `seq`), facts only
- [x] 2.2 The log: header, entries `{seq, op, by, ...args, rolls}`, append under `chronicle.lock` (stale after a
  minute), `refresh()`, a `seq` race refused
- [x] 2.3 `why_not()` / `apply()` for `move`, `enter`, `leave`, `place_result`, `reconcile`; pace (base speed,
  average, half up); cheapest path by cell cost on the overworld map; seen cells by `sight`
- [x] 2.4 `settle(status)` (HP and wounds kept, stamina full, conditions and position cleared, held and pack kept);
  dead out, fled on, nobody left → over
- [x] 2.5 Replay from the log; undo of the last move, leave or enter into a map, refusing the rest
- [x] 2.6 `reconcile()`: the fallbacks and warnings of the design's table, appended as one `reconcile` entry by `dm`;
  a world failing its lint refuses the load untouched
- [x] 2.7 The setting recorded in the header; resume uses it, refused when it is gone
- [x] 2.8 Tests, one per scenario of `chronicles` (engine ones without an app): a fresh chronicle; the world is read
  fresh; a move is logged; too far; replaying a day; undo a step; a fight can't be undone; the DM moved the party; a
  lost race; the docks were deleted; a wall where they stood; nothing to fix; the fast help the slow; a week on the
  road; day and night; seen on the way; into the town; back out; not at the door; no free healing; nobody left;
  resumed in its setting

## 3. Places as fights

- [x] 3.1 `StepApp` reports to a run through a small protocol (record, recorded, the run's name) so a campaign step
  and a place share it; the campaign's tests stay green
- [x] 3.2 Opening a place: the slot screen from the living party, the fight folder `place<N>_<id>` beside the
  chronicle, `current` set; the outcome recorded as `place_result`; the place in progress reopened on resume
- [x] 3.3 Tests (`tui_fight`): winning the anchor; done is done; quit mid-fight

## 4. The world screen and the command line

- [x] 4.1 `ui/fight/world.py`: the world screen (map via `mapview` with the party token and fog, map name, clock,
  pace, party, entries seen, log with the load check's warnings), the cursor and Enter to move with reachable cells
  shaded, `e`, `x`, `u`, `a`, ctrl+q, `D` for the DM view; a refresh timer through the shared timers
- [x] 4.2 The loop: party screen → world screen → a place's fight → world screen; `--world NAME|PATH`, `--resume` on
  a chronicle folder, `--auto` on a chronicle as on a campaign
- [x] 4.3 Start menu: "New world" after "New campaign" with its summary pane; chronicles in the Resume list
- [x] 4.4 Tests (`tui_fight`): the first look; the DM looks; resuming on the town; starting a world; a chronicle to
  resume

## 5. The editor

- [x] 5.1 `ui/editor/worlds.py`: the Worlds section and form (maps with entries, places), lint blocking the save,
  New, Copy, Delete
- [x] 5.2 Tests (`tui_editor`): a new place in the town; a second way into the town refused

## 6. Content

- [x] 6.1 A small shipped world in the setting that holds today's maps and scenarios (a region map, one city map,
  two places on existing scenarios); `tests/test_shipped_data.py` loads and lints it

## 7. Docs

- [x] 7.1 `docs/manual/worlds.md`: worlds, maps and turns, entries and exits, places, the chronicle, the clock, pace,
  the world screen and the DM view, what a world edit does to a chronicle; linked from `docs/manual/README.md`
- [x] 7.2 `docs/manual/command-line.md` (`--world`, `--worlds`, `--resume` on a chronicle), `editor.md` (the Worlds
  form), `fight-screen.md` (the start menu's New world and chronicles), `keys.md` if it lists screens' keys
- [x] 7.3 `uv run python docs/manual/generate.py` (the world's field reference, the world screen's keys);
  `uv run python docs/manual/screenshots.py --only start_menu`, plus a new recipe `world_screen`
- [x] 7.4 `docs/dev/scenarios.md`: why a chronicle is a log of facts and reads the world fresh, the reconcile entry
  keeping replays exact, the lock and `seq` rule for a second writer, `StepApp`'s run protocol, where `rest-and-risk`
  plugs in (commands, rolls, the clock); `docs/dev/architecture.md`'s module table gets `world.py`
