## ADDED Requirements

### Requirement: The manual explains keyboard-only use

The manual SHALL explain, on the fight screen's page and the editor's page, that every panel can be focused by a key
written on its border (plain letters, active whenever no text field has the focus), that Esc leaves a text field and then the key works,
how Esc returns, and that `<` and `>` go to the tab on the left and on the right of the levels. The
generated `keys.md` SHALL list the panel keys under the screens that bind them, and the pages SHALL carry a
screenshot showing the keys on the borders.

#### Scenario: The fight screen's page

- **WHEN** a reader opens `docs/manual/fight-screen.md`
- **THEN** it names `a`, `m`, `F`, `D` and `N` as the keys of the action list, the map, the fighters, the details and
  the log, and says Esc returns to the action list

#### Scenario: The editor's page

- **WHEN** a reader opens `docs/manual/editor.md`
- **THEN** it lists `t`, `F`, `n`, `i` and the keys of the map, scenario, tournament and tileset panels
  by the record that shows them, and says Esc leaves a field first

#### Scenario: Generated keys

- **WHEN** `uv run python docs/manual/generate.py` runs
- **THEN** `keys.md` lists `F`, `D` and `N` under the fight screen's Panes group and the panel keys under the editor

## MODIFIED Requirements

### Requirement: The manual covers the start menu

The players' pages SHALL start from the start menu (`uv run fight`): resuming a saved fight, scenario or tournament,
and starting a new fight, scenario or tournament from it, with the command-line options as the shortcut they remain.
The page SHALL carry a screenshot of the start menu, and the generated keys reference SHALL list the start menu's keys.

#### Scenario: The start menu's keys

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the keys reference has a "Start menu" group with `ctrl+q` and `?`, a "Home" group with `n` and `r`, and a
  "New and Resume" group with Enter and Esc, and `tests/test_manual.py` passes
