## Why

Every AI-played fighter currently picks moves the same way, so a grappler and a street brawler controlled by the AI
fight alike. Sheets already carry a fighting `style` (brawler, grappler, dodger, trickster, tank) that nothing reads;
letting the AI read it makes AI-played characters feel like themselves.

## What Changes

- The AI's move scoring (`ai.value()`) tags each part of a score with a knob (damage, grapple, debuff, defense, risk,
  stamina) and scales it by the actor's style (`STYLE_WEIGHTS`, mild factors 0.7–1.5).
- The style comes from the sheet's `style`, or from a new optional sheet field `ai_style` that overrides it; an unknown
  or missing style plays neutral (exactly today's scores).
- The suggestion's lookahead keeps judging outcomes neutrally, and adds the style's preference on top so it still shows
  in the ranking.
- The explanation of a suggestion says the style ("as a grappler").
- Strength ratings stay neutral: duels score moves without styles, so ratings don't move.
- `ai_style` is validated by the schema and editable in the editor's sheet form, like `side`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-ai`: move scoring takes the actor's fighting style into account; suggestions say which style they played as;
  ratings use the neutral style.

## Impact

- `engine/ai.py`: `STYLE_WEIGHTS`, `style_of()`, a knob per part in `value()`, `suggest()` / `explain()`.
- `engine/rating.py`: duels call the AI with the neutral style (explicit, so ratings stay put).
- `engine/schema.py`: optional `ai_style` on `LoadSheet` / `Sheet` (one of the styles); `engine/vocab.py`: `STYLES` moves here from
  `engine/balance.py`.
- `editor.py`: an `ai_style` field in the sheet form; `engine/balance.py` reads `STYLES` from the vocabulary.
- Skill builder (`.claude/skills/brawl-character/scripts/build_character.py`): accept `ai_style`.
- Tests: `tests/test_ai.py` (styles change the pick, neutral equals today), `tests/test_schema.py`,
  `tests/test_rating.py` (unchanged ratings).
- Docs: `CLAUDE.md` (AI section, character sheet fields).
