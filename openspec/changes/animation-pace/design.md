## Context

A played turn becomes a list of frames (`build_animation()`, `fights.present.map.draw`), each with a duration. The
terminal app (`FightApp`, `whole_motion` off) shows them one by one on its timers, so a frame always gets its time.
A presenter host (`whole_motion` on: the web, the replay viewer, the harness) runs one timer for the whole motion;
in the web the host sends the frames as one `play` and the client's `Player` (`web/client/src/player.ts`) paints them.
The server's timer (restarted when the frames are drawn, `MapState.clock_from_now()`) ends the motion: `MotionDone`,
the patch with the real cells, the next turn. The client starts later than that clock (the message's trip, its parse,
the first display frame), paints frames that came due during a late display frame together to keep the server's
pace, and finishes what is left when the end patch's `cells` op arrives. Durations are fixed per kind: `MOVE_STEP` a
cell but a whole move capped at `MOVE_MAX`, `FLY_STEP` a cell of a flight, `HIT_FLASH`/`HIT_FADE_STEP`, `ACT_BEAT`,
`HIT_GAP`, `FIRE_MS`. The effects the client draws on layers of its own (web-fire-areas, gore-effects,
web-shot-lines) carry `at` and `ms` in the motion's milliseconds and run on the wall clock from the first frame.

## Goals / Non-Goals

**Goals:**
- Motion at fixed speeds: a longer move or flight takes longer.
- The animation finishes before the turn goes on, in the browser too; nothing squeezed to keep a pace.
- One speed setting the player controls, in both front ends, saved with the fight.

**Non-Goals:**
- Changing what the frames show or their order (the beats, the flashes, the hit-by-hit marks stay).
- The auto-play delay (it stays, counted after the animation as now) and the AI turn stream.
- Making a skipped motion (a key, a click) play on: input still finishes it at once.

## Decisions

1. **Speed in `build_animation()`, not in the players.** `build_animation(..., speed=1.0)` divides every duration it
   lays (frames, and the effects' `at`/`ms`, which `layers` derives from the frames) by `speed`. One place, both
   front ends, and the web's effects stay in step with the frames for free. Alternative: scale at play time in
   `MapState.play()` and in the client — two places, and the effects' timings would have to be rescaled separately.
   `CALLOUT_HOLD` (reading time after the motion) is not scaled.
2. **`MOVE_MAX` removed, not raised.** A cap is a fixed time by another name; the speed setting is the answer to
   long moves. `_walk()` and `_walk_after()` step at `MOVE_STEP`.
3. **The client ends a web motion.** The `play` message gets `motion` (the map's motion number). When the `Player`
   has painted the last frame and its `ms` ran out it calls back; `Map.svelte` sends `{"type": "played", "id": cid,
   "motion": n}`. `Session.handle()` passes it to the map's `MapState.motion_played(n)`, which finishes the motion if
   that one is still playing (a stale number is ignored). The host marks the maps it plays this way
   (`MapState.host_paced = True`, set by the web host for the top presenter's maps); for them `play()` and
   `clock_from_now()` start the fallback timer at the frames' total plus `MOTION_SLACK` (3 s) instead of the total.
   Without a client (the harness, `test_*` sessions with no socket, the replay's tests) nothing sets `host_paced` and
   the clock ends the motion as now, so the harness scenarios keep their timing. Alternative: the server keeps the
   clock but adds slack — still a pace, still cuts on a slow display.
4. **The `Player` paints every frame.** `tick()` paints at most one frame per display frame; the next is due its
   `ms` after the one before was painted (`dueAt = now + frame.ms` at paint time), so a late display frame delays the
   rest instead of compressing it. `finish()` stays for input and views. The player keeps a motion clock (`motionTime(now)`:
   the `ms` of the frames painted before the current one, plus the time since it was painted, capped at its `ms`),
   and the effect layers (`fire.ts`, `bursts.ts`, `shots.ts`) read their elapsed time from it instead of `now - t0`,
   so a flame or a shot never runs ahead of the frames.
5. **The setting.** `MOTION_SPEEDS = (0.5, 0.75, 1, 1.5, 2, 3)` beside `DELAYS`; `FightLogic.motion_speed` (default
   1.0), `--motion-speed X` (a positive finite number, else an argparse error), saved as `motion_speed` in
   `fight.settings` and read back on resume (absent: 1.0). Keys `right_curly_bracket` (`}`, faster) and
   `left_curly_bracket` (`{`, slower) in the Map group, stepping to the nearest rung like `step_delay()`, a warning at
   either end; each change logged ("Motion speed: ×1.5"), notified and shown in the sub-title (`motion ×1.5`) when not
   1. A change applies from the next motion.

## Risks / Trade-offs

- [Long turns get long: a 30-cell dash is 1.5 s] → the speed setting and the skip key; the default stays `MOVE_STEP`.
- [A hidden tab paints nothing, so a web fight in the background waits the fallback each turn] → `MOTION_SLACK` keeps
  it moving at frames' total + 3 s; acceptable for a tab nobody watches.
- [A client that never reports (an old bundle)] → the fallback; the bundle is committed with the server, so it is
  only a stale cached tab.
- [The effect layers' timing change could desynchronise flames from frames] → they read the player's motion clock;
  the client tests check a late display frame delays a shot's landing with the frames.

## Migration Plan

`fight.settings` without `motion_speed` reads as 1.0. No data or rule change; replays and saved fights load as before.

## Open Questions

None.

## What changed in practice

- **The effects' own durations and the speed.** Dividing the frames by the speed scales the effects' `at` and `ms`,
  but not the client's own durations of an effect (a flame's burn, FIRE_MS; a crack's CRACK_MS, dust's DUST_MS; the
  flames' light). So the `play` carries `speed` (when not 1, from `Animation.speed`, kept on `MapState.anim_speed`),
  and the player's effect clock (`Player.clock()`) runs `speed` times as fast while the motion plays, the effects'
  `at` and `ms` multiplied by it: a flame at speed 2 burns in half the time, as its hold frame does. Between motions
  the clock runs at 1.
- **The motion clock is one clock for every effect layer.** Rather than `motionTime()` per layer, each layer (fire,
  bursts, shots, and the light layer's transients) takes a `clock` from wall ms to the player's effect clock: the
  wall clock stopped while a frame waits past its ms. It goes on across motions, so effects still dying down from the
  last motion keep their times. `motionTime(now)` is there too (the cut test in `finish()` reads it).
- **`host_paced` is set when the `play` goes out.** The presenter's own `clock_from_now()` runs while the frames are
  drawn, before the host knows it will send them; `Session.client_paced()` sets `host_paced` (only with a client to
  send to, `send`) and starts the fallback again from then. A `played` drains the presenter's map events at once
  (MotionDone), as a key does.
- **`build_animation()` scales in its `add()`**, so every duration it lays goes through one place (never under
  FRAME_MIN); `_beat_before_action()` takes the scaled beat.
- **One screenshot reran after all**: the keys screen (`keys`) lists the two new keys, which moves its scrollbar's
  thumb; `test_the_same_pictures` caught it.
