## Why

When a fighter dies, `bury()` takes them off the map (`leave_grid()`-style: no `position`, apart from everyone), so the
fight screen's map simply loses them: the body vanishes from the room, and on a 50x50 warehouse nobody remembers where
the wolf fell or which door the fight has moved away from. The narrator and the user both want the corpse where it
dropped, without the engine starting to treat it as something on the floor.

## What Changes

- `bury()` records `current_status.died_at: [x, y]`, the cell the fighter died on, when they had one. `position` is still
  removed, so nothing in the rules changes: occupancy, `reachable()`, zone of control, clinches, flanking, the AI, the
  simulations' "the dead have no cell" invariant. The body is not an obstacle and the AI never sees it.
- `died_at` is set once (a later `bury()` of the same fighter has no position left and never overwrites it), read with
  `.get()` (sheets without it are fine) and cleared by every reset to `starting_status` (CLI `reset`, `fight.py
  --reset`, the roster's reset on join, the editor's "Reset current status"), since `starting_status` never has it.
- The fight screen's map (`mapview.map_text()`, so the pane, the expanded map, the placement screen and dry runs)
  draws each dead fighter's label on their `died_at` cell, struck through and dimmed in grey
  (`DEAD_STYLE = "dim strike #9e9e9e"`, whatever their side: out of every side, and distinct from a downed fighter's
  dimmed side color even where strikethrough isn't rendered): under living fighters and the cursor's markers (ghost, `[]`, `<>`), over ground objects and
  the floor. A `died_at` off the map or on a blocking cell is not drawn. The legend gets a `dead` entry (a sample in the same style) after
  the sides when a body is drawn. The overview (`overview_text()`) and the off-screen counts keep ignoring the dead.
- `label_of()` keeps counting every fighter in the scene, the dead included (as today), so a dead `W1` and a living
  `W1` can't both appear.
- Picking a map in the map picker clears every `died_at` along with the recorded cells (the bodies were on another
  map). A resume keeps them: `died_at` is on the sheet.
- CLI `status` (`band()`) prints `died_at` next to `position` (`null` when absent).
- Fled fighters stay off the map, unchanged.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `grid-movement`: "Positions": the dead keep no position but record where they died; reset clears that too.
- `fight-screen`: "The map pane" draws the dead; a new requirement for how bodies are drawn, the legend entry, the
  overview, label clashes, the picker and resume.
- `resolve-cli`: `status` prints `died_at`; `reset` clears it.

`data-validation` is unchanged: `schema.Status` is `extra="allow"`, so `died_at` already validates, and
`STATUS_FIELDS` (the keys every status has) must not gain it.

## Impact

- `resolve.py`: `bury()`, `band()`; `cmd_reset` needs nothing (it copies `starting_status`), but its test covers it.
- `mapview.py`: `map_text()`, `legend_text()` (a `dead` item), a `DEAD_STYLE`/legend sample constant.
- `fight.py`: `use_map()` drops `died_at`; nothing else (the map is drawn from `self.chars`, which keeps the dead).
- The parallel change `fight-screen-two-columns` caps the in-pane legend at 2 lines ending in "…" (the full legend is
  in the expanded map): the `dead` item goes after the sides and is subject to that cap, so on a crowded pane it may be
  cut to "…" and shown only in the expanded map; whichever change lands second rebases its legend code on the other.
- Tests: `tests/test_grid.py` (or `test_resolve.py`), `tests/test_simulation.py`, `tests/test_cli.py`,
  `tests/test_viewport.py` / a mapview test, `tests/test_fight.py`. `tests/frozen_ai.json` must stay unchanged.
- CLAUDE.md (Grid, map pane, Down / dead paragraphs).
