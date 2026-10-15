## 1. Thread the scene through the duels

- [ ] 1.1 Save the current roster ratings as before-numbers
- [ ] 1.2 Add `env: frozenset = frozenset()` to `duel()`, `rung()` and `rate()`; use it in `R.compel_stuck` and
  `AI.options`
- [ ] 1.3 Add `SCENE = frozenset({"wall", "blinding", "open"})` and `scene_tags(char, pool)`: the tags in `SCENE` that
  the character's actions ask for

## 2. Reporting

- [ ] 2.1 `rate(..., scenes=True)` adds `scene_level` (same seeds) when `scene_tags()` is not empty, else
  `scene_level: None` with a reason
- [ ] 2.2 `describe()` prints the scene level when present
- [ ] 2.3 CLI: `--env TAGS` (rate in that scene) and `--scenes` (bare + full scene)

## 3. Editor

- [ ] 3.1 `compute_rating()` passes `scenes=True`; the cache key includes it
- [ ] 3.2 `render_rating()` shows the scene level and the env-gated actions it unlocked

## 4. Tests

- [ ] 4.1 Rating without tags is identical to before (compare to 1.1 for a few sheets)
- [ ] 4.2 A synthetic character with a `wall`-gated own action uses it only when rated with `wall`
- [ ] 4.3 No `flee` in duels without `open` (monkeypatched `R.resolve` as in `test_the_ai_only_plays_legal_moves`)
- [ ] 4.4 `scene_level` is None for a character with no scene actions
- [ ] 4.5 `test_rating.py` ladder and frail < elite still pass

## 5. Docs

- [ ] 5.1 `CLAUDE.md` strength rating section: scene tags, the standard scene, the editor line
