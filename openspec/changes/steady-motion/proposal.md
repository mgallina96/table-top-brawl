## Why

animation-pace made the browser end its own motions and paint every frame, yet turns still play unevenly: some look
right, others look rushed or jagged, and the moves, the shots, the gore bursts and the callouts drift apart. Four
causes remain: three in the client's player (`web/client/src/player.ts`) and in how a map takes messages during a
motion, one in where the server puts the gore bursts:

1. **Frames timed from their own paint.** Each frame is due its `ms` after the display frame that painted it
   (`dueAt = now + frame.ms`), and it can only show on a later display frame. So every frame grows by up to one display
   frame, and how much depends on sub-millisecond noise in the display's timestamps. `MOVE_STEP` (50 ms) is exactly
   three display frames at 60 Hz: a step shows for 50 ms or 67 ms depending on whether the display runs a hair
   faster or slower than 60 Hz, and on a noisy display it alternates. The motion speed setting lands other durations
   on the same edge (×1.5: 33 ms; ×2: 25 ms shows as 33). The same move plays at one speed on one machine and up to a
   third slower, unevenly, on another.
2. **The effects' clock stops on every frame.** The effect clock (`Player.clock()`) is capped at the frame's `ms` and
   frozen until the next paint, so in each stretched frame the flames, shots and bursts stand still for a display
   frame, then move on: a stutter at the frames' rhythm, worst on a long walk under flames.
3. **Messages that cut the motion.** The client finishes a motion at once (`Player.finish()`: the rest painted in one
   go, effects dropped) on anything that touches the map: a `cells` op, a change of the map node's offset, size or
   cells, a measured resize of its box. The server holds back the fields it knows about (`hold_playing()`,
   `hold_ground()`), but every new field or layout effect is another way in. A cut reads as a rushed turn whose shots
   and gore vanish while its callouts appear.
4. **Gore that starts before the blow.** An `act` gore burst (a knockdown's dust, a squeeze's crack) of a one-hit
   action rides the motion's first `act` frame (`_with_bursts()`). For a shot or a throw, that frame is the flight.
   The dust starts as the shot leaves, before it lands. This is server-side and deterministic, and no client timing
   fixes it.

## What Changes

- **A motion timeline.** The player keeps one motion time that advances with the wall clock at the display's pace.
  Frame *k* is due when the motion time reaches the sum of the frames before it, rounded to the nearest display
  frame. On-time frames do not push later frames back, so a 50 ms step is three display frames at 60 Hz every time.
- **Stalls pause; they never compress.** Two rules keep animation-pace's promise (never two frames in one display
  frame, never a catch-up):
  - A display frame that comes late (a gap over `STALL_MS`) moves the motion time by one display interval, not by
    the gap.
  - The motion time never runs past the end of the next frame still to be painted.
- **One clock for everything.** The flames, shots, gore bursts and lights read that motion time (scaled by the
  motion speed, as now). It runs on continuously and only stops for a stall. Every layer reads the same value in a
  given display frame, whatever order the callbacks run in.
- **Only the user cuts a motion.** While a motion plays, the client:
  - holds a `cells` op or a new `cells` field for that map until the frames' end (painted with the after-cells);
  - redraws the frame on show, without ending the motion, when the map's offset, size, zoom or box changes.
  A key, a mouse press or a new `view` from this client still ends it at once.
- **Effects on the frame that shows their cause.** A one-hit action's `act` bursts ride the target's flash frame,
  after the flight and any fire hold. Every other effect and laid mark is checked for the same mistake.
- **Effects on the frame that shows their cause.** A one-hit action's `act` bursts ride the target's flash frame,
  after the flight and any fire hold. Every other effect and laid mark is checked for the same mistake.
- **The pace made visible.** The timing hooks (`window.__fights`) and the `?perf` readout count late frames (more
  than half a display frame past their due time), stalls and cuts with their reason. A regression shows up as a
  number instead of a feeling.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: "Animation played on the client" (frames on a motion timeline rounded to display frames, stalls
  pause it, effects on its continuous clock, messages mid-motion never cut it, only this client's input does).
- `gore-effects`: "Gore bursts play with the motion" (an `act` burst rides the frame that shows the blow land).

## Impact

- The client: `web/client/src/player.ts` (the timeline, the stall and catch-up rules, the clock, deferred cells),
  `kit/Map.svelte` (what ends a motion and what only redraws it), `timing.ts` and `perf.ts` (late frames, stalls,
  cuts), the effect layers only if their clock reads need it (`fire.ts`, `bursts.ts`, `shots.ts`, `light.ts`); the
  committed bundle rebuilt.
- The server: `_with_bursts()` in `src/fights/present/map/draw.py`; no change to the frames or their durations. `hold_playing()` stays as a second line of defence.
- Tests: `web/client/test/player.test.ts` (jittered 60 Hz and 144 Hz displays, stalls, the shared clock, deferred
  cells), the web-mapview scenarios in `tests/test_web_mapview.py` where they touch the server.
- Docs: `docs/dev/web.md` (the player's rules); no manual page or screenshot changes, because nothing the player sees
  changes except smoothness.
