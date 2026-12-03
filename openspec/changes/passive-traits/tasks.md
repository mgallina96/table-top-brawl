## 1. The model

- [ ] 1.1 The trait model in `schema.py` (on sheets and creature templates, `Field` help on each field), the lint
      (unique ids); `bloodlust` and `demoralized` in `vocab.CONDITIONS`, `BEAT_COND`, `ai.HARM`
- [ ] 1.2 Tests: "A valid trait", "An unknown condition", "An unknown trigger", "Demoralized attacks worse"

## 2. Firing

- [ ] 2.1 The end-of-turn pass in `_resolve()` and `upkeep_scene()` (design.md 2-4), `TraitFired` in `events.py`
      (the event recipe in `docs/dev/narration.md`), `ConditionApplied(cause="trait")`
- [ ] 2.2 Tests (`tests/test_traits.py`, `make_char` with tags and traits): "The alpha falls", "Too far", "A foe's
      leader doesn't count", "Bloodlust", "Not for a ghoul's death", "Refreshed, not stacked", "A down", "Out cold
      doesn't react", "Nothing changes without traits"; refreeze `tests/test_frozen_ai.py` only if it moved

## 3. Words and screens

- [ ] 3.1 Narration of `TraitFired`; test "A beat"
- [ ] 3.2 The fight's fighter details list traits; test "Shown" (the presenter harness)
- [ ] 3.3 The editor's sheet and creature forms: `traits`; test "Kept by the editor"
- [ ] 3.4 The skill: `traits` in `.claude/skills/brawl-character/` (its schema reference and its builder accept them)

## 4. Data and docs

- [ ] 4.1 `monsters.json`: tags `ghoul` on `ghoul`, `ghoul_alpha`, `ghoul_ravager`, `ghoul_omega`, plus
      `pack_leader` on the alpha and the omega; `leader_falls` and `bloodlust` traits (proposal's shape) on all four;
      `tests/test_shipped_data.py` green
- [ ] 4.2 The manual: `uv run python docs/manual/generate.py` (fields, events, conditions); the sheets and creatures
      pages explain traits; rerun a screenshot only if the fighter details' or an editor form's shot visibly changed
- [ ] 4.3 `docs/dev/engine.md` (traits run at the end of the turn, no dice; the `fresh` rule for the actor)
- [ ] 4.4 ruff; `uv run python tests/select.py --run` green within the budget; design.md's "What changed in practice"
