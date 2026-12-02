## MODIFIED Requirements

### Requirement: Animation played on the client

When a presenter starts a motion on its map, the host SHALL send one `play` message holding the map region, the
motion's number (`motion`), its frames (each the cells it changes from the frame before and its duration in
milliseconds, from `build_animation()`'s frames drawn as `map_text(frame=...)` draws them) and no cells to show after
the last frame; the client SHALL keep the last frame until the next patch, which SHALL hold every cell that differs
from it.

The client SHALL play the frames on a motion timeline:

- The motion time starts at 0 on the display frame that paints the first frame, and each display frame moves it by
  that frame's gap, at most `STALL_MS` (50 ms).
- Frame *k* SHALL be painted on the first display frame where the motion time plus half the display's frame interval
  reaches the sum of the durations of the frames before it.
- At most one frame SHALL be painted per display frame. The motion time SHALL never pass the end of the next frame
  still to be painted.

So an on-time frame never moves the frames after it, a duration is rounded to the nearest display frame, and a late
display frame pauses the motion instead of compressing it.

A frame MAY carry `ops` (patch ops of other components that change with it: the roster's text with a hit's flash),
which the client SHALL apply in the same paint as the frame's cells; the patch with the `play` SHALL then leave those
fields out (the tree held for the client takes the last frame's).

The motion's effects (flames, shots, gore bursts, their light) SHALL run on the motion time, scaled by the motion
speed. Inside a motion it is continuous between display frames and stops only where the motion time does. Every
layer SHALL read the same value within one display frame.

A patch made while the motion plays (a worker's post, a timer) SHALL leave out the map's cells and the fields its
frames paint (figures, paths, the frames' `ops`). Whatever reaches the client for a playing map SHALL NOT end its
frames:

- a `cells` op, or new cells of the map's node, SHALL be painted after the last frame;
- a change of the map's offset, size, zoom or box, or of the device-pixel ratio, SHALL redraw the frame on show and
  keep the motion playing.

Only this client's own input (a key, a mouse press) and a new `view` SHALL end a motion early. A motion ended other
than by this client's key or press (a `view`, a new `play`, the map's component replaced) SHALL still send `played`
for its number.

Once the motion time reaches the frames' total, with the last frame painted, the client SHALL send
`{"type": "played", "id": <map>, "motion": <number>}`, and the server SHALL end that motion then (a `played` for a
motion no longer playing is ignored) and give the presenter `MotionDone`. The server SHALL keep a fallback: a motion
the client hasn't reported SHALL end when the frames' total time plus `MOTION_SLACK` (3 s) has passed on the
session's clock, counted from when it drew the frames for the `play`. A host with no client reporting (the presenter
harness) SHALL end the motion when the frames' total time has passed, as before.

A key or a mouse press during a motion SHALL end it at once, before the input is answered, and the client SHALL drop
the frames it had left. The turn's callouts SHALL then be held for `CALLOUT_HOLD` seconds and cleared, or cleared by
the next key or mouse press.

The client SHALL record its pace in `window.__fights`:

- `late`: each painted frame's paint time minus its due time on the timeline;
- `stalls`: each display-frame gap over `STALL_MS`;
- `cuts`: each motion ended before its natural end, with its reason and the ms left.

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
  patch after it changes no field of the map (a changed field would draw the map again)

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

#### Scenario: Even steps on a 60 Hz display

- **WHEN** the client plays eight frames of 50 ms on display frames 16.67 ms apart, each display frame's time off by
  up to 0.3 ms either way (alternating early and late)
- **THEN** every frame after the first is painted exactly three display frames after the one before, and `played`
  goes out three display frames after the last

#### Scenario: No drift on a 144 Hz display

- **WHEN** the client plays ten frames of 50 ms on display frames 6.94 ms apart
- **THEN** each frame *k* is painted within half a display interval (3.5 ms) of 50·*k* ms after the first, and the
  last no later than 453.5 ms after the first

#### Scenario: A hitch pauses the motion

- **WHEN** the client plays four frames of 50 ms on a 60 Hz display, and one display frame comes 200 ms after the one
  before, while the second frame shows
- **THEN** that display frame paints the third frame only (the motion time moves 50 ms, not 200). The fourth is
  painted three display frames later, and no display frame paints two frames.

#### Scenario: Short frames on a slow display

- **WHEN** the client plays ten frames of 30 ms on a display that manages a frame every 50 ms
- **THEN** each display frame paints one frame, in order, and the effect clock at each paint equals the sum of the
  durations of the frames before it

#### Scenario: A shot moves on every display frame

- **WHEN** a shot's flight effect of 150 ms plays across frames of 50 ms on a 60 Hz display
- **THEN** its position changes on every display frame of its flight (no display frame where it stands still), and it
  lands with the frame that shows the hit

#### Scenario: A late display frame delays the rest

- **WHEN** the client plays three frames of 50 ms and its second display frame comes 120 ms after the first
- **THEN** that display frame paints only the second frame, the third is painted three display frames of 16.67 ms
  later, and the `played` report comes three display frames after the third

#### Scenario: A shot keeps to the frames

- **WHEN** a shot's flight effect starts at a frame that the client paints on a display frame 120 ms after the one
  before
- **THEN** the shot lands 70 ms later on the wall clock than its `at` plus `ms` (the gap less `STALL_MS`: the time
  the motion paused), with the frame that shows the hit

#### Scenario: One clock in a display frame

- **WHEN** an effect layer reads the effect clock in a display frame before the player's own callback runs in it, and
  another layer reads it after
- **THEN** both read the same value, and it is the one the player paints that display frame's frame at

#### Scenario: Cells mid-motion wait for the end

- **WHEN** a `cells` op for the playing map arrives while its second of four frames shows
- **THEN** the third and fourth frames are painted on their own display frames, the op's cells are painted after the
  fourth, no cut is recorded and `played` goes out as for an uncut motion

#### Scenario: A resize mid-motion

- **WHEN** the map's box is resized while a motion's second of four frames shows
- **THEN** the map is drawn again at the new size showing the second frame, the motion plays on to `played`, and no
  cut is recorded

#### Scenario: A key's cut on record

- **WHEN** a key is pressed with 300 ms of a motion's frames left
- **THEN** the frames left are painted at once, its effects are dropped, and `window.__fights.cuts` gets
  `{"reason": "key", "left": 300}`

#### Scenario: A view ends a motion and reports it

- **WHEN** a `view` arrives while a motion's second of four frames shows
- **THEN** the frames left are painted at once and the client sends `played` with that motion's number

#### Scenario: Callouts held, then gone

- **WHEN** a turn ends with a "hit" callout held and the clock passes `CALLOUT_HOLD`
- **THEN** a patch clears the callout's cells back to the map
