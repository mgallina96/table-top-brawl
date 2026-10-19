## 1. Frame

- [x] 1.1 `ScenarioApp`: title `Brawl`; each screen yields `Header()` and `Footer()` and sets its subtitle (`pick a scenario`, `<scenario>: fill the slots`); the muted hint lines go
- [x] 1.2 A shared pane style (rounded `$secondary` border, `$warning` when focused within, `border_title`) used by both screens
- [x] 1.3 Bindings with footer descriptions: picker `enter` Play, `escape` Quit; slot screen `enter` Start, `escape` Back; `?` keys screen works on both (`HELP_GROUP`); `docs/manual/generate.py` picks them up

## 2. Picker

- [x] 2.1 `Scenarios` pane: `OptionList` with `height: 1fr`, two-line entries (bold name; dimmed presets' sides and slot count), broken files dimmed with "unusable" and refused as today
- [x] 2.2 Map pane: a read-only `MapView` (no cursor, no pick, can't take focus) on the scenario's grid with `scenario_stubs()`; full tiles when they fit, else the overview; the slots' cells and zones lit by side; title `<map name>  <w>×<h>`
- [x] 2.3 `scenario_briefing(sc)`: briefing, Goals (objective text, by side, in the side's colour), Waves (trigger in words for `round`, `entered`, `down`; what arrives, counted by creature), In the scene, Slots; the `Briefing` pane (`height: auto`, at most half the height, scrolling)
- [x] 2.4 Remove `scenario_preview()`; move its tests to the new functions

## 3. Slot screen

- [x] 3.1 `Slots` pane: per slot a line (label, side, place) and its `Select` under it at full pane width; no Button
- [x] 3.2 Map pane as in the picker, lighting the focused slot's cell or zone and showing presets and already chosen sheets
- [x] 3.3 `sheet_card(path)` and the `Fighter` pane: name, tier, style, stats, HP/stamina, initiative, speed, own actions count; "(choose a sheet)" when empty; follows the focused slot
- [x] 3.4 Enter with an empty slot: "fill every slot first"; the "already in the scene" refusal unchanged; nothing written when quit

## 4. Keys screen

- [x] 4.1 `KeysScreen.compose()`: the group heading styled as a span (`append(name, style="bold underline")`), not as the `Text`'s base style; a test checks the key rows carry no underline

## 5. Tests

- [x] 5.1 Update the picker and slot tests in `tests/test_fight.py` / `tests/test_scenarios.py` to the new ids, keeping every behaviour test
- [x] 5.2 New: the list pane spans the screen height; the map pane title "City Park  40×24"; Wolves in the Park's Briefing has its objectives, the entered wave and the pack; the Fighter pane shows Aida Grassi's stats; Enter too soon says "fill every slot first"; at 80×24 all three picker panes show
- [x] 5.3 `scenario_briefing()` wave wording per trigger type
- [x] 5.4 `uv run pytest -n auto`; `tests/stress.sh` (TUI tests changed)

## 6. Docs

- [x] 6.1 `docs/dev/scenarios.md` (or `fight-screen.md`): the two screens' structure, `scenario_briefing()`, `sheet_card()`
- [x] 6.2 Manual: `docs/manual/getting-started.md`, `playing.md`; rerun `uv run python docs/manual/screenshots.py --only scenario-picker` and `--only slot-screen` and `--only keys`; `docs/manual/generate.py`
