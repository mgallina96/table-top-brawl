## 0. Before starting

- [ ] 0.1 Read the archived designs' "What changed in practice" of `world-and-chronicle` and `rest-and-risk`
  (`openspec/changes/archive/2026-11-02-*`) and match this change's names to the code (`engine/world.py` ops and
  `told()`, the long-turn path in `engine/rest.py`, the world screen's keys, `ScenarioPlacer`)

## 1. Data and lint

- [ ] 1.1 `schema.py`: `roads` on a world (`id`, `name`, `ends` of exactly two `{map, zone, arrive}`, `turn` >= 0,
  `risk` digit, `encounters`), field help for the generated world reference
- [ ] 1.2 `balance.py`: the road checks in `world_errors()` (unknown map, same map, zone outside or with no standable
  cell, `arrive` not standable, overlap with an entry or another road end, a long risky road with no table, ids unique
  among maps, entries, places and roads)
- [ ] 1.3 Tests, one per scenario: two cities on the coast, a road to nowhere, a road over a door, arriving in the sea

## 2. The road op

- [ ] 2.1 `world.py`: `road {id}` in `why_not()` / `apply()` (the end left by logged as `from`, seen cells, the clock),
  skipped on a full replay when the road is gone, its words in `told()` (no digits, never "turn")
- [ ] 2.2 The long crossing: a `turn` above 1 plays through the long-turn path of `engine/rest.py` with the road's
  `risk` and table (else the destination map's default), the party at the far end whatever the result
- [ ] 2.3 Tests, one per scenario: along the coast, and back, not at the road, leaving the cove, a week by the cliffs,
  ambushed on the way, a seam rolls nothing

## 3. The world screen

- [ ] 3.1 `e` takes the road whose end the party stands in when no entry's zone holds it; road ends drawn like entries
  (seen in the player view, labelled `<id> → <map>` in the DM view)
- [ ] 3.2 Test (`tui_fight`): the DM sees the road; `e` at a road end

## 4. The editor

- [ ] 4.1 `worlds.py`: the roads section (list, ids, ends, turn, risk, table), its lint on save
- [ ] 4.2 `MapPickScreen` on `FittedMap`: cell and zone modes, entries and road ends shaded and labelled, Enter / click,
  two corners, Esc; pick buttons beside the world form's cell and zone inputs
- [ ] 4.3 The mouse drag in `MapPickScreen` and `ScenarioPlacer` (mouse-down corner, mouse-up corner; same cell is a
  click)
- [ ] 4.4 Tests (`tui_editor`, through `tests/tui.py`): a road along the coast, a road over a door refused, the door
  picked on the map, arriving where the cursor is, changed their mind, dragging the party zone, dragging a door

## 5. Content and docs

- [ ] 5.1 Harbor County: a second city under the county map and `coast_road` from the harbor city's east edge to its
  west edge; the setting's lint clean
- [ ] 5.2 Manual: `worlds.md` (roads), `editor.md` (the picker, dragging); rerun `uv run python docs/manual/generate.py`
  and the world form's screenshots with `docs/manual/screenshots.py --only NAME`
- [ ] 5.3 `docs/dev/scenarios.md`: why roads aren't entries (the tree), the seam default
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
