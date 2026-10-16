## 1. Grouped bindings

- [x] 1.1 `fight.py`: `KEY_GROUPS` (General, Turn, Panes, AI, Map, Fight, in that order) holding every binding of
  today's `FightApp.BINDINGS` with the same key, action and priority, plus `Binding("question_mark", "keys", "Keys")`
  in General and `ctrl+q` declared there with `show=True`; `FightApp.BINDINGS` built by flattening it
- [x] 1.2 `show=True` only for `x`, `d`, `i`, `m`, `f`, `?`, `ctrl+q`; `f`'s description "Fighters" with tooltip
  "Add or remove fighters"; every other binding `show=False`, its description unchanged
- [x] 1.3 `mapview.py`: `MapView.HELP_GROUP = "Map"`; descriptions for the step bindings ("Move the cursor
  (overview: move the window)") and the pan bindings ("Pan the window"), still hidden; Enter, Esc, `c`, `z` stay shown
- [x] 1.4 `HELP_GROUP` on `PlacementScreen` ("Placing"), `RosterScreen` ("Roster"), `SidesScreen` ("Sides"),
  `SpawnScreen` ("Add object"); descriptions for their hidden bindings (Esc on placement, `ctrl+r`)

## 2. The keys screen

- [x] 2.1 `key_rows(app, screen=None)`: the groups in `KEY_GROUPS` order, the Map group followed by
  `MapView.BINDINGS` under "on the focused map", rows merged by description (keys through `app.get_key_display()`,
  declaration order; the tooltip shown when a binding has one), `ctrl+p` "Command palette" in General when the
  palette is enabled, the given modal screen's `HELP_GROUP` group first
- [x] 2.2 `KeysScreen(ModalScreen)`: centred box, scrollable, one titled section per group, a hint line ("Esc, ? or q
  close"); its own bindings Esc / `question_mark` / `q` dismiss it
- [x] 2.3 `FightApp.action_keys()`: pushes `KeysScreen` with the active screen when it is a modal with `HELP_GROUP`;
  does nothing when a `KeysScreen` is already on top; touches no fight state

## 3. Tests (`tests/test_fight.py`, headless `App.run_test()` through `asyncio.run`)

- [x] 3.1 Grouping: `FightApp.BINDINGS` equals the flattened `KEY_GROUPS`; every binding of `FightApp`, `MapView`
  and the modal screens has a description; every class in `fight.py` and `mapview.py` declaring `BINDINGS` has
  `HELP_GROUP` (or is `KeysScreen`), the failure naming the class or key
- [x] 3.2 Footer: the shown set of `FightApp.BINDINGS` is exactly x, d, i, m, f, question_mark, ctrl+q; headless at
  120×40 the footer's keys are those (plus the palette); with the map focused it also shows enter, escape, c, z
- [x] 3.3 `key_rows()`: group order, every key of every binding exactly once, `+ =` on one row, the 8 step keys on
  one row, `ctrl+p` listed; over `RosterScreen` the Roster group is first
- [x] 3.4 Headless: `?` opens `KeysScreen`, Esc, `?` and `q` each close it; with jab, B and a destination selected
  nothing changes and no turn is played; `?` pressed twice doesn't stack two screens
- [x] 3.5 Hidden keys still work: `+` changes the delay, `v` cycles the status order, `t` focuses the targets
  (existing tests for each key keep passing untouched)
- [x] 3.6 `uv run pytest -n auto` passes

## 4. Docs

- [x] 4.1 `CLAUDE.md`: the fight screen paragraphs: the short footer, `?` and `KeysScreen`/`key_rows()`, `KEY_GROUPS`
  and `HELP_GROUP` (a new key goes in a group, the test checks), the modal screens' hint lines
- [x] 4.2 The module docstring of `fight.py` (its key list) mentions `?`
