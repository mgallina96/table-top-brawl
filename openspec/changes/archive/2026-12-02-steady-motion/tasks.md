## 1. The motion timeline in the player

- [x] 1.1 `web/client/src/player.ts`: `STALL_MS = 50`. Measure the display interval (median of recent gaps, between
      4 and 50 ms, default 16.67) and use half of it. Keep the motion time `t` and the frames' starts. Add a lazy
      `advance(now)`, once per display-frame time: `t += min(gap, STALL_MS)`, capped at the next unpainted frame's
      end minus half an interval.
- [x] 1.2 `tick()` paints frame *k* when `t + half >= start[k]`, one per display frame, and sends `played` when
      `t + half >= total` with the last frame painted. `dueAt = now + ms` goes.
- [x] 1.3 The effect clock: `clock(now)` calls `advance(now)` and reads `startedAt + speed * t` inside a motion,
      continuous (no per-frame cap or freeze), then runs at 1 from where the motion left it. `motionTime()` is `t`.
      Check that `fire.ts`, `bursts.ts`, `shots.ts` and `light.ts` (the `effectClock` in `kit/Map.svelte`) read only
      through it.
- [x] 1.4 `defer(cells)`: the cells are appended to the after-cells while playing (painted at once when idle).
      `finish(reason)` records the cut (task 3) when it ends a motion before its natural end.

## 2. Nothing but the user cuts a motion

- [x] 2.1 `web/client/src/kit/Map.svelte`: `box.onCells` calls `player.defer()` while playing. The redraw `$effect`
      (offset, `cw`, `bg`, the measured frame, `autoW`/`autoH`, `zoom`) and the device-pixel-ratio handler redraw the
      frame on show (`drawAll()` from the node's kept cells, the effect layers placed again) without `finish()`. A new
      whole `cells` of the node while playing is deferred, not set.
- [x] 2.2 Find every caller of a map's `settle` and of `player.finish()` in `web/client/src`. Keep the ones from this
      client's own input (key, mouse press) and a new `view`, each passing its reason. Turn the rest into a defer or a
      redraw. List them in the design's "What changed in practice".
- [x] 2.3 A motion ended other than by this client's key or press (a `view`, a new `play`, the component's teardown
      on a `replace`) sends `played` for its number, so the server never waits out `MOTION_SLACK`. Add a client test.
- [x] 2.4 Close any server-side path the measurement (design, What changed in practice) found sending map changes
      mid-motion, if it is cheap. `hold_playing()` stays.

## 3. The pace on record

- [x] 3.1 `web/client/src/timing.ts`: `late`, `stalls` and `cuts` (`{reason, left}`) on `window.__fights`.
- [x] 3.2 `web/client/src/perf.ts`: the episode's summary counts frames late by more than half a display frame,
      stalls and cuts (reason per cut).

## 4. Tests (one per scenario)

- [x] 4.1 `web/client/test/player.test.ts`, on the scripted display:
      - "Even steps on a 60 Hz display", "No drift on a 144 Hz display";
      - "A hitch pauses the motion", "Short frames on a slow display", "A late display frame delays the rest";
      - "A shot moves on every display frame", "A shot keeps to the frames" (with `shots.ts`), "One clock in a display
        frame";
      - "Cells mid-motion wait for the end", "A key's cut on record", "The last frame stays until the next patch".
      Update the existing tests whose times assumed paint-relative due times.
- [x] 4.2 "A resize mid-motion": a client test of the redraw path if `Map.svelte`'s logic can be reached without a
      browser. Otherwise move it into a plain module (a small `motion` helper used by `Map.svelte`) and test that.
- [x] 4.3 The server scenarios kept as they are ("A step east", "A key cuts it short", "A played turn on the fight
      screen", "The roster's flash in the frames", "A worker's post mid-motion", "The client ends the motion", "A stale
      report", "The fallback for a silent tab", "Callouts held, then gone") still pass in `tests/test_web_mapview.py`
      and `tests/test_web_fight.py`.
- [x] 4.4 Rebuild the committed client bundle (`docs/dev/web.md` says how). Run the client's tests,
      `uv run python tests/select.py --run` (green, inside the budget), and `ruff format` / `ruff check`.

## 5. Effects tied to the moment they show

- [x] 5.1 `src/fights/present/map/draw.py` `_with_bursts()`: for an action of one hit, an `act` burst rides the
      target's flash frame. With no flash, it rides the first `act` frame after the flight and the fire hold, else the
      last frame. Areas and multi-hit actions keep the hit's first frame.
- [x] 5.2 Audit every other effect and laid mark for the same mistake: fire, shots, `release` (blood and sprays), the
      roster's flash `ops`, figures, callouts (`calls`). Each must ride the frame that shows its cause; fix any that
      doesn't. Record the audit in the design's "What changed in practice".
- [x] 5.3 Tests: gore-effects "A shot's knockdown lands with the shot" and "A thrown object's knockdown, cell by cell"
      (`tests/test_motion.py` or wherever `_with_bursts` is tested; `build_animation(gore=...)` with `fly` on and off).

## 6. Docs

- [x] 6.1 `docs/dev/web.md`: replace the player paragraph ("paints every frame, one per display frame at most...")
      and "The effects keep to the frames" with the timeline, the stall and catch-up rules, the one clock settled per
      display frame, what may end a motion (and why a redraw must not), and the new timing hooks. Add the pitfall:
      never time a frame from its own paint.
- [x] 6.2 No manual page or screenshot changes (nothing a player sees changes but smoothness). Say so in the design's
      "What changed in practice".
