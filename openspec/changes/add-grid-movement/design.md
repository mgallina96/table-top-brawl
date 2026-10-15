## Context

Distance today is `current_status.range` (name → `apart|striking|clinch`), kept symmetric by `set_range()`
(`resolve.py:508`), which also releases pins and holds when a clinch ends. About 70 common and creature actions
gate on `range`, 13 change it through `set_range`, and sheets add more (`portico_stride`, `ram`, `toe_touch_kick`,
...). Readers of the map: `why_not` (`not_in_reach`, wrong range), `clinchers()`, `cmd_act`'s "more sheets needed",
`ai.potential()`, `fight.py`'s roster rules, `bury()`, `flee()`. Tests set distances with about 120 `R.set_range()`
calls. Sides live in `ai.py` (`side_of`, `allied`), not in the engine.

## Goals / Non-Goals

**Goals:**

- Positions are the truth; distance can't be inconsistent.
- Move, then act, with zone of control so getting caught and getting away both mean something.
- Every shipped action keeps a meaning on the grid; `get_range()` keeps its contract.
- No dice for movement: `ScriptedRNG` draw order unchanged, results deterministic for a seed.
- One code path: a missing map is the default arena, not a legacy mode.

**Non-Goals:**

- Act-then-move (`add-act-then-move`), slow terrain, cover, line of sight (`add-grid-terrain`).
- Positional requirements (near a wall, an exit), objects on cells, flanking, drag, charge (`add-grid-features`).
- AI positioning beyond movement actions (`add-grid-ai`), the map pane (`add-grid-fight-screen`).

## Decisions

### Map format

```json
{"name": "Arena", "rows": ["##########", "#........#", "...", "####D#####"],
 "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": true},
            ".": {"name": "the floor", "tags": []},
            "D": {"name": "the door", "tags": ["exit"]}}}
```

`schema.Map` checks: rows non-empty and equal length, every glyph in the legend, `.` implied as floor when absent,
legend entries `{name, tags, blocks?}` with snake_case tags. `(0, 0)` is the top-left cell, x to the right, y down.
Loaded by `R.load_map(path)` into a plain dict (`{name, w, h, cells: {(x, y): legend entry}}`); `R.DEFAULT_MAP`
points to `maps/arena.json`. ASCII rows can be read at a glance and edited by hand in the vault. Feature `name`s
are the narrator's vocabulary. Alternative: a list of cells with coordinates. Rejected: hard to read and hand-edit.

### Positions are the truth, `range` is a cache

`current_status.position: [x, y]` (absent = not placed). `sync_ranges(chars)` rewrites every pair's `range` entry
after anything moves: `clinch` is kept if the stored value was clinch and the pair is still adjacent, otherwise
`striking` at distance 1 and `apart` at ≥ 2. A clinch whose pair stops being adjacent goes through `set_range`'s
release path (pins, holds). Keeping `range` stored (instead of a new `clinch` list) leaves the roughly 20 readers
and the saved sheets as they are. The simulation asserts `range` equals the derived value every turn, so the cache
can't drift silently. Alternative: replace `range` with `clinched_with: [names]`. Cleaner but touches every reader at
once; can be done later behind `get_range()`.

The dead and the fled don't occupy cells and are `apart` from everyone (`bury()` and `flee()` clear their
`position`). Down and unconscious fighters still occupy their cell.

### Chebyshev distance

`dist(a, b) = max(|dx|, |dy|)`. 8 neighbours are adjacent, so "striking" is the obvious 3×3 ring. Diagonal steps
can't cut a corner between two blocking cells. Alternative: 1-2-1 alternating diagonals. More realistic, but reach
and adjacency become fiddly and the narrator gains nothing from it.

### The move phase

`resolve(actor, action, target, ..., to=None, away=None, sides=None, grid=None)`. With `to`, after `start_turn` and
before the roll, the actor moves to `to` if `to in reachable(actor, chars, grid, sides)`, else `why_not` refuses
("can't reach X,Y: ..."). `reachable()` is a BFS over free cells:

- budget `speed(c)`: the sheet's `speed`, else `2 + AGI // 3` (AGI 3–5 → 3, 6–8 → 4, 9–11 → 5; creatures up to 20
  → 8);
- passable: floor cells, cells of allies and of anyone down, unconscious or dead; not blocking cells, not standing
  enemies; never ending on an occupied cell;
- zone of control: if the actor starts adjacent to an enemy who `can_act`, the budget is 1. Entering a cell adjacent
  to such an enemy ends that path (the cell is reachable, cells beyond it through it aren't);
- 0 when clinched, pinned, prone or `down` (getting up is the action). A prone crawl is left to a later change.

Only the end cell matters (nothing happens along the way in v1), so the API takes a destination, not a path.
`why_not` checks the action as if the actor stood at `to` (positions are applied on a fork), so a jab is legal from
where the actor will be. Movement is free: no stamina, no roll.

### Enemies need sides in the engine

Zone of control and passing through allies need to know who is hostile. `side_of()` and `allied()` move from `ai.py`
to `resolve.py` (`ai.py` re-exports them), and `why_not`/`resolve`/`reachable` take `sides=None` (the fight's
override by name). Without a side a character is everyone's enemy, which matches how the AI already treats them.
Alternative: treat every other fighter who can act as hostile. Rejected: wolves of one pack would hold each other in
place, and an ally standing in a doorway would block it.

### Movement actions

- `move: "dash"`: the action is the movement. Up to 2 × speed, zone of control applies as for a free move. `close_in`
  becomes `{move: dash, auto: true, cost: 1}` with no range gate and no `set_range`.
- `move: "disengage"`: opposed as declared (`back_off`: AGI vs AGI, cost 1). It needs an enemy adjacent (its target).
  On a hit the actor moves up to `speed` to `to`, ignoring zone of control for the cells adjacent to its starting
  position; on a miss they stay. The turn's `to` is applied by the action, after the roll, not before it.
- `push: N` (int ≥ 1): on a hit the defender moves up to N cells along the direction actor → defender (snapped to the
  8 directions). They stop before a blocking cell or someone else; the cells they didn't cover are reported
  (`ev["push_blocked"]`, used by `add-grid-features` for wall slams). `shove` becomes `push: 1`, dropping
  `set_range: apart`.

An action with `move` takes no free move before it (the action is the turn's movement); `why_not` refuses `to` that
the action itself can't reach.

### `set_range` on the grid

- clinch ↔ striking (grab, break_free, throw, pirouette_out, pull_off's interrupt `range: striking`): relation only,
  nobody moves. A clinch-setting action needs adjacency at roll time (after the move).
- **Closing** (gate lists `apart`, `set_range` is striking or clinch, no `move`: tackle, lunge, ram, toe_touch_kick):
  usable from distance 2 as well as their other ranges. Before the roll the actor steps into a free cell adjacent to
  the defender (the one on the line between them, else the first free one in N, NE, E, ..., NW order). No free cell →
  refused ("no room to close in"). On a miss they stay where they stepped. `add-grid-features` adds longer charges.
- **Slipping away** (`set_range: apart` from striking or clinch, no `move`/`push`: portico_stride, dance_floor_spin,
  step_back_first, creeper_slide): on a hit the actor steps one cell to a free cell at distance 2 from the defender:
  `away=(x, y)` if given and valid, else the candidate farthest from every enemy (ties: N, NE, ... order). No such
  cell → they stay, flag `<name> has nowhere to go`.
- **Apart-gated actions without `set_range`** (speech, throws, shoot, compels from distance): legal from any distance
  ≥ 2 in the room. `add-grid-terrain` adds line of sight.

`set_range()` the function stays for setup (tests, CLI `range`, `balance.scenario()`): on two unplaced fighters it
places them on the default arena (the first at the leftmost free centre cell, the second east of them at distance 1
or 3); on one placed fighter it places the other at the nearest free cell at that distance; on two placed fighters,
clinch ↔ striking is the relation and a distance change moves the second one. The engine itself only moves fighters
through `move_to()` and `push()`. That keeps the roughly 120 test setups working without edits.

### Narration (minimal)

The outcome gets `ev["moved"] = {"from", "to", "toward"/"away": name}` and the summary gets one sentence before the
action ("Marco closes in on Dario." when the distance to the target shrank to 1, "Marco backs away from Dario." when
it grew, "Marco moves." otherwise). No coordinates, no digits. `add-grid-narration` replaces it.

### CLI

- Global `--map PATH` (default `maps/arena.json`).
- `act A ACTION B --to X,Y [--away X,Y]`. Every sheet in the scene must be placed; unplaced ones →
  `{"error": "not placed", "names": [...]}`, exit 1.
- `place FILE X,Y [--with FILES]`: puts a fighter in a free cell and syncs ranges with the others passed.
- `range A B r`: places as `set_range()` does.
- `status` prints `position`; `options` adds `"reachable": [[x, y], ...]` and evaluates actions from the current cell.

### Fight screen in this change

`fight.py` gets `--map` and auto-places unplaced fighters (sides on opposite halves, west and east, in initiative
order) so it stays playable on the arena. Users can't pick a destination yet: they play from where they stand, plus
dash/disengage, which move the actor toward or away from their target along the shortest path. The map pane and
placement screen are `add-grid-fight-screen`.

## Risks / Trade-offs

- [Three-fighter tests built on impossible geometry fail] → rewrite them with explicit `place()` calls; they were
  testing states that can't happen any more.
- [The AI doesn't use free movement until `add-grid-ai`] → fights in between are legal but positionally dumb;
  `test_rating.py` calibration may fail in between and is marked `xfail` until `add-grid-ai`, with the reason.
- [Closing from distance 2 plus a free move is a big reach for tackle/ram] → it's what "apart" meant (just out of
  reach); the rebalance in `add-grid-ai` can raise costs or drop `apart` from gates.
- [`range` as a cache can drift] → only `sync_ranges()` and `set_range()` write it; the simulation asserts it.
- [Sides in the engine widen `why_not`/`resolve` signatures] → keyword-only with a `None` default; callers that
  don't pass them get "sheet side or nobody".

## Migration Plan

Existing sheets have `range` and no `position`. Loading needs no change; the first `place`/`range`/fight start
places them. `reset` clears `position` (starting status has none). Common data migrations (`close_in`, `back_off`,
`shove`) are mirrored to the skill's references in the same commit.

## Open Questions

- Should crawling while prone (1 cell) be allowed in v1?
- Does a push into another fighter knock them too (domino), or just stop? v1: stop.

## Implementation notes

Adjustments made while implementing (the specs are unchanged; these refine the design above):

- **Unplaced fighters keep the cache.** The engine doesn't refuse fighters without a `position`: pairs where someone
  isn't placed keep their stored `range` (`sync_ranges()` skips them), so old setups and tests that never place
  anyone behave as before. Only the CLI refuses unplaced sheets ("not placed"); movement needs a cell ("not placed").
  The map side is still one code path (no map = the default arena).
- **`set_range()`'s first cell** is two cells left of the centre of the middle row (3,4 on the arena), not the
  leftmost one, so the ring around it has room for a third fighter. Without `others`, it avoids whoever it or
  `place()` last put on the grid under the names on the two sheets (`_PLACED`) and keeps the mover's recorded
  distances to them where it can. With that, none of the existing three-fighter setups needed rewriting (task 9.6):
  the simulation's grid invariants hold for them.
- **Default destinations in the engine.** A dash or disengage without `to` goes to `default_destination()` (dash:
  the reachable cell nearest the target, fewest steps, then on the line; disengage: the farthest from the target,
  then from the other enemies, fewest steps) and is refused when that gains nothing ("nowhere to go closer to B").
  The AI, the fight screen and `balance.scenario()` all rely on it instead of picking cells themselves.
- **Slipping away with nowhere to go** ends the clinch but not the reach: the relation becomes striking.
- **AI:** `ai.range_after()` reads `move`/`push` as the distance they leave (dash → striking, disengage/push →
  apart), so `value()` and `potential()` treat `close_in`, `back_off` and `shove` as before; no weights changed.
  `options()` and the lookahead pass `sides`; the lookahead plays on the default arena (no `grid` parameter yet:
  `add-grid-ai`). The rating calibration in `tests/test_rating.py` still passes, so nothing is marked `xfail`.
- **Interrupts** whose `range` is `apart` move the released victim one cell out of reach (none is shipped).
- **Schema:** `push` is also refused on a self action.
- **Tests that saved the real `objects.json`** (`test_cli.py`, `test_fight.py`, already on main) now keep the pool
  in `tmp_path`.
