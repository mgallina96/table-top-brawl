## Why

Rating duels always run with no scene tags (`env = set()`), so every action gated by `requires.env_tag` never comes
up: `wall_slam`, `press`, `throw_dirt`, `bark_rub`, and now `flee`, which needs `open`. A character whose style
depends on the scene is rated as if it never mattered.

## What Changes

- `rate()`, `rung()` and `duel()` take an optional set of scene tags, passed to every `why_not` / `options()` call
  in the duels (default: none, so today's numbers don't change).
- The rating can report a second level "with a scene" (the standard tags `wall`, `blinding`, `open`) next to the
  bare one, so a scene-dependent character shows its range.
- CLI `python -m fights.engine.rating --env wall,blinding,open` rates in that scene; `--scenes` reports bare and full-scene levels.
- The editor's rating panel shows the scene level when it differs from the bare one, and names the env-gated
  actions it unlocked.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `strength-rating`: ratings can be played in a scene with tags; the default stays a bare scene.

## Impact

- `src/fights/engine/rating.py`: `env` parameter threaded through `rate()` / `rung()` / `duel()`; `describe()`.
- `editor.py`: `compute_rating()` / `render_rating()`; the rating cache key includes the scene.
- Fleeing becomes possible in rated duels with `open` (a loss for the one who flees); the AI only flees when a
  compulsion leaves nothing else, so this mostly matters for `fear` and wanting to yield.
- `tests/test_rating.py`, `CLAUDE.md`.
