## Why

The grid landed (`add-grid-movement`, `add-grid-features`, the 50x50 `maps/warehouse.json`, the map window), but the
narrator still gets one flat sentence per move: `summary()` says "<a> drags X along", "closes in on", "backs away
from" or "moves", and only a push into a wall is told with the place ("is driven back against a pillar"). Flanking,
charges, landings and pushes are in `beat()` only. The narrator can't see the map, so the summary is the only way the
room reaches the prose: where people end up, who comes round whom, who gets driven against a stack of crates, who
makes for the loading door. On a 50x50 warehouse with a dozen fighters "in the middle of the room" says nothing, and a
list of everyone's place is a wall of text. Plan: `next_features/14_grid_movement.md`.

## What Changes

- **Places in words** (`where()`): by a feature (on it or next to it), near one (up to 3 cells), in the middle of
  the room (only on the map's centre cells, with nothing near), else across the room from the nearest feature that
  isn't a wall (a door, a doorway), or in the open on a map with no features. Feature names are the legend's, used as
  written ("a pillar", "the loading door"); a second mention of an "a"/"an" name in one summary says "the pillar".
- **Movement sentences** from relative position and named features, never cells, in a fixed order: making for an
  exit (found by the `exit` tag), charging, coming round to flank, cutting someone off from an exit, closing in,
  circling, going for an object, backing off toward a feature, moving over by one.
- **Pushes, drags, throws and flanking in words**: "drives Dario back against a stack of crates", "hauls Dario toward
  the loading door", "Dario lands by a pillar", "..., with Lucia at Dario's back".
- **Facts in the outcome, words in `summary()`**: `resolve()` works out the place words with the grid and the sheets
  (`describe_move()`, `place_of()`) and records them in the outcome (`moved.how`, `moved.place`, `moved.feature`,
  `dragged.place`, `landed_place`, `against`); `summary()` stays a pure function of the outcome record.
- **Positions line** on request: `resolve.py status --prose [--actor NAME]` and, in the fight screen, `s` copies it
  before the summaries while the `P` toggle is on. It lists the fighters within the actor's horizon (`R.THROW_RANGE`
  cells, as the AI's neighbourhood; the CLI without `--actor`: everyone); beyond 6 fighters it groups them by place
  ("By the loading door: Marco, Dario and Lucia; near a pillar: Ana").
- **No digits in feature names**: a legend name with a digit is a lint error (`balance.map_name_errors()`, part of
  `lint_map()` once `add-map-editor` lands), so the narrator's no-numbers rule holds on any map; `tests/test_data.py`
  checks the shipped maps.
- Room left, no requirements: a second movement sentence after the action (`add-act-then-move`), vaulting and taking
  cover (`add-grid-terrain`).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `narration-output`: places, movement, pushes, drags, landings and flanking in words; the place facts in the
  outcome record; the no-digits check with feature names removed; the positions line.
- `resolve-cli`: `status --prose [--actor NAME]`.
- `fight-screen`: the `P` toggle and copying the positions line with `s`.
- `balance-analysis`: feature names with a digit are a map lint error.

## Impact

- `resolve.py`: `features(grid)` (cached feature cells and instances), `place_of(cell, grid)`, `where()`,
  `describe_move()`, `positions_prose(chars, grid, actor=None)`, `summary()` (move slot, push / drag / landing /
  flank sentences, the "the <rest>" rule), `cmd_status --prose --actor`; `load_map()` records the floor's name
  (`grid["floor"]`).
- `balance.py`: `map_name_errors(data)`; joined into `lint_map()` if `add-map-editor` has landed.
- `fight.py`: `P` binding in `KEY_GROUPS`' "Fight" group (`show=False`), `with_positions`, the sub-title, `s`.
- Tests: `tests/test_summary.py` (or a new `tests/test_narration.py`), `tests/test_simulation.py` (no-digits check
  with feature names removed), `tests/test_data.py` (shipped map names), `tests/test_fight.py`, CLI tests.
- `ai.describe()` (AI explanations) is untouched.
- Docs: `CLAUDE.md` (output contract, CLI, fight screen keys).
