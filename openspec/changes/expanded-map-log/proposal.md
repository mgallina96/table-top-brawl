## Why

With the map maximised (`M`), the log is hidden along with the rest of the left column. During auto-play, turns go by
and there's nothing on screen to say what happened: the animation shows who moved and who got hit, but not with what.
Toasts would be a poor fix: at auto-play speed they pile up in a corner over the map and vanish, with no history.

## What Changes

- **Callouts on the map.** When a turn resolves, a short label appears next to the actor: the action's name ("jab",
  "tackle", "taunt"). The outcome appears over the target:
  - "miss", in grey;
  - "hit", in the actor's side colour;
  - "crit!", bright;
  - "down!" / "out cold" / "dead";
  - one condition word when the hit gave one ("pinned", "prone", "dazed").

  A sprung trap gets "trap!" on its cell. Callouts:
  - appear in the map pane and in the expanded map;
  - show while the turn animates and `CALLOUT_HOLD` (1.0 s) after, or until the next turn, whichever comes first. With
    motion off they show for `CALLOUT_HOLD` after the turn;
  - never cover the actor's or the target's own label (they go on the row above, else below, else beside);
  - are cut to 12 characters (`…`);
  - are toggled by `--callouts on|off` (default on), and off in library use and tests (`FightApp(...,
    callouts=False)`, like `motion`).

  A pure move is not called out, since the motion shows it. Dry runs aren't called out.
- **A log strip under the expanded map.** In expanded mode a strip of `STRIP_ROWS` (4) lines across the bottom shows
  the latest turns, newest last.
  - **What it shows:** the narrator's lines by default (one per turn). `B` switches to the full log (rolls, the AI's
    explanations) and back.
  - **Size:** `b` cycles 4 lines → 8 lines → hidden.
  - **Scrolling:** it follows the newest line until the user scrolls up, then holds its place and shows "↓ N new"
    until scrolled back to the bottom.
  - **Space:** it takes rows from the expanded map only.
- **Toasts only for the big events:** the fight is over, someone fled or joined, auto-play paused (and why), and the
  fight stalled (`ai-breaks-standoffs`'s log line). These are things worth seeing even if the strip has scrolled past.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: callouts, the expanded map's log strip, toasts for big events (new requirements).

## Impact

- **`mapview.py`:** `callouts(ev, before, after, grid, window)` → positioned labels, drawn as the top layer of the
  composition (over content), in frames and in the hold.
- **`fight.py`:** the strip widget in `#right` (shown only with `-expanded`); mirroring log lines into it with their
  kind (summary or detail); `b` / `B` in the Map group (`show=False`); `--callouts`; the toasts.
- **Tests:** new `tests/test_callouts.py` (labels from outcomes, placement, cut, never over the target, a sprung trap
  only when revealed), `tests/test_fight.py` (the strip follows and holds, `b`/`B`, toasts, with `tests/tui.py`
  helpers; `TestKeys`).
- No rule, AI or narration change.
- **Order:** after `ai-varies-close-calls` (both touch `fight.py`'s turn flow).
