## Why

Turns keep a pace at the expense of their animation: a long move is squeezed into `MOVE_MAX` (0.6 s), and in the
browser the server's clock ends a motion whether or not the client has painted it, so the client starts a little
late, catches up by painting due frames together, and has the tail cut by the patch the motion's end brings. Cut,
skipped or rushed motions read badly; a fixed pace is neither needed nor wanted. The animation should finish nicely,
at fixed speeds, and how fast turns play should be a speed the player sets.

## What Changes

- Moves step at a fixed speed: `MOVE_STEP` per cell, whatever the path's length (`MOVE_MAX` goes); a long move takes
  longer. Pushes, landings and flights keep their fixed per-cell speeds (`MOVE_STEP`, `FLY_STEP`). **BREAKING** for
  the frames' timing only.
- The browser decides when a motion ends: the client reports (a new `played` message, the `play` carrying the
  motion's number) once it has painted the last frame and its time ran out, and the server ends the motion then. The
  server's own timer stays only as a fallback (the frames' total plus `MOTION_SLACK`) for a hidden or gone tab. A host
  with no client (the harness, the terminal) keeps its clock as now.
- The client paints every frame of a motion, each for its time from when it was painted: no catch-up by painting due
  frames together. The motion's effects (flames, shots, gore bursts) follow the motion's own clock, which slips with
  the frames.
- A motion speed: one multiplier (`MOTION_SPEEDS`: 0.5, 0.75, 1, 1.5, 2, 3; default 1) dividing every duration of a
  turn's animation (frames and effects), stepped with `}` (faster) and `{` (slower), set with `--motion-speed X`,
  logged, notified, shown in the sub-title when not 1, and saved in `fight.settings` beside the delay. It works in the
  terminal and in the browser.
- A key or a click still finishes a motion at once; the auto-play delay still starts after the animation.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-screen`: "Turns are animated on the map" (moves at a fixed speed, no `MOVE_MAX`); a new requirement "Motion
  speed" (the multiplier, its keys, flag and saving).
- `web-mapview`: "Animation played on the client" (the client paints every frame and reports the motion's end; the
  server's timer is a fallback; the `play` carries the motion's number).

## Impact

- `src/fights/present/map/draw.py` (`MOVE_MAX` gone, durations scaled by the speed), `src/fights/present/map/layers.py`
  (effects' `at`/`ms` from the scaled frames), `src/fights/present/map/state.py` (a motion ended by its host,
  the fallback timer), `src/fights/present/fight/logic.py`, `keys.py`, `setup.py`, `src/fights/engine/fightfiles.py`
  (the saved `motion_speed`), `src/fights/fight.py` (the flag, the Textual bindings).
- `src/fights/web/host.py` (the `played` message, the motion's number in `play`), `src/fights/web/replay.py` and
  `iconlab.py` where they play motions; the client: `web/client/src/player.ts`, `protocol.ts`, `kit/Map.svelte`, the
  effect layers (`fire.ts`, `bursts.ts`, `shots.ts`); the committed bundle rebuilt.
- Tests: `tests/test_motion.py`, `test_callouts.py`, `test_web_mapview.py`, `test_web_fight.py`, the client's tests.
- Docs: `docs/manual/map.md`, `fight-screen.md`, `command-line.md` (the keys and the flag; the generated key
  reference), `docs/dev/web.md`.
