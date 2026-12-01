## MODIFIED Requirements

### Requirement: Animation played on the client

When a presenter starts a motion on its map, the host SHALL send one `play` message holding the map region, the
motion's number (`motion`), its frames (each the cells it changes from the frame before and its duration in
milliseconds, from `build_animation()`'s frames drawn as `map_text(frame=...)` draws them) and no cells to show after
the last frame; the client SHALL paint every frame, at most one per display frame, each for its duration counted from
when it was painted (a display frame that comes late delays the frames after it, never paints two at once), and keep
the last one until the next patch, which SHALL hold every cell that differs from it. A frame MAY carry `ops` (patch
ops of other components that change with it: the roster's text with a hit's flash), which the client SHALL apply in
the same paint as the frame's cells; the patch with the `play` SHALL then leave those fields out (the tree held for
the client takes the last frame's). The motion's effects (flames, shots, gore bursts) SHALL run on the motion's own
clock (the frames painted so far), so they never run ahead of the frames. A patch made while the motion plays (a
worker's post, a timer) SHALL leave out the map's cells and the fields its frames paint (figures, paths, the frames'
`ops`), so it doesn't end the frames: the patch the motion's end brings holds them. Once the last frame's duration
has run out the client SHALL send `{"type": "played", "id": <map>, "motion": <number>}`, and the server SHALL end that
motion then (a `played` for a motion no longer playing is ignored) and give the presenter `MotionDone`. The server
SHALL keep a fallback: a motion the client hasn't reported SHALL end when the frames' total time plus `MOTION_SLACK`
(3 s) has passed on the session's clock, counted from when it drew the frames for the `play`. A host with no client
reporting (the presenter harness) SHALL end the motion when the frames' total time has passed, as before. A key or a
mouse press during a motion SHALL end it at once, before the input is answered, and the client SHALL drop the frames
it had left. The turn's callouts SHALL then be held for `CALLOUT_HOLD` seconds and cleared, or cleared by the next key
or mouse press.

#### Scenario: A step east

- **WHEN** a motion of a fighter walking from (2, 3) to (4, 3) is started
- **THEN** the client gets one `play` whose frames each change only the cells the walker leaves and enters, with
  `MOVE_STEP` (50 ms) each, and `MotionDone` reaches the presenter once the clock passes the total

#### Scenario: A key cuts it short

- **WHEN** a key is pressed while a motion's frames are playing
- **THEN** the presenter gets `MotionDone` before the key, and the next patch holds the after-cells

#### Scenario: The last frame stays until the next patch

- **WHEN** a motion's frames have all been painted
- **THEN** the client shows the last frame until the patch the motion's end brings, and with that patch its map is
  the server's, cell for cell

#### Scenario: A played turn on the fight screen

- **WHEN** a turn that moves its actor is played on the fight screen in a web session
- **THEN** the client gets one `play` of the fight's map with the turn's frames and the map's motion number, and the
  patch after it changes no field of the map (a changed field would draw the map again and end the frames at once)

#### Scenario: The roster's flash in the frames

- **WHEN** a jab that hits is played on the fight screen in a web session
- **THEN** each frame of the `play` that flashes the target's cell carries a `set` of the roster's text, and the patch
  with the `play` sets no roster text

#### Scenario: A worker's post mid-motion

- **WHEN** a worker posts to the fight screen (the AI turn stream's pick) while a played turn's frames are playing
- **THEN** the patch it brings holds no cells of the map and no roster text, and the patch the motion's end brings
  holds every cell that differs from the last frame

#### Scenario: The client ends the motion

- **WHEN** a web session plays a 780 ms motion and the session's clock passes 780 ms with no `played` from the client
- **THEN** the motion is still playing; once the client sends `played` with that motion's number the presenter gets
  `MotionDone` and the next patch holds the real cells

#### Scenario: A stale report

- **WHEN** the client sends `played` with the number of a motion a key already ended
- **THEN** nothing happens: no second `MotionDone`, and a motion playing now goes on

#### Scenario: The fallback for a silent tab

- **WHEN** a web session plays a 780 ms motion and the client never reports it
- **THEN** the motion ends once the clock passes 780 ms plus `MOTION_SLACK` (3 s) after the frames were drawn

#### Scenario: A late display frame delays the rest

- **WHEN** the client plays three frames of 50 ms and its second display frame comes 120 ms after the first
- **THEN** that display frame paints only the second frame, the third is painted no earlier than 50 ms later, and
  the `played` report comes no earlier than 50 ms after the third was painted

#### Scenario: A shot keeps to the frames

- **WHEN** a shot's flight effect starts at a frame that the client paints 100 ms late
- **THEN** the shot lands 100 ms later on the wall clock than its `at` plus `ms`, with the frame that shows the hit

#### Scenario: Callouts held, then gone

- **WHEN** a turn ends with a "hit" callout held and the clock passes `CALLOUT_HOLD`
- **THEN** a patch clears the callout's cells back to the map
