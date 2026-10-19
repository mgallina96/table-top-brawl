## 1. Vocabulary and schema

- [ ] 1.1 Move `STYLES` to `engine/vocab.py` (re-export from `engine/resolve.py`; `engine/balance.py` reads it from there)
- [ ] 1.2 `engine/schema.py`: optional `ai_style` (one of `STYLES`, explicit null rejected) on `LoadSheet` / `Sheet`
- [ ] 1.3 Builder skill: accept `ai_style` in `build_character.py` and its reference docs

## 2. Scoring

- [ ] 2.1 `engine/ai.py`: `STYLE_WEIGHTS` (factors 0.7–1.5) and `style_of(c)` (`ai_style`, else `style`, else neutral)
- [ ] 2.2 Give `value()`'s `add()` a knob per part (damage, grapple, debuff, defense, risk, stamina) and scale by the
  style; untagged parts stay at 1
- [ ] 2.3 `value()` / `choose()` / `suggest()` take an optional `style` (default: the actor's); `rating.duel()` passes
  neutral explicitly
- [ ] 2.4 `suggest()`: add `styled heuristic − neutral heuristic` to each played-out score
- [ ] 2.5 `explain()`: "as a <style>" when not neutral

## 3. Editor

- [ ] 3.1 Sheet form: an `ai_style` enum field (blank = none) with help text; `test_form_covers_the_character_fields`
  passes

## 4. Tests

- [ ] 4.1 `tests/test_ai.py`: same clinch position, grappler's top move is a grapple and brawler's a strike
- [ ] 4.2 `tests/test_ai.py`: neutral style gives exactly the unstyled scores for every legal move of a few real sheets
- [ ] 4.3 `tests/test_ai.py`: `ai_style` overrides `style`; an unknown style plays neutral; the explanation names the
  style
- [ ] 4.4 `tests/test_ai.py`: a grappler's tied playout keeps the grapple first
- [ ] 4.5 `tests/test_rating.py`: a sheet rates the same with and without a style
- [ ] 4.6 `tests/test_schema.py`: `ai_style` accepted / rejected messages
- [ ] 4.7 Confirm no rating moves because of styles (rating duels play neutral); the roster rerun itself is a batch gate (group 6)

## 5. Docs

- [ ] 5.1 `docs/dev/ai.md` (styles, knobs, neutral lookahead judgement, neutral ratings) and `docs/dev/engine.md`
  (the sheet field `ai_style`)
- [ ] 5.2 Manual: `docs/manual/ai.md` (styles), `characters.md` (`ai_style`); `uv run python docs/manual/generate.py`

## 6. Batch gates (run once for the batch, see the batch PR)

- [ ] 6.1 The strength gate, the timing benchmarks, the `frozen_ai.json` refreeze and the roster rating rerun are run once
  at the end of the batch (`add-act-then-move`, `add-ai-personalities`, `add-cover`), not for this change alone
