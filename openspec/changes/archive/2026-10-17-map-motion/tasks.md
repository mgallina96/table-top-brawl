## 0. Before starting

- [x] 0.1 `map-overlays` is merged and archived; rebase on main

## 1. Engine record

- [x] 1.1 `resolve()` records `moved.path`, `pushed_from` / `pushed_to`, `landed_from`, `line` (no dice, no rule
  change); the summary is identical with and without them (test); `tests/test_frozen_ai.py` unchanged

## 2. Animations

- [x] 2.1 `mapview.Animation`, `Frame`, `build_animation(ev, before, after, grid)` (design Decision 2)
- [x] 2.2 `map_text(..., frame=)` draws overrides and hides moved fighters' end cells during frames
- [x] 2.3 `MapView.play()` on a timer, `playing`, `finish_motion()`

## 3. Fight screen

- [x] 3.1 `do_action()` takes a `before` snapshot, plays the animation, continues in `done()`; the auto-play delay
  after it; `.` finishes and plays
- [x] 3.2 Any key or click finishes a running animation first; `begin_turn()` finishes one
- [x] 3.3 `--motion on|off`, `FightApp(..., motion=False)` default, `Z` toggle (Map group, `show=False`, logged, in
  the sub-title); `TestKeys` updated

## 4. Tests

- [x] 4.1 `tests/test_motion.py`: frames from outcomes (a dash's path, a throw's line and flash, a push slide, a miss
  without a flash, a terrain flash, `MOVE_MAX` capping a long path)
- [x] 4.2 App tests with tiny timings: animation plays and ends on the real state; a key finishes it and still acts;
  the auto-play delay starts after `done()`; off by default; dry runs not animated (with `tests/tui.py` helpers)
- [x] 4.3 `uv run pytest -n auto` green

## 5. Docs

- [x] 5.1 CLAUDE.md: motion (what is animated, interruption, auto-play timing, `--motion`, `Z`), the outcome's new
  keys; a short screen recording or SVG sequence in the PR
