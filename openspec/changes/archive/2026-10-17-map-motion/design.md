## Context

- **The drawing:** after `map-look` and `map-overlays`, `MapView` draws through `map_text()`'s composition (tile →
  texture → overlay → selection → content).
- **Acting:** `FightApp.do_action()` resolves the turn, saves, logs and calls `begin_turn()` for the next fighter.
  For an AI-played actor, `start_auto()` then schedules `auto_fire()` after `delay`.
- **The outcome:** it has `ev["moved"]` (`from`, `to`, `how`, ...), `ev["pushed"]`, `ev["landed"]`, `ev["dragged"]`,
  `ev["result"]` (hit/miss/crit), `ev["terrain"]` (after `add-grid-terrain`), and the flags.
- **The engine** computes the cells walked inside `reachable()` / `move_to()` but doesn't record them.
- **Timers:** Textual's `set_interval()` / `set_timer()`. Tests drive the app with `run_test()` and the `tests/tui.py`
  helpers.

## Goals / Non-Goals

**Goals:**
- Readable turns, especially AI turns.
- Never in the way: any key finishes the animation, and motion is off in tests and library use.
- No rule, AI or summary change.

**Non-Goals:**
- Idle animation (breathing, flickering torches), sound, and camera moves beyond today's follow.
- Animating dry runs: they show their copies as today.

## Decisions

### 1. What the engine records

`resolve()` adds, when the turn has them:
- `ev["moved"]["path"]`: the cells walked in order, start excluded, from `reachable(..., paths=True)` (`map-overlays`)
  for free moves, dashes and disengages. A closing step and a slip-away are one cell each.
- `ev["pushed_from"]` / `ev["pushed_to"]`.
- `ev["landed_from"]` (the defender's cell before the throw).
- `ev["line"]`: the Bresenham cells from thrower to target, for throws and ranged actions.

These are cells, which the summary never reads. `narrator_text()`'s check stays green because the summary is built
from the existing keys only. A test asserts the summary is byte-identical with and without the new keys.

### 2. Animations as frames

`mapview.Animation` is a list of `Frame(duration, overrides)`, where `overrides` is `{cell: (glyph, style)}` drawn
over the composed map, plus `hide`: cells whose fighter is drawn by an override elsewhere, shown as their tile.
`build_animation(ev, before, after, grid)` turns an outcome into frames:

1. **The move:** one frame per path cell. The mover is hidden at their end cell and drawn at the path cell. The step
   time is `min(MOVE_STEP, MOVE_MAX / len(path))`.
2. **The flight:** for a throw or shot, one frame per `line` cell with the object's glyph (from the tileset's object
   rules), or `•` for a shot.
3. **The hit:** a flash frame on the target cell. The bg is `HIT_BG` for a hit and `CRIT_BG` for a crit, and a miss
   adds nothing.
4. **The push or landing:** one frame per cell from `from` to `to` (a straight line).
5. **Terrain:** a flash on each cell with an applied effect.
6. **Deaths:** none needed; the final state draws the body.

`before` is a `fork()` of the scene taken just before `resolve()` (positions only), so the first frames draw fighters
where they were.

### 3. Playing and interrupting

`MapView.play(anim, done)` runs the frames on a Textual timer and calls `done()` at the end. While it plays,
`map_text()` gets `frame=` and draws the overrides.

- **Any key or click** on the app calls `finish_motion()`: it stops the timer, draws the final state, and calls
  `done()`. `on_key` runs it first, so the key still does its normal job.
- **A new turn** (`begin_turn()`) finishes any running animation first.

### 4. AI turns wait

`do_action()` plays the animation, then continues with what it does today (`begin_turn()` and so on) in `done()`. The
auto-play delay therefore starts after the animation. Auto-play pausing, stepping (`.`) and the anti-loop rules are
unchanged. `.` while an animation plays finishes it and then plays the next AI turn.

### 5. The setting

- **The flag:** `--motion on|off` (default on), giving `FightApp(..., motion=False)` by default for library use and
  tests, like `placement`.
- **The key:** `Z` (`toggle_motion`, Map group, `show=False`) toggles it. The change is logged and shown in the
  sub-title ("motion off"). It isn't saved.
- **When it does nothing:** with motion off, or the map hidden, `do_action()` continues at once, as today.

### 6. Tests with a fake clock

`tests/test_motion.py` builds animations from outcomes without Textual, checking frames, durations and overrides. App
tests turn motion on and patch `MOVE_STEP`, `FLY_STEP` and `FLASH` to 0.001 s, waiting with `until()` for
`view.playing` to be false. Covered:
- interruption by a key;
- the auto-play delay starting after `done()`;
- motion off by default;
- the summary unchanged.

## Risks / Trade-offs

- **Slower big fights:** an AI turn now takes its animation (≤ about 1 s) plus the delay. The user can lower the delay
  (`-`) or turn motion off (`Z`). Long paths are capped by `MOVE_MAX`.
- **State drift:** frames come from `before`/`after` snapshots and the outcome, never from the live scene. The final
  frame is always the real state, so nothing can stay wrong.
- **Terminal flicker:** frames redraw only the map widget. At 50 ms steps that's well within Textual's refresh.

## Open Questions

None.

## Implementation notes

- **Task 0.1:** `map-overlays` is merged and archived (`openspec/changes/archive/2026-10-17-map-overlays`); the branch
  starts from main after it. Frames draw through `map_text()`'s composition, so tiles, lights, overlays and markers
  stay on during motion; only the selection, the previews and the shading are left out while a turn plays.
- **The record (Decision 1):** `walk()` now computes `R.move_path()` on every map (before, only on maps with terrain
  or hazards) and puts its cells in the turn's trail, which already held the closing step, the slip-away and a drag's
  own cells; `moved.path` is that trail's `enter` list. On a map with no terrain and no hazards nothing reads those
  cells (no effect, nothing crossable), so no rule changes; `tests/test_frozen_ai.py` passes unchanged and
  `bench_grid.py --check` gives the same timings as main (its one miss, `camps10` 50x50 48, misses on main too).
  Two keys beyond the design: `fled_path` (one who got away has no cell left, so `describe_move()` gives no `moved`)
  and `at` on each `terrain` record (the flash needs the cell; `test_terrain.py`'s two exact records gained it). A
  throw's or a shot's `line` is `R.flight_line()`, the line `mapview.sight_line()` drew, moved into the engine (the
  mapview function now calls it). A shot is told from a throw by the outcome's `range_mod`, which only a ranged
  weapon's shot has.
- **Frames (Decision 2):** a `Frame` is `(duration, fighters, glyphs, flash)`: `fighters` names the fighters drawn
  elsewhere ({name: cell}) instead of the design's `{cell: (glyph, style)}` overrides plus `hide`, so a moving
  label keeps everything `map_text()` gives it (side colour, HP fade, the actor reversed, AI underlined) and the cell
  it left shows what lies there (tile, object, body). The actor and the target are named in every frame: one the turn
  killed is drawn alive (bold) until the end, then the real state draws their body. A drag's frames move the pair
  (the defender one cell behind); the hit's flash comes after the actor's whole path (a disengage or a drag moves
  after the roll, but the outcome doesn't say which part of the path came before it), then the push or landing
  slide, then one terrain flash for every cell at once.
- **Playing (Decision 3):** clicks reach `App.on_event()` twice (before the screen, and bubbling back up; the test
  pilot forwards mouse events straight to the screen), so `on_event()` finishes on either and the second finds
  nothing playing. `begin_turn()` finishing an animation returns, since the animation's own continuation has begun
  the turn. `after_turn()` is the old tail of `do_action()`.
- **The setting (Decision 5):** with `FightApp(..., motion=False)` the default, a permanent "motion off" in the
  sub-title would show in every test and library use, so it shows once motion was on (`--motion on`, the default of
  `fight.py`) or `Z` was pressed. `Z` has a tooltip ("Animate turns on the map (any key finishes one)"), which the
  keys screen shows.
- **Paths look like the search found them:** the engine's cheapest path is the first one its breadth-first or bucket
  search finds, north first, so on open floor a dash can zigzag (on the bar, 4,8 to 10,8 goes up to 6,6 and back
  down). The overlays' path preview already showed the same cells; straightening it is a tie-break in `_search()`,
  which on maps with hazards would choose other cells to enter (a rule change), so it is left for its own change.
- **Hidden traps:** frames are built from the outcome, `before` and the real sheets; a terrain flash needs a record,
  and a record on a hidden cell means it sprang (and is revealed). `TestHiddenTraps` draws an animated turn past the
  bar's plate frame by frame against the bar without one (dark and ascii), checks a path across it springs it before
  it flashes, and that the AI's view records nothing.
- **Timings:** `MOVE_STEP` 50 ms per cell (a 6-cell dash 0.3 s, capped at `MOVE_MAX` 0.6 s), `FLY_STEP` 30 ms per cell
  (a throw from 6 cells 0.15 s), `FLASH` 150 ms. A dash and a hit on the bar: about 0.45 s.
- **Screenshots** (`docs/screenshots/map-motion/`, dark, 140x40): `bar_dash_dark_preview.svg`, `bar_dash_dark_0..4.svg`
  and `_5_end.svg` (Marco closing in on Lucia across the room), `bar_throw_dark_0..5.svg` and `_6_end.svg` (Dario's
  beer bottle flying five cells to Marco, then the hit's flash).
