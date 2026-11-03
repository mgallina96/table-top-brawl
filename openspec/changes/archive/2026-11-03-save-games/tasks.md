## 0. Before starting

- [x] 0.1 Read the archived designs' "What changed in practice" of every change merged since this one was written
  (dm-tools, arcs, npcs-and-shops, roaming-encounters, night-that-matters, trade, money-and-loot): match names (the
  chronicle class, `apply()`, the pending rest, the DM heartbeat, the place screens) and check that `F5`, `F9`,
  `ctrl+s`, `ctrl+l` and `l` are free on the world screen, the peace screen, a place's fight screen and the Resume list

## 1. Engine

- [x] 1.1 `src/fights/engine/saves.py`: `save(folder, kind, name=None)` (copy under the lock into a `.tmp`, `meta.json`
  last, replace), `list_saves()` (ignores `.tmp`, ordered as the Load screen), `delete()` (named only), `load()`
  (backup first, then replace, under the lock), the slugged ids, the retention of autosaves
- [x] 1.2 The autosave hook after a chronicle command is applied (a day crossed to a day half; once per command; an
  encounter command autosaves when settled; never on load, undo or replay)
- [x] 1.3 A rewind seen by another process: `refresh()` notices a lower `seq` or a different log and reloads
- [x] 1.4 Tests (no Textual), one per scenario: saved mid-fight, an interrupted save, a night's sleep, a week on the
  road, ten kept, not by night, quick-save twice, two saves called docks, a bad trade undone, back again, undo after a
  load, no quick-save yet, players can't load, the DM loads (a second chronicle object as the DM app, a fake heartbeat)

## 2. Screens

- [x] 2.1 Keys on the world screen, the peace screen and a place's fight screen: `F5`, `F9`, `ctrl+s` (a name prompt),
  `ctrl+l` (the Load screen); the lines in the screen's log
- [x] 2.2 The Load screen (rows, confirm, delete, "no saves yet"); loading hands over to the right screen (world,
  peace, fight at its turn)
- [x] 2.3 The start menu: `l` on a chronicle's Resume row
- [x] 2.4 Tests (`tui_fight`, in their own file, with a `tests/select.py` rule): into a fight, the list, deleting, from
  the start menu, a campaign row; the keys screen lists the new keys

## 3. Docs

- [x] 3.1 Manual: the worlds page (saving and loading), `keys.md`; rerun `uv run python docs/manual/generate.py` and
  the world-screen screenshot if its footer changed
- [x] 3.2 `docs/dev/scenarios.md`: why whole copies, the load's order of operations, the DM rule
- [x] 3.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
