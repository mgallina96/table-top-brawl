## 1. Rules

- [ ] 1.1 The shared distance rule (`precision_dc(d)`, `spread(d)`) in `resolve.py`; the jump's precision check moved
      onto it, its tests unchanged
- [ ] 1.2 `precision` on `Action` and `GameObject` in `schema.py` (−5..5); the schema text mirrored where the skill's
      references mirror it; the field reference regenerated
- [ ] 1.3 `area_precision` and `area_scatter` in `dice.py`; the check and the landing in the area's resolution, for
      every shell of a spread area; the area's cells from the landing
- [ ] 1.4 The area event's `aim`, `landed` and `precision`; the narrator's "lands wide" (no digits); the record
- [ ] 1.5 The map draws an area where it landed (TUI and web), if it doesn't already from the event's cells

## 2. The AI

- [ ] 2.1 `area_parts()` values an aimed area over its landings (the chance on the aim, the rest over an even sample of
      at most 8 spread cells, cached per aim within a suggestion); `expect.py` follows if it values areas itself
- [ ] 2.2 Refreeze the frozen AI snapshots (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file
      only, never under `-n`)

## 3. Screens

- [ ] 3.1 The area aim prompt shows "precision NN%, spread R" (the shared presenter, TUI and web)
- [ ] 3.2 The action form and the object form edit `precision`

## 4. Docs

- [ ] 4.1 `docs/manual/`: rules (the precision check, the distance rule, jumps sharing it), actions and objects (the
      field), the fight screen (the aim prompt); `docs/manual/generate.py` rerun; screenshots rerun only where an
      affected shot shows the aim prompt or the forms
- [ ] 4.2 `docs/dev/`: why one rule for jumps and areas, the AI's sample

## 5. Tests

- [ ] 5.1 area-precision scenarios: near and far, jumps unchanged, on the mark, wide of the mark, the dice order, a
      cone doesn't drift, a scoped weapon, out of range, two shells one wide, off the mark in words
- [ ] 5.2 fight-ai scenarios: a sure throw, a wild shot near friends
- [ ] 5.3 fight-screen scenario: a long shot (presenter test)
- [ ] 5.4 editor scenarios: a precise rifle, back to zero (harness)
- [ ] 5.5 Existing tests that script an aimed area's dice get `area_precision` scripted (a met check) where they
      assumed a sure landing; fixture actions unchanged
- [ ] 5.6 ruff; `uv run python tests/select.py --run` green within the budget
