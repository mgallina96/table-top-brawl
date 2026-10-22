## 1. Tests from the specs

- [x] 1.1 Speed: the grid-movement scenarios (default, slowed, hastened, both, never below one), plus a table of
  rounding cases over speeds 1–8.
- [x] 1.2 Rooted:
  - blocked: `--to`, dash, disengage, tackle from 2 cells, slipping away, the then-move, flee;
  - allowed: shove, drag, throw landing and acting in place.
- [x] 1.3 The three actions, as synthetic actions or a test copy: a `leg_kick` hit slows (with the narrator line), a
  `stamp_foot` hit with margin 2 roots, `sprint` hastens. Also the AI's harm values: `hastened` scores as a gain.

## 2. Engine

- [x] 2.1 `vocab.py`: `SPEED` and the three conditions (decision 1).
- [x] 2.2 `resolve.py`: `speed()` (decision 2), `_held_still()` and the `why_not()` checks (decision 3), and
  `BEAT_COND` (decision 4).
- [x] 2.3 `ai.py`: the `HARM` entries, and a check of the callers' sign (decision 4).

## 3. Content

- [x] 3.1 `data/common/actions/actions.json`: `leg_kick`, `stamp_foot`, `sprint` (decision 5), and the skill's
  `references/common_actions/` mirror.
- [x] 3.2 `balance.scenario()` makes them legal (`test_shipped_data.py` green), with the lint and the narrator-length
  warning clean.

## 4. AI bookkeeping

- [x] 4.1 Refreeze `frozen_ai.json` only if it fails.
- [x] 4.2 Rerun the roster ratings on the real data and record them against main's.

## 5. Docs

- [x] 5.1 `docs/dev/engine.md` (conditions, `SPEED`) and `docs/dev/grid.md` (speed, rooted).
- [x] 5.2 The manual's rules page (conditions, movement, the three actions). Run `uv run python docs/manual/generate.py`.

## 6. Checks

- [x] 6.1 `uv run python tests/select.py --run` green; ruff clean; pyscn grade B or better.
