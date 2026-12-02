## Context

A played turn reaches the browser as one `play`: frames, each with the cells it changes and its `ms`
(`build_animation()` durations: `MOVE_STEP` 50, `FLY_STEP` 30, `HIT_FLASH` 100, `HIT_FADE_STEP` 60, `ACT_BEAT` 300,
`HIT_GAP` 120, `FIRE_MS` 900, all divided by the motion speed), plus effects with `at`/`ms` (flames, shots, gore
bursts). `Player` (`web/client/src/player.ts`) paints them on `requestAnimationFrame` and reports `played`.

Today, from animation-pace:

- `tick()` paints frame *k* and sets `dueAt = now + ms`. Frame *k+1* paints at the first display frame with
  `now >= dueAt`.
- The effect clock is a segment anchored at each paint, running at `speed` and capped at the frame's `ms`.
- `finish()` runs on `box.onCells` (a `cells` op), on the redraw `$effect` (the node's `cells`, `offset`, `cw`, `bg`,
  the measured `frame`, `autoW`/`autoH`, `zoom`), on a device-pixel-ratio change and on `settle` (a view or input).

Display frames come at ~16.67 ms (60 Hz) with sub-millisecond jitter. Their timestamps are vsync times, so a 50 ms
due time sits exactly on the third display frame's edge.

### Measured before the change

A real web `Session` was driven on the shipped data: Battlefield and Urban Battlefield, about 160 motions, layers
on. The simulated client sent `played` after the frames' display-frame-rounded time. Scripts are in `.scratch/`:
`motion_probe.py` and `motion_analyze.py`.

- **No server message cut a motion.** Each `play` comes with one patch from the auto timer (`set map {living}`,
  `set mappane {sub}`, log ops). The stream's mid-motion posts produced empty patches, because `hold_playing()`
  strips them.
- **Cuts happen on the client.** Mouse, `sizes` and devicePixelRatio were not simulated. The suspects are the
  client's own redraw triggers: the ResizeObserver when the pane's sub-title or a layout shift changes the map's box,
  `bg` on a focus change, and a `replace` of an ancestor. Decision 4 covers all three.
- **A cut motion never sends `played`.** `finish()` doesn't call `onPlayed`, so after any cut that wasn't the
  server's own (key or press) the turn waits `MOTION_SLACK`, 3 s. That alone reads as an erratic pace. See
  decision 4: a `view` or a replace that ends a motion sends `played` for it.
- **Frame durations seen:** 50 ms (MOVE_STEP), 60 (HIT_FADE_STEP, the most common: 3.6 display frames, shown as
  66.7 today), 100, 120, 300, and fire holds of about 1000–1290 ms. Most are not multiples of 16.67, which is why the
  timeline rounds to the nearest display frame instead of always later.
- **The gap between turns** (`played` to the next `play`) is 0.5–5.4 s: `handle(played)` about 300 ms, the turn's
  resolve and `motion_frames()` about 500 ms (up to 1.3 s), the delay, and on big maps the AI. Out of scope here.

## Goals / Non-Goals

**Goals:**
- The same motion plays at the same speed and evenness on every display, every time: on-time frames show for their
  `ms`, rounded to the nearest display frame, with no drift.
- Moves, flights, flashes, flames, shots, bursts, lights and callouts stay in step: one motion time.
- A motion ends early only because this client's user asked (a key, a press) or the screen changed (a new `view`).
- A stall (a busy main thread, a hidden tab coming back) pauses the motion. It never compresses or skips frames.
- The pace can be measured: late frames, stalls and cuts are counted where the benchmark and `?perf` read them.

**Non-Goals:**
- Changing the frames, their durations, the motion speed setting or `MOTION_SLACK`.
- Making the map's per-frame drawing cheaper. Stalls come from there; that is the `?perf` readout's job. This change
  stops stalls from also breaking the rhythm.
- The terminal app (frozen at `tui-last`).
- The gap between two turns (the AI, the auto-play delay, `CALLOUT_HOLD`).

## Decisions

### 1. A motion timeline, not paint-relative due times

The player keeps `t`, the motion time in frame ms, and `start[k]`, the sum of the `ms` of the frames before *k*.
`t` starts at 0 on the display frame that paints frame 0 and advances by each display frame's gap (see decision 2).
Frame *k* is painted on the first display frame where `t + half >= start[k]`, where `half` is half the display's
frame interval.

- The interval is measured as the median of the last display-frame gaps, between 4 and 50 ms, defaulting to 16.67.
- Rounding to the nearest display frame (the `half`) is what removes the 3-or-4-frames flip at 60 Hz. The fixed
  timeline is what removes the drift: a frame painted a little late or early doesn't move the ones after it.
- `played` goes out on the first display frame where `t + half >= total`, with the last frame painted.
- Alternative: keep `dueAt = now + ms` but subtract the lateness. That is the same thing done per frame and is harder
  to reason about with stalls.
- Alternative: snap the server's durations to multiples of 1/60 s. That doesn't help 144 Hz or VRR displays, and the
  jitter at the edge stays.

### 2. Stalls pause the timeline; nothing catches up

Each display frame moves `t` by `min(gap, STALL_MS)` with `STALL_MS = 50`. Then `t` is capped at
`start[k+1] - half - ε`, where *k* is the next frame still to paint, so that frame is the only one due.

- With 50 ms frames at 60 Hz the cap never bites.
- With frames shorter than a display frame (30 ms flight cells on a busy display), it holds `t` back. Each still
  gets its own display frame, and the effects wait with them.
- One dropped display frame (a 33 ms gap) keeps the timeline. A long hitch (120 ms) moves it by 50 ms: the motion
  resumes where it was, instead of jumping.

This keeps animation-pace's scenarios: "A late display frame delays the rest" and "A shot keeps to the frames" still
hold. The late frame still pushes the rest back, by the stall, not by the rounding.

### 3. One clock, settled once per display frame

`t` is a pure function of the display frames seen so far, so it is computed lazily: `advance(now)` does the step
above only when `now` is a display-frame time not yet seen.

- Both `tick(now)` and `clock(now)` call `advance(now)` first. The fire, burst, shot and light layers then get the
  same value in a display frame whichever `requestAnimationFrame` callback runs first.
- The cap uses the same *k* the tick then paints.
- The effect clock while a motion plays is `startedAt + speed * t`. Between motions it runs at 1 from where the
  motion left it, as now, so effects still dying down keep their times.
- Today's per-frame cap and freeze go: the clock is continuous inside a motion.
- `motionTime()` returns `t`.

### 4. What may end a motion

While the player plays, `Map.svelte`:

- **holds** a `cells` op of its map (`box.onCells`) and a new whole `cells` of the node: `player.defer(cells)`
  appends them to the after-cells (painted, in order, after the last frame). The patch the motion's end brings
  overrides them as before.
- **redraws** the frame on show, keeping the motion, for a change of `offset`, `cw`, `bg`, the measured `frame`,
  `autoW`/`autoH`, `zoom` or the device-pixel ratio. The grid holds the frame painted so far (the frames' cells are
  kept in the node: `keepCells()`), so `drawAll()` from it draws that frame at the new size. The effect layers are
  placed again (`placeFire()`).
- **finishes** only on `settle` from this client's own input (a key, a mouse press: `keySent()`, the map's `down`) or a
  new `view`.

`finish()` takes a reason (`"key"`, `"press"`, `"view"`, `"stale"`). It is recorded (decision 5), and a cut short of
the natural end still drops the effects.

A motion ended by anything but this client's key or press still sends `played` for its number (a `view`, a remount
dropping the player, a new `play` replacing it). Otherwise the server waits out `MOTION_SLACK`. A key or press needs
none: the server ended the motion before answering it, and a stale `played` is ignored anyway. A remounted map
(a `replace`) sends `played` from the old player's teardown.

The server keeps `hold_playing()` and `hold_ground()`. They save bytes and keep the end patch's diff right, and the
client no longer depends on them being complete.

### 5. The pace on record

`timing.ts` (`window.__fights`) gets:

- `late`: per painted frame, its paint time minus the timeline's due time, in ms;
- `stalls`: the gaps over `STALL_MS`;
- `cuts`: one `{reason, left}` per `finish()` before the natural end, `left` being the frames' ms left.

`perf.ts` episodes show the counts: frames late by more than half a display frame, stalls, cuts. `framePainted()`
stays. No test asserts wall-clock speed; the client tests drive a scripted display.

## Risks / Trade-offs

- [A deferred `cells` op that was meant to show now (a server-side correction mid-motion)] → it shows when the frames
  end, at most the motion's length later. The end patch is authoritative anyway.
- [A resize mid-motion redraws a frame whose node cells are the frame's, not the server's] → that is what animation-pace
  already relies on: the node's cells follow the frames (`keepCells()`).
- [`STALL_MS` too small pauses on ordinary jank; too large lets a hitch skip] → 50 ms is three display frames at 60 Hz;
  one dropped frame keeps the timeline, a real hitch pauses. A constant, easy to tune.
- [Effect layers with their own `requestAnimationFrame` order] → the lazy `advance(now)` makes the order irrelevant;
  a client test runs a layer's clock read before and after the tick in the same display frame.

## Migration Plan

Client-only, the bundle is committed with the server. No message changes; `played` and `play` stay as they are.

## Open Questions

None.

## What changed in practice

- **The catch-up rule (decision 2).** The cap `t <= start[k+1] - half - ε` alone left the effect clock ahead of the
  frame painted on a slow display (ten 30 ms frames on a 50 ms display: the clock read 35, 85, ... at the paints, not
  30, 60, ...), against the scenario "Short frames on a slow display". The player instead sets `t` back to the start
  of the frame it paints when that frame is late by more than half a display frame, or when its own end is reached too
  (the frame after it due as well, or `played` for the last). On-time frames are never late by more than half, so
  they still never move the frames after them; a hitch, a slow display and a frame shorter than a display frame wait
  with their effects. The upshot is the same: one frame a display frame, no catch-up.
- **The display interval** is the median of the last nine gaps within 4..50 ms (a stall's gap is not the display's
  interval: one 120 ms gap made half 25 ms and painted the next frame a display frame early).
- **One clock** is a pure function: `settle(now)` is what the display frame at `now` would make of `t`, and
  `clock(now)` reads it without committing; the tick commits it once per display frame. A layer reading before or
  after the player's callback gets the same value, and a read at `performance.now()` between display frames gets the
  time in between.
- **What ends a motion (task 2.2).** The callers found: `App.svelte`'s `view` (kept, reason `view`); the Map's
  `box.onCells` (now a defer); the Map's redraw `$effect` (now a redraw, `motion.ts`'s `MapMotion`); the
  device-pixel-ratio handler (now a redraw); `Player.play()` replacing a running motion (kept, reason `stale`). A
  key or a press used to reach the player only through the server's patch (its `cells` op): with the op deferred,
  the client now ends the motions itself before sending a key (`App.svelte`'s keydown and a footer key's click,
  `key`) or a press on a map (the Map's mousedown, `press`), through `settleMaps()` in `maps.ts`. A typed character
  (`text`) and a click on a component don't end a motion on the server, so they don't on the client either.
- **Whole cells of another shape** (another map in the same node) can't wait for the frames: `MapMotion` ends the
  motion as `stale` (reported `played`) and takes them. Whole cells of the same shape are deferred as a patch of every
  cell.
- **The map torn down mid-motion** (a `replace` of an ancestor) ends its player as `stale` in the component's teardown,
  which sends `played` for its number. A `view` already ended it (`settleMaps("view")`), so nothing is sent twice.
- **Cuts on record.** Every `finish()` of a running motion is a cut (`{reason, left}`), including one within
  CUT_SLACK_MS of the end; CUT_SLACK_MS now only decides whether a key's or a press's cut drops the effects.
- **The resize scenario's test (task 4.2)** runs on `motion.ts`, the plain module `Map.svelte` drives.
- **The server (task 2.4).** The measurement found no server path sending map changes mid-motion; nothing to close.
- **The audit (task 5.2).** One-hit `act` bursts rode the flight (fixed: they ride the flash, past the flight and
  the fire hold; with no flash the action's first frame past them, else the last frame). The same mistake was in
  areas and actions of several hits: a hit's "first frame" was its flight's, so a burst of shots' knockdown dust left
  with the shot. Fixed in `_strikes()`: a hit's blow frame is its first past the flight (its flash or its flames),
  which keeps the spec's "the frame that shows the blow land, never a frame before it". The rest hold: the flames
  start on the flash (several hits) or on the hold frame after the flight (one hit); shots are the flight itself;
  `release` (the hit's blood and sprays) rides the flash or the flames' frame, else the hit's last frame; the
  roster's flash `ops` are made per frame from the frames' flashes; the figures follow the frames' fighters; the
  target's callout starts on the hit's flash (a miss: the first action frame once nothing flies), another struck
  fighter's on the first flash on their cell, the actor's with the action's first frame (the throw itself).
- **No manual page or screenshot changes (task 6.2):** nothing a player sees changes but the smoothness.
