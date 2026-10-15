## Context

`rating.duel()` calls `R.compel_stuck(actor, set(), scene)` and `AI.options(actor, foe, acts, set(), scene)`: the
scene is hard-wired empty. Scene tags gate common actions through `requires.env_tag` (`wall_slam`, `press`,
`throw_dirt`, `bark_rub`, and since 2026-10-15 `flee` needs `open`). `balance.scenario()` already adds an action's
`env_tag` for the per-action figures, so the editor's action panel sees them; only the ratings don't.

## Goals / Non-Goals

**Goals:**

- An optional `env` for ratings, default empty, so existing numbers and tests are unchanged.
- A "with a scene" level alongside the bare one, cheap enough for the editor.

**Non-Goals:**

- Per-scene ladders for every combination of tags (wall only, blinding only, ...).
- Making the AI prefer scene actions; `value()` already scores them like any other move.

## Decisions

- **One full scene, not every subset.** The second number uses `SCENE = {"wall", "blinding", "open"}` (the standard
  tags plus what flee needs). Rating every subset multiplies the cost; the full scene answers "how much does the
  scene help this character". Alternative: `--env` only, no second number — kept as the CLI option, but the editor
  needs a fixed choice.
- **Same seeds for both scenes.** The scene run uses the same duel seeds as the bare run, so a difference comes
  from the tags, not from different dice.
- **Only when it matters.** The editor computes the scene level only if the character's actions (own or common) can
  use any of the tags (`requires.env_tag` in `SCENE`), otherwise reports "no scene actions" and skips the cost.
  Every humanoid has the common `wall_slam` / `press` / `flee`, so in practice the baselines also gain from the
  scene: the reference opponent plays in the same scene, which keeps the ladder meaning "a level-N person in this
  scene".
- **Flee is a loss in rated duels** (as `duel()` already scores it), so `open` doesn't reward running away.

## Risks / Trade-offs

- [Two ladders double the editor's rating time] → computed after the bare one, in the same worker, cancellable
  through `stop`; skipped when no scene action applies.
- [With `open`, `fear` now makes opponents actually flee, ending duels early] → that is the real effect of the
  move in an open scene; the bare number keeps the old meaning.

## Open Questions

- Should `blinding` be part of the default scene? It changes conditions for everyone and may dominate the result.
