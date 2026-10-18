## Context

- **The expanded map:** `set_expanded()` adds `-expanded` to the screen. The CSS then hides `#left` and the details,
  and `#right` and `#map` become 1fr × 1fr.
- **The log:** a `SelectableLog` (`#log`), written by `log_line(text, style)`. The narrator's line is written after
  every played turn as `[summary]` in `SUMMARY_STYLE`.
- **Motion** (`map-motion`): `build_animation(ev, before, after, grid)` produces frames, and `MapView.play()` runs
  them. Frames draw through the composition: tile → texture → overlay → selection → content.
- **The outcome:** the action (`ev["action"]` id and name), `ev["result"]` (hit/miss/crit), the flags (`<name>:down`,
  `:dead`, `:unconscious`, conditions), and `ev["terrain"]` (`sprung`, `at`).
- **Hidden traps:** unrevealed cells must show nothing (`shown_entry()`, the leak tests).

## Goals / Non-Goals

**Goals:**
- At a glance, on the map: what the actor did and what happened to the target.
- In the expanded map, a readable recent history.
- Big events never missed.

**Non-Goals:**
- Numbers on the map (damage figures). Like the summary, the map carries no rolls: words only.
- The subtitle line (the author declined it).
- Changing the log's content.

## Decisions

### 1. Callouts as a top layer

`callouts(ev, actor, target, grid, window) -> [Callout(cell, text, style, side)]` returns what to draw:

- **The actor's callout:** the action's `name`, cut to 12 characters. Movement-only actions (`move` set and no
  target effect) and `wait` get none.
- **The target's callout:** the first that applies of:
  - "dead", "down!", "out cold";
  - a single condition gained this turn (`BEAT_COND` words, shortened: "pinned", "prone", "dazed", "bleeding");
  - "crit!", "hit", "miss".

  A self action has no target callout.
- **A sprung trap:** "trap!" on each cell with `ev["terrain"]` `sprung`. Those are revealed by then, so nothing
  leaks.

**Placement:** a callout starts at the cell's x and is laid on the row above the fighter (the map's row − 1). If that
row is off the window or would overlap the other callout, it goes on the row below, else to the right on the same row.
It never covers the actor's or the target's own cell. Its characters replace the composed glyphs of the cells they
cover (2 characters per cell), with the callout's style on a dark background, so it's legible on any tile.

**Timing:**
- **With motion:** the actor's callout appears with the first frame, and the target's with the hit flash (or the last
  frame for a miss).
- **The hold:** both stay `CALLOUT_HOLD` after the last frame, or until the next turn starts or a key finishes the
  motion (which also clears them).
- **Without motion:** both appear when the turn resolves and are held the same way.

### 2. The strip

`#strip`, a `RichLog` in `#right` under `#map`, has `display: none` except under `-expanded`. Its height is
`STRIP_ROWS` (4), or 8, or hidden, cycled by `b` (`strip_size`, Map group, `show=False`).

**What it shows:** `log_line()` also appends to the strip, tagged `summary` (the narrator's lines) or `detail`
(everything else).
- The strip shows summaries by default. `B` (`strip_mode`, Map group, `show=False`) toggles to all lines.
- Switching redraws the strip from a bounded buffer: the last 200 lines of each kind.

**Scrolling:**
- **Following:** while scrolled to the bottom, new lines keep it at the bottom.
- **Holding:** when the user scrolls up (wheel, PgUp while it is focused), it stops following and shows a one-line
  footer "↓ N new". Scrolling back to the bottom resumes following.
- **Focus:** the strip can take focus by click, and Esc returns focus to the map.

The expanded map's height shrinks by the strip's height. Its window refits (`fit_window()`) when the size changes.

### 3. Toasts for big events

`self.notify()` is used, with a short severity and timeout, for:

- the fight being over ("Fight over: Zoie Ross is the last one standing");
- a flee or a join ("Lucia fled", "Wolf 2 joins");
- auto-play pausing, with its reason ("Auto-play paused: nobody left to fight");
- the stall line from `ai-breaks-standoffs`.

The ones that already notify keep doing so. The list is checked so none is doubled. Ordinary turns never toast.

### 4. Settings and tests

- **`--callouts on|off`:** default on, `FightApp(..., callouts=False)` by default. Not saved, like `--motion`.
- **Tests:** they turn callouts on explicitly, with tiny timings, and use the `tests/tui.py` helpers. The leak test is
  extended: an animated turn next to an unrevealed plate shows no callout on it.

## Risks / Trade-offs

- **Callouts can hide a few cells** for about a second. They are placed off the fighters, and any key clears them.
- **Fast auto-play:** at 0.4 s per turn a 1.0 s hold is cut short by the next turn. That's intended: the newest turn
  wins.
- **Reading the strip at speed** is still hard, so it holds when scrolled up. Pausing (`p`) is the way to read a past
  turn in full.

## Open Questions

None.
