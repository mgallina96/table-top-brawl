## Why

A turn lands on the map in one frame. The fighter is suddenly elsewhere, the target is suddenly lower, the bottle is
suddenly on the floor. On the user's own turns that's fine, since they chose it. On AI turns, and in big fights where
several AI turns pass in a row, it's hard to follow what happened without reading the log. A little motion, done the
way a board game is played, makes turns readable:

- the fighter walks;
- the blow lands;
- the bottle flies.

## What Changes

- **Animations** of a resolved turn on the map. They are display-only: the engine has already applied the turn, and
  the map only shows it with a short delay.
  - **Moves:** the fighter steps along their path, the free move, dash, disengage and closing step alike (`MOVE_STEP`
    50 ms per cell, the whole move capped at `MOVE_MAX` 600 ms by speeding up long paths).
  - **Drags:** the pair moves together.
  - **Pushes and throw landings:** the defender slides to their end cell.
  - **Thrown objects and shots:** a glyph flies along the line to the target (`FLY_STEP` 30 ms per cell).
  - **Hits:** the target's cell flashes (`FLASH` 150 ms): red for a hit, bright for a crit, nothing for a miss.
  - **Terrain effects:** a trap that springs flashes its cell.
  - **Deaths:** the label turns to the body style at the end.
- **Interruptions:** a keypress or a new turn finishes any running animation at once (the map jumps to the true
  state), so motion never slows the user down.
- **AI turns:** the auto-play delay starts after the animation ends, so each AI turn can be watched.
- **The setting:** `--motion on|off` on `fight.py`, default on, and a toggle key, `Z` (`toggle_motion`, Map group,
  `show=False`). It is off in library use and tests (`FightApp(..., motion=False)`, like
  `placement`), and the motion tests turn it on with a fake clock.
- **What the engine records:** the outcome stores what the animation needs, with no rule change: `ev["moved"]["path"]`
  (the cells walked, start excluded), the pushed and landed `from`/`to`, a throw's `line`. The narrator's summary
  doesn't read them (no digits leak).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: animations, the interruption rule, auto-play waits for them, `--motion` and `Z` (new requirements).
- `narration-output`: the paths and lines in the outcome record, not in the summary (new requirement).

## Impact

- **`resolve.py`:** record `path`, push and landing `from`/`to`, a throw's `line`, from the cells already computed (no
  dice, no rule change).
- **`mapview.py`:** `Animation` (a list of frames: cell overrides, flashes, flying glyphs), drawn over the composed
  map; `MapView.play(animation, done)`.
- **`fight.py`:** building the animation from the outcome after `do_action()`, chaining it before `start_auto()`'s
  timer, `--motion`, `Z`, finishing on any key.
- **Tests:** `tests/test_motion.py` (frames from outcomes, interruption, auto-play waits, off by default, the summary
  unchanged), `TestKeys` updated.
- No rule, AI or narration-text change.
- **Order:** after `map-overlays`. It draws through the same composition, so overlays stay on during motion.
