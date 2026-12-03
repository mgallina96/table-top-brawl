## 1. Acid and the step

- [ ] 1.1 `acid` in `vocab.DAMAGE_WORDS` (not in `PHYSICAL_DAMAGE`); `ai.HARM`'s generated entry checked; the skill's
      `build_character.py` knows it; `EFFECT_WHEN`'s event-only companion `start` for `TerrainEffect.when`
- [ ] 1.2 The `spill` step: its `Params` model in `schema.py` (`STEP_MODELS`, a `Field` description each: `kind`,
      `turns`, `check`, `damage`, `damage_type`, `damage_also`), the class in `steps/` (`targets` area only, the
      `always` list only, a slot after the hits; `check`, `apply`, `describe`, `expected`, `arrange`), its registry
      line; the area's cells less blocking and open air; one spill per cell, replacing; `SpillLaid` and `SpillDried`
      in `events.py`
- [ ] 1.3 `arrange()` so `balance.scenario()` makes an action with a spill legal; `balance.lint()` clean
- [ ] 1.4 Tests (`tests/test_spills.py`, `tests/test_damage_types.py` or their homes): "An unknown type", "Acid is a
      type", "Acid is not physical", "A cone coats the floor even on a miss", "No puddle on a wall", "A new spill
      replaces the old", "Only in an area's always", "Defaults"

## 2. The state

- [ ] 2.1 `FightState.spills` (default empty), the `Scene`'s copy (thaw, freeze, view, `_fields()`), the record
      (`fight.state` writes it; a record without it reads empty), the AI's view keeps it (rules read it); the
      invariants' check that the input state is unchanged covers it
- [ ] 2.2 Tests: "Saved and loaded", "Undo takes the puddle away", "An older save"

## 3. Triggers and drying

- [ ] 3.1 The checks: `enter_cell()` per spill cell (once per cell per fighter per turn, a scratch set on the turn),
      `terrain_effects()`'s shoved walk, the start of a played turn in `_resolve()` (after `start_turn()`, before the
      free move) and of a skipped one in `upkeep_scene()`; each through `apply_effect()` with the spill's effect and
      `when`; every `grid.get("hazards")` short-cut also asks for the scene's spills
- [ ] 3.2 Drying at the end of each turn (played and skipped): the layer's spills count down, an orphan's on every
      turn, fresh ones not this turn; `SpillDried` per kind and layer
- [ ] 3.3 Tests: "Three cells, three checks", "Spat on, then starting the turn in it", "Out cold in acid", "Once per
      cell per turn", "Shoved into acid", "A met check", "The ghoul in its own acid", "Nothing new without spills",
      "Three turns of the spitter", "The spitter dies"

## 4. Marks, AI, words

- [ ] 4.1 `etch` in `marks.KINDS`, made from `SpillDried` in `stain()`; tests "The etch after drying", "Replayed"
- [ ] 4.2 The AI: spill cells in `hazard()` and the path costs (immunity, resistance, fail chance), the start of turn
      in one, the step's `expected()`; tests "Around the puddle", "Ghouls don't care", "Spit under them"; refreeze
      `tests/test_frozen_ai.py` if it moved (that file only, never under `-n`)
- [ ] 4.3 Narration (`narration.py`, `docs/dev/narration.md`'s recipe for the two new events and the `start` when);
      tests "A burn in words", "Dried in words"

## 5. The browser

- [ ] 5.1 `layers.py`'s `spills` for a layers client (window and SPILL, shifted), `kit.Map.spills`, `tree.py`;
      tests "A puddle on the wire", "Not for an old client" (`tests/test_web_mapview.py`)
- [ ] 5.2 The spray: `marks.spill_areas()` beside `fire_areas()`, its frame (SPRAY_MS) in `build_animation()` for a
      layers session, its `effects` on the play, the burn's puff; tests "The spray plays with the motion", "No spray for
      the terminal"
- [ ] 5.3 The client: `web/client/src/acid.ts` (the spray and the puff on the effects canvas, the film from `wet.ts`'s
      field inked acid, thinning, the fizz stepped at most every 120 ms, the fade-out), the `etch` shape in
      `ground.ts` (ageing as scorch), `Map.svelte` wiring, the bundle rebuilt; tests (`web/client/test/acid.test.ts`,
      `ground.test.ts`): "Acid looks like acid", "Thinning", "It fizzes, cheaply", "Drying fades", "An etch"
- [ ] 5.4 Look at it in the browser (the `run` skill: a fight with a ghoul spitting, a puddle drying) and tune what
      reads badly; note what changed in design.md

## 6. Data and docs

- [ ] 6.1 `data/settings/base/common/creatures/monsters.json`: `acid_splash` (design.md's sketch) on `ghoul`,
      `ghoul_alpha`, `ghoul_omega`; `"immune": ["acid"]` on those and `ghoul_ravager`; `tests/test_shipped_data.py`
      green
- [ ] 6.2 The manual: rerun `uv run python docs/manual/generate.py` (the step, event and damage-type references); the
      page on cell effects and hazards (grep `docs/manual/` for "cell effect") gets spills; the creatures page if it
      lists actions; no screenshot is required (rerun any `screenshots.py --only NAME` whose screen visibly changed)
- [ ] 6.3 `docs/dev/engine.md` (spills are rule state, not marks; the once-per-cell-per-turn set; the orphan's drying;
      the hazard short-cuts), `docs/dev/web.md` (the node field, the spray's frame, the fizz's step rate)
- [ ] 6.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green inside the
      budget; design.md's "What changed in practice"
