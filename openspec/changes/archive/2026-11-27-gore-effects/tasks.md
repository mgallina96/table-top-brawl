## 1. The flag and the data

- [x] 1.1 `settings.gore(data)` in `src/fights/engine/settings.py`, read like `default_id()`; ship `"gore": true` in `data/settings.json`
- [x] 1.2 `vocab.GORE_MATERIALS` (`blood`, `ichor`, `oil`, `bone`, `ash`); `gore` on sheets and creature templates in `schema.py` (refused outside the list), copied onto spawned sheets as `blood` is
- [x] 1.3 A tile's `cold` (boolean) and an object's `debris` (`#rrggbb`) in the schema; `balance.lint_tileset()` reports a non-boolean `cold`
- [x] 1.4 Shipped content: `"gore": "oil"` on the machines in `data/settings/base/common/creatures/machines.json`; `bone`, `ash` or `ichor` on each shipped creature whose kind fits (skeletons, shades, giant insects, if any)
- [x] 1.5 Tests: `test_settings.py` for the four "The gore flag" scenarios; the schema scenarios of "A fighter's gore material" (a robot's marks, plain blood, a bad material) in `test_marks.py` and the schema tests; the lint of `cold`

## 2. Gore marks in the engine (`src/fights/engine/marks.py`)

- [x] 2.1 `KINDS` gains `lumps`, `smear`, `track`, `splash`, `splat`, `debris`, `charred`, `smudge`; `DIRECTED` gains those carrying `dir`; constants `LUMP_SHARE` 0.25, `LUMP_MIN` 2, `TRACK_CELLS` 4, `SMUDGES_MAX` 3
- [x] 2.2 `merged()`: `smudge` keeps a cell's newest three instead of replacing
- [x] 2.3 The sources: overkill (`lumps`, and `over` on the killing spray), `cut` from `Damaged.parts` (slash, and stab on a crit), `smear` (Dragged, prone moves), `track` and `splash` (moves through a pool in `before`), `splat` (Fell with damage), `debris` (ObjectBroke: aimed cell, target's cell, else the actor's; `tone`), `charred` (Died while burning, after the pool), `smudge` (SubmissionProgress/HoldSqueezed on a bleeding held fighter, `dir` from the seed)
- [x] 2.4 `gore` on every blood mark of a fighter whose material isn't `blood` (a `blood_of()`-like `gore_of()`)
- [x] 2.5 `bursts(before, outcome)` and its `Burst` named tuple (crack, dust; phases `act` and `end`)
- [x] 2.6 Tests in `tests/test_marks.py`, one per scenario: smudges stack; crushed; only just dead; a knockout; a slash; a stab that isn't a crit; a stab that is a crit; dragged away; crawling; through the pool; a hard fall; a bottle on the head; burnt to death; a struggle; a held fighter who isn't bleeding; and the burst scenarios (a squeeze; shoved into the wall)
- [x] 2.7 Check the existing "Marks on the ground" scenarios still pass unchanged (a bleeding walk, standing and bleeding, not on the bar, the cap)

## 3. The map's fields (presenters, host)

- [x] 3.1 `layers.ground_layers()`: the 11th element of each ground entry (the gore fields, `{}` when none), `dir` in dx, dy for every directed kind, the `living` entries' HP share (rounded to 0.05), `cold` cells (`cold_cells()`, as `liquid_cells()`), and the `gore` field
- [x] 3.2 `kit.Map` and `src/fights/web/tree.py` carry `gore`, `cold` and the longer entries
- [x] 3.3 The motion's bursts: `src/fights/present/fight/logic.py` and `src/fights/web/replay.py` send `marks.bursts()` with the motion as they send `fire_areas()`, only when `settings.gore()` is true; `web/client/src/protocol.ts` and `player.ts` start them at their phase and drop them on a cut
- [x] 3.4 `map_text()`: confirm a gore kind never becomes a cell's drawn mark (the `MARK_SHARES` filter), and add the Textual scenario's test
- [x] 3.5 Tests in `tests/test_ground.py` / `tests/test_web_mapview.py`: sent with the map; a slash on the wire; a plain mark; not sent when off; below half / healthy (the `living` share); the Textual map

## 4. The web client (`web/client/src/`)

- [x] 4.1 `ground.ts`: read the 11th element and the `gore` field; with it off, draw exactly today's shapes and nothing for the gore kinds
- [x] 4.2 Shapes from the prototype (`openspec/changes/gore-effects/prototype/gore-preview.html`, `drawMark()`): lumps (count from `over` and the seed, clot or splat each, the fresh flight), cast-off swooshes, the stab fountain, the overkill scaling, the wall edge, smear, track, splash, splat, debris, charred (hiding the pool), smudge
- [x] 4.3 Materials: ichor, oil, bone, ash, as the prototype's `ink()` and the material branches
- [x] 4.4 Heat and cold: the drying rate from the `flames` and `cold` cells
- [x] 4.5 Pools by water: sources from `pool` marks 8-adjacent to water cells, clouds under the surface (blocks and dots mixed toward the water's colour, under the ripples), at most 6 per source
- [x] 4.6 Bloodied labels: the stains over a living label below a share of 0.5 (`source-atop`, cached per share step)
- [x] 4.7 Bursts: crack and dust layers, on the effects canvas like the flames
- [x] 4.8 Vitest in `web/client/test/ground.test.ts` (and a `bursts.test.ts`): off draws today; at the threshold; far past zero; the same every time; a slash; a stab; blood against the wall; a charred body; a smudge on a clean floor; by the fire; on the ice; a body by the water; two cells away; off (water); a skeleton's death; the same skeleton, flag off
- [x] 4.9 Rebuild and commit the bundle in `src/fights/web/static/` (`npm run build`), and keep `compareMosaics()` agreeing on a map holding the gore kinds

## 5. Docs

- [x] 5.1 `docs/manual/settings.md`: the `gore` key of `data/settings.json`, what it turns on, that off is today's look
- [x] 5.2 `docs/manual/map.md`: the gore effects as a player sees them (a short list, with the flag)
- [x] 5.3 `docs/manual/characters.md` and `creatures.md`: the `gore` field; `docs/manual/maps.md` (or wherever tilesets are documented): a tile's `cold`; `objects.md`: an object's `debris`
- [x] 5.4 Rerun `uv run python docs/manual/generate.py` (field references); no screenshot recipe shows a gore effect, so none to rerun unless one changes (check `docs/manual/screenshots.py --only` for any map shot with marks)
- [x] 5.5 `docs/dev/web.md`: the gore layer (marks always made, the flag only filters the drawing; the 11th ground element; bursts with the motion; the pool sources) and its pitfalls; `docs/dev/engine.md` if a new mark recipe is worth a line
- [x] 5.6 Mirror any change to base's common objects into the skill's `references/common_objects/` (an object's `debris`); the skill's sheet reference mentions `gore`

## 6. Close

- [x] 6.1 `uv run ruff format . && uv run ruff check --fix .`; `npm test` in `web/client/`
- [x] 6.2 `uv run python tests/select.py --run` green within the budget
- [x] 6.3 Record any decision taken on a gap in this file, under a "Decisions" heading

## Decisions

Recorded in design.md, "What changed in practice": the overkill past the death line (`-max_hp / 2`), a drag's smear
on the dragged fighter's cells, crawling with no rule yet, tracks only on foot, the clouds in the marks' slice and
1.6 s after a fresh pool lands, the slash and stab target found on the client, debris as its own layer, slow-drying
blood kept young, `oil` on the machines and the traps only, no `cold` field in the tileset editor.
