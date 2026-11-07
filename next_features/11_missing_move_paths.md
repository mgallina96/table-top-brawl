# A move with no path shown (to investigate)

Seen 2026-11-07 in the web fight (the lair, AI turns in the last rounds): a fighter moved and no move path was drawn
during the turn's motion. Not every time.

## What is known

- Since `821211a2` a turn's paths play with it: `do_action()` keeps `Board.turn_paths` (the board's previews just
  before the command is resolved) and `layers.path_frames()` sends them with each frame (`move` and `then` on every
  frame, `line` on the action's). With no previews the motion shows no path at all.
- The AI's turns go through the same `do_action()` (`AutoPlay.play_auto()` after `select_pick()`), so their paths are
  the board's previews of the pick.
- `select_pick()` sets `fight.dest` only from the pick's `to`. `Board.previews()` draws a `move` path only from
  `fight.dest` (or a drag's), so a pick that moves without a `to` (an action that walks on its own, e.g. "close the
  distance on X [moves next to X]") previews no path, though the actor walks.

## First guesses to check

1. The actor's walk comes from an action with no `to` (a closing step, a charge): the previews have no `move`
   path. Fix: when the outcome has a `Moved` path and the previews have none, send the outcome's path as the `move`
   (or have previews() draw a closing action's way).
2. A turn played while the previous motion is still on screen (auto-play's short delay): the new `play` finishes
   the old one, and the paths the patch at its end brings may land after the new motion's first frame.

To catch one: `?perf` on, play until it happens, then `fights-web --replay` the fight folder and step to that turn
(the replay viewer has no previews: compare with the fight's log line for that turn, its action and its `to`).
