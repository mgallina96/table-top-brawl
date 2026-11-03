## 0. Before starting

- [x] 0.1 Read the merged `npcs-and-shops` (and `roaming-encounters` if merged) and match this change's names to their
  code: the shop record, NPC records and homes, the trade panel's refusal, dialogue effects' greyed reasons

## 1. Data and lint

- [x] 1.1 `schema.py`: `night_sight` on a world's overworld map entry (field help for the generated reference); preset
  `night` (`present|absent|asleep`); shop `hours` (`day|night|always`); NPC record `night`
- [x] 1.2 `dark` among the known scene tags (where `requires.env_tag` values are checked, and the editor's tag help)
- [x] 1.3 `balance.py` / the world lint: `night_sight` range and the long-turn warning; preset `night` values
- [x] 1.4 Tests, one per scenario: brighter than day, unused on the region, a bad value, ignored in a straight fight,
  a night-only action

## 2. Sight at night

- [x] 2.1 `world.py`: the sight of a move from the clock before it (half-day maps only), the sight of an arrival from
  the clock; `night_sight` default `max(1, sight // 2)`
- [x] 2.2 Tests: seen less at night, seen as by day, a lit city, the region keeps its sight

## 3. People at night

- [x] 3.1 `peace.py`: at a night opening, absent presets not placed, asleep presets prone and in the peace state's
  `asleep` (saved with the fight); no place fact for absent ones
- [x] 3.2 Talking to a sleeper wakes them (`wake` entry, its words, undo takes it back); trade not offered to a
  sleeper
- [x] 3.3 A fight starting in the place wakes every sleeper: prone, `dazed` for one turn, the line
- [x] 3.4 NPC records' `night` at their home (same rules)
- [x] 3.5 Tests: gone home, asleep behind the bar, woken by a word, caught napping, resumed in the night

## 4. Shops' hours

- [x] 4.1 The shop's open check from `hours` and the clock at the visit; the trade panel's refusal and the dialogue
  `trade` effect's greyed reason
- [x] 4.2 Tests: closed for the night, open all hours, a night market

## 5. Dark fights and words

- [x] 5.1 The `dark` tag on fights started at night: straight places entered at night, a peaceful place's brawl at
  night (added to the running state's `env` when the fight starts), a sleep's encounter; never a long turn's
- [x] 5.2 `told()`: "Night falls." / "Day breaks." after a move or wait crossing halves on a half-day map
- [x] 5.3 Optional: if `roaming-encounters` is merged, a group's notice range halved at night on half-day maps
  (rounded down, at least 1), with a test; else record it as skipped
- [x] 5.4 Tests: a night in the alley, ambushed in camp, walking into the night, waiting for morning

## 6. Screens, content, docs

- [x] 6.1 The world screen draws sight at night; the map shows a sleeper (the prone look plus a "z" or the asleep
  mark); the editor's fields (map `night_sight`, preset `night`, shop `hours`)
- [x] 6.2 Content: Harbor County's city map `night_sight`; The Lantern's regular `absent`, the barman `asleep` at night;
  Vince's shop keeps `day`
- [x] 6.3 Manual: worlds (sight at night, nightfall), scenarios (`night`), shops (hours), fight screen (sleepers, the
  `dark` tag); rerun `uv run python docs/manual/generate.py`; `docs/dev/scenarios.md` (which half counts, why no combat
  rule)
- [x] 6.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
