## MODIFIED Requirements

### Requirement: Scenarios in the browser

Opening a scenario SHALL show the Textual editor's scenario form: its fields, the briefing, the status line, the
placer (the map with the presets in side colours, the slots, the objects and the zones, the selected entry on
`SELECT_BG`), the entry list and the selected entry's, objective's or wave's fields, side by side or stacked as the
form's width allows. The placer SHALL answer its keys as in Textual (`f`, `s`, `o`, `w`, Enter or a click moving the
selected entry, `z` and `y` and `x` marking a zone by two corners or a drag, `Y`, `X`, `c`, `delete`, `v` for the
whole map, `<` and `>`), every change SHALL be one undo step, and the sides' fields SHALL suggest the scenario's
sides as Textual's do.

#### Scenario: A slot added

- **WHEN** Dogs in the Alley is open with its slot "First in" selected, the placer's cursor is put on (6, 4) and `s`
  is pressed
- **THEN** the scenario's `slots` ends with `{"label": "Slot 3", "side": "players", "at": [6, 4]}` and it is selected

#### Scenario: A zone by a drag

- **WHEN** "First in" is selected, `z` is pressed, and the mouse goes down on the placer's cell (4, 1) and up on
  (6, 3)
- **THEN** both slots of side `players` have the zone `[4, 1, 6, 3]` and no `at`, and one ctrl+z puts both back

#### Scenario: A side suggested

- **WHEN** a preset's side field of Dogs in the Alley is emptied and `p` is typed
- **THEN** the field shows "p" with "layers" dim after the cursor, and `right` makes it "players"

#### Scenario: The briefing wraps

- **WHEN** Dogs in the Alley's briefing is shown in Chromium at 200×50 and its text is made three times as long
- **THEN** each of its visual lines starts at the character where Textual's `TextArea` starts it, and the scenario's
  `briefing` is the whole text
