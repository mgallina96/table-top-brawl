## ADDED Requirements

### Requirement: The footer shows the keys of every turn

The fight screen's footer SHALL show only `x` Act, `d` Dry run, `i` AI suggest, `m` Map, `f` Fighters, `?` Keys and
`ctrl+q` Quit from the fight screen's own bindings (Textual's command palette entry stays). Every other binding SHALL
stay bound and do what it did before, without a footer entry. While the map is focused the footer SHALL also show
the map's Enter, Esc, `c` and `z`. Modal screens (placement, roster, sides, add object) SHALL keep their hint line and
SHALL NOT get a footer of their own.

#### Scenario: A short footer

- **WHEN** the fight screen is shown on a 120-column terminal with the actions list focused
- **THEN** the footer shows exactly x, d, i, m, f, ? and ^q from the fight screen's bindings

#### Scenario: Hidden keys still work

- **WHEN** the delay is 0.8 and the user presses `+`, which is not in the footer
- **THEN** the delay is 0.4 and the change is logged, as before

#### Scenario: Map keys while the map is focused

- **WHEN** the user presses `m` and the map gets the focus
- **THEN** the footer also shows Enter "Go there", Esc "Stay", `c` "Recentre" and `z` "Overview"

### Requirement: The keys screen

The fight screen SHALL open, on `?`, a keys screen listing every key of the fight screen in groups, in this order:
General (`?`, `ctrl+c`, `ctrl+q`, and `ctrl+p` for the command palette), Turn (`x`, `d`, `w`, `r`), Panes (`t`, `a`,
`e`, `o`, `c`), AI (`i`, `A`, `p`, `.`, `+` and `=`, `-`), Map (`m`, `M`, `v`, then the keys of the focused map:
arrows and `h j k l`, `H J K L` and shift+arrows, PgUp and PgDn, Enter, Esc, `c`, `[` and `]`, `z`) and Fight (`f`,
`g`, `n`, `s`), one row per description with every key bound to it. Opened over a modal screen, it SHALL list that
screen's keys first. Esc, `?` or `q` SHALL close it, and opening or closing it SHALL change nothing in the fight
(selection, destination, turn, auto-play timers).

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the keys screen shows the groups General, Turn, Panes, AI, Map and Fight in that order, with `w` under
  Turn, `+ =` on one row under AI and `shift+←` under Map

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?` and then Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played

#### Scenario: Over the roster

- **WHEN** the roster screen is open and the user presses `?`
- **THEN** the keys screen lists the roster's keys (Esc close, `r` and `ctrl+r` toggle reset) before the General group

### Requirement: Every key has a group

Every binding of the fight screen, of the map widget and of the fight screen's modal screens SHALL belong to exactly
one group of the keys screen and SHALL have a description, and the keys screen SHALL be built from those bindings,
not from a separate list. A binding without a group or a description SHALL be reported by the test suite.

#### Scenario: A new key without a group

- **WHEN** a binding is appended to `FightApp.BINDINGS` outside the grouped declaration
- **THEN** the grouping test fails naming that key

#### Scenario: A new widget with keys

- **WHEN** a widget or screen class in `fight.py` or `mapview.py` declares bindings but no group
- **THEN** the grouping test fails naming that class
