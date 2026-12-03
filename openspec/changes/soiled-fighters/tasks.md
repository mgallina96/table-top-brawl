## 1. The rules

- [ ] 1.1 `vocab.SOIL_LOOKS` (damage type to look); the damage-type recipe in `docs/dev/engine.md` names it
- [ ] 1.2 Soil added in `hurt()` (the parts actually taken) and the damage-over-time ticks; capped; untyped costs left
      out; `copy_status()` copies the key; `LATER_KEYS` in `tests/test_steps_golden.py`
- [ ] 1.3 Cleaning in `restore_hp()` (seeded picks, no dice), `rest.slept()` clears, `tournament.recover()` cleans as a
      heal of what it gives
- [ ] 1.4 Tests (`tests/test_soil.py`): "A cut and a burn", "What was taken, not what was rolled", "Immune stays
      clean", "A price is not dirt", "Capped", "Same dice" (a seeded fight's recorded dice equal with and without soil
      written, e.g. against a run with the writer stubbed), "A small heal", "More heal than dirt", "A night's sleep",
      "Between matches", "Undo", "Into the next fight"

## 2. The web

- [ ] 2.1 `layers.py`: the living and lying entries carry the soil shares (rounded 0.05, looks above 0) in place of
      the HP share; `hp_share()` / `HP_STEP` removed or kept only where something else reads them
- [ ] 2.2 `web/client/src/bloodied.ts`: a stain per look (design.md's inks and order), the level from each share (full
      at 0.5), the cache key; the dead keep their soil; covers unchanged; the bundle rebuilt
- [ ] 2.3 Tests: the wire (`tests/test_web_mapview.py`: "Cut and burnt" and "Clean" on the server side, "Dead" for the
      lying entry, "A machine leaking oil"); the client (`web/client/test/bloodied.test.ts`): "Cut and burnt", "Clean",
      "Dead", "An icon gets dirty too", "Same look on every load"
- [ ] 2.4 Look at it in the browser (a fight with blows, fire and acid, then a heal) and tune the inks until each look
      reads at a glance; note what changed in design.md

## 3. Docs and the gate

- [ ] 3.1 The manual page that describes bloodied labels (grep `docs/manual/` for "bloodied"); rerun a screenshot
      only if one shows a stained label
- [ ] 3.2 `docs/dev/engine.md` (soil is status written by the rules, read by none; cleaning without dice),
      `docs/dev/web.md` (the wire's 4th element)
- [ ] 3.3 ruff; `uv run python tests/select.py --run` green within the budget; design.md's "What changed in practice"
