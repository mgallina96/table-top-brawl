## Context

`FightApp` has a status table, an action list (`OptionList`), a target pane, a details pane, an object picker and the
log. `add-grid-movement` gives `R.reachable()`, `why_not(..., to=)` and `resolve(..., to=, away=)`, plus
auto-placement in `fight.py`. Maps are small (12×8, 10×10), so a 2-columns-per-cell grid is at most 24×10
characters.

## Goals / Non-Goals

**Goals:**

- See the room, the fighters and who is whose at a glance.
- Pick a destination with the keyboard or the mouse, and see which actions it allows before acting.
- Place fighters at the start and when they join.

**Non-Goals:**

- Editing maps in the TUI (maps are JSON files; an editor tab can come later).
- Paths drawn step by step (only the destination matters in v1).
- AI destinations (`add-grid-ai`).

## Decisions

### MapView widget

A `Static`-based widget rendering a Rich `Text`: each cell is 2 characters. Floor `· `, legend glyphs doubled
(`##`, `bb`), fighters as their first two letters (`Ma`, `Da`; duplicates fall back to initial + digit: `W1`, `W2`),
colored by side (a fixed palette per side in order of appearance, unsided fighters grey). The actor is reversed,
reachable cells get a background, the cursor a brighter one, the chosen destination a marker. Down/unconscious
fighters are dimmed, ground objects (positions come with `add-grid-features`) are `∘`. A legend line under the grid
names the features and the side colors. Alternative: a `DataTable` grid. Rejected: per-cell styling and mouse
coordinates are simpler on one rendered text.

### Turn flow

```
 begin_turn ── dest = actor's cell ── reachable shaded
     │  (map focused: arrows/hjkl move the cursor, Enter sets dest, Esc resets to stay; click sets dest)
     ▼
 action list rebuilt with why_not(..., to=dest)   ── details show "from 4,5" (coordinates are fine in the UI)
     │
     ▼
 Act / Dry run  →  do_action(to=dest, away=away)  →  log  →  next turn
```

Selecting a dash or disengage action switches the shading to that action's reach (`reachable(..., budget=2×speed)`
or without the starting ZOC) and keeps a destination that's still valid; otherwise dest resets to stay. A
slipping-away action enables `w` ("where to"): the cursor picks among the valid away cells. The remembered
selection (`last_action`, `last_target`) is kept as it is, but positions change, so a remembered action that is
blocked from the current dest just isn't highlighted.

### Placement screen

`PlacementScreen(chars, grid, sides)` lists unplaced fighters; the cursor places the current one on a free floor
cell, `a` auto-places all the rest (sides on opposite halves, in initiative order, as `add-grid-movement`'s
auto-placement), `u` undoes the last one. Shown in `on_mount` when someone isn't placed (before initiative is
logged), and for each joiner or spawned creature (default cursor: the nearest free cell to an `exit` feature, else
an edge). `--place NAME=X,Y` places before the screen; a fighter left unplaced after the screen is auto-placed.

### Settings and resume

`fight.settings` gets `map` (absolute path, like sheets). `--resume` loads it; a missing map file falls back to the
default arena with a word on stderr. `--map` given too wins. Positions are not in the settings: they live in each
sheet's `current_status`, so a resumed fight starts where it stopped.

### Tests

Headless `App.run_test()` as in `tests/test_fight.py`: the pane renders the right glyphs, the cursor only lands on
reachable cells, Enter + Act moves the actor, a click at a cell's screen offset sets dest (Pilot `click` with an
offset), placement by cursor and by `a`, a joiner placed, resume keeps positions and the map.

## Risks / Trade-offs

- [Terminal too small for map + panels] → the map pane collapses to a toggle (`m`) under 100 columns.
- [Mouse cell mapping off by one with borders] → compute from the widget's content region; tested with a click.
- [Too many keys] → arrows only act on the map when it has focus; Tab cycles focus as today.

## Open Questions

- Should the map show each fighter's facing or HP band? v1: no, the status table has HP bands.

## Implementation notes

Built on what `add-grid-movement` actually landed (`--map`, `map` in `fight.settings`, `place_fighter()`,
`R.default_destination()`, `R.reachable()`/`R.move_cells()`/`R.slip_cells()`, `why_not(..., to=)`,
`resolve(..., to=, away=)`, `panes_up()`). Adjustments made while implementing:

- **Placement is opt-in on the app.** `FightApp(..., placement=True)` opens `PlacementScreen`; `main()` passes it
  unless the new `--auto-place` flag is given. Built without it (tests, library use) the app auto-places as before,
  so the existing headless tests keep their flow.
- **The screen opens after initiative is logged**, not before: auto-placement (`a`, the suggestions) goes in
  initiative order. The cursor starts on `suggest_cell()`, the cell auto-placement would pick, which keeps the
  recorded distances of a fight saved before the grid. Esc closes the screen like `a` (the rest is auto-placed).
  `u` restores everyone's status from a snapshot, since a placement can change ranges (and release pins).
- **Joiners** go through the screen after their initiative roll and insertion (`arrive()` then places, saves and,
  for a finished fight, resumes it). While the screen is up `placing` is set and an auto turn's timer re-arms
  instead of playing.
- **Glyphs** come from the map file (`map_layout()` in `fight.py`): the engine's grid keeps only each cell's name,
  tags and `blocks`. No engine change.
- **Cursor**: along a row or column it skips to the next reachable cell on that line (so a reach split by an
  enemy's zone can be crossed); with none, it stays. No diagonal keys (`u`, `b`, `n` are taken); the mouse covers
  them.
- **`m`** works at any width: hidden → shown and focused, shown → focused, focused → hidden. The pane starts hidden
  under 100 columns.
- **Dry run**: the map shows the copies' positions (subtitle "dry run: where they would end up") until the next
  refresh; the destination stays chosen for the real act.
- **Missing map on `--resume`** falls back to the default arena with a message on stderr; a missing `--map` file
  still exits (`R.load_map()`).
- **Log line**: `   A moves 2,4 -> 4,4` after the beat (the beat itself already carries the move).
- Ground objects on cells (`∘`) wait for `add-grid-features`, as planned.
