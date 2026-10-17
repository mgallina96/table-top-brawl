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
