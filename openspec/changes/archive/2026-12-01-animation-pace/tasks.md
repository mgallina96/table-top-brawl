## 1. Fixed speeds and the speed multiplier in the frames

- [x] 1.1 `src/fights/present/map/draw.py`: remove `MOVE_MAX`; `_walk()` and `_walk_after()` step at `MOVE_STEP` a cell
- [x] 1.2 `build_animation(..., speed=1.0)`: every duration it lays divided by `speed` (moves, flights, flashes, fades,
      `ACT_BEAT`, `HIT_GAP`, the `FIRE_MS` hold), never under `FRAME_MIN`; `CALLOUT_HOLD` left as it is
- [x] 1.3 `src/fights/present/map/layers.py`: the effects' `at` and `ms` (fire, shots, gore bursts) follow the scaled
      frames (check every effect builder takes its times from the frames or the speed)
- [x] 1.4 Update the tests that pin `MOVE_MAX` (`tests/test_motion.py`, `tests/test_callouts.py`)

## 2. The motion speed setting

- [x] 2.1 `MOTION_SPEEDS` beside `DELAYS`; `FightLogic.motion_speed` (default 1.0) passed to `build_animation()` in
      `_finish_action()`
- [x] 2.2 Keys `}` (`right_curly_bracket`, faster) and `{` (`left_curly_bracket`, slower) in the Map group of
      `src/fights/present/fight/keys.py`, actions stepping like `AutoPlay.step_delay()`: log, notify, warning at the
      ends, sub-title `motion ×N` when not 1, settings saved; the Textual `FightApp` gets them through `KEY_GROUPS`
- [x] 2.3 `--motion-speed X` (positive finite, else a usage error) in the fight's argument parser and the fight
      setup; `motion_speed` saved in `fight.settings` and read by `src/fights/engine/fightfiles.py` (absent: 1.0);
      the flag wins over the saved value on `--resume`

## 3. The client ends a web motion

- [x] 3.1 `src/fights/present/map/state.py`: `MOTION_SLACK = 3.0`; `host_paced` (default False); with it, `play()` and
      `clock_from_now()` set the fallback timer to the total plus `MOTION_SLACK`; `motion_played(n)` finishes the
      motion when `n` is the one playing, else does nothing
- [x] 3.2 `src/fights/web/host.py`: the `play` message carries `motion`; the session sets `host_paced` on the top
      presenter's maps it plays to a client; `handle()` takes `{"type": "played", "id", "motion"}` and calls the map's
      `motion_played()` (then the frame goes out as after any message); check `replay.py` and `iconlab.py` play
      through the same path
- [x] 3.3 `web/client/src/protocol.ts`: `motion` on `PlayMessage`, the `played` message out
- [x] 3.4 `web/client/src/player.ts`: at most one frame per display frame, the next due its `ms` after the current
      one was painted; an `onPlayed` callback once the last frame's `ms` ran out (not when `finish()` ends it);
      `motionTime(now)` for the effects
- [x] 3.5 `web/client/src/kit/Map.svelte`: send `played` with the map's id and the play's motion number from
      `onPlayed`; the effect layers (`fire.ts`, `bursts.ts`, `shots.ts`) take their elapsed time from the player's
      motion clock
- [x] 3.6 Rebuild the committed client bundle (`docs/dev/web.md` says how) and run the client's tests

## 4. Tests (one per scenario)

- [x] 4.1 fight-screen "A long move at the same speed", "A long shot takes longer" (`tests/test_motion.py`)
- [x] 4.2 fight-screen "Faster", "Slower at the end of the ladder", "Off the ladder", "Twice as fast", "A bad value",
      "Resume keeps it" (the presenter harness, and the argument parser)
- [x] 4.3 web-mapview "The client ends the motion", "A stale report", "The fallback for a silent tab", "A played turn
      on the fight screen" (the motion number) in `tests/test_web_mapview.py` / `tests/test_web_fight.py`; the
      existing "A step east", "A key cuts it short", "A worker's post mid-motion", "Callouts held, then gone" still pass
      (the harness and the clientless sessions keep the clock's end)
- [x] 4.4 web-mapview "A late display frame delays the rest", "A shot keeps to the frames", "The last frame stays
      until the next patch" in the client's tests (`player`'s scheduled frames and clock)
- [x] 4.5 `uv run python tests/select.py --run` green inside the budget; `ruff format` and `ruff check`

## 5. Docs

- [x] 5.1 `docs/manual/map.md` and `docs/manual/fight-screen.md`: motion at fixed speeds, the speed keys and the
      sub-title; `docs/manual/command-line.md`: `--motion-speed`; rerun `uv run python docs/manual/generate.py`
      (the keys reference); no screenshot shows the new sub-title by default (speed 1), so none to rerun
- [x] 5.2 `docs/dev/web.md`: who ends a motion (the client's `played`, the fallback, clientless hosts), and the
      player's one-frame-per-display-frame rule with the effects on its clock; drop what it says about the server's
      pace
