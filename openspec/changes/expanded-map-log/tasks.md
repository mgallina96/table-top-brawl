## 0. Before starting

- [x] 0.1 `ai-varies-close-calls` is merged and archived; rebase on main

## 1. Callouts

- [x] 1.1 `mapview.callouts()` (design Decision 1: texts, placement, cut, never over the actor or target, "trap!"
  only for sprung traps); drawn as the top layer in frames and during the hold
- [x] 1.2 `fight.py`: shown after each played turn (with motion: timed with the frames; without: at once), held
  `CALLOUT_HOLD`, cleared by the next turn or a key; none for dry runs; `--callouts on|off`,
  `FightApp(..., callouts=False)` default

## 2. Strip

- [x] 2.1 `#strip` in `#right`, shown only with `-expanded`; `log_line()` mirrors into it tagged summary/detail
  (bounded buffers); `b` cycles 4 → 8 → hidden, `B` toggles summaries/full (Map group, `show=False`); `TestKeys`
- [x] 2.2 Follow and hold ("↓ N new"); the expanded map's window refits when the strip's size changes

## 3. Toasts

- [x] 3.1 Toasts for the fight's end, flee, join, auto-play pause (with reason), the stall line; none doubled; no
  toast for ordinary turns

## 4. Tests

- [x] 4.1 `tests/test_callouts.py`: labels from outcomes (hit, miss, crit, down, dead, a condition, a self action, a
  pure move), placement near edges, the 12-character cut, never over the actor or target, the hidden plate (no
  callout before it springs)
- [x] 4.2 `tests/test_fight.py` (`tests/tui.py` helpers): callouts appear and clear; the strip follows, holds and
  resumes; `b`/`B`; toasts for the listed events only
- [x] 4.3 `uv run pytest -n auto` green; `tests/test_frozen_ai.py` and the frozen drawing unchanged

## 5. Docs

- [x] 5.1 CLAUDE.md: callouts, the strip, `b`/`B`, `--callouts`, the toasts; screenshots in the PR (the expanded
  warehouse with the strip, a callout on the bar) (the PR has no images: the implementer couldn't attach any)
