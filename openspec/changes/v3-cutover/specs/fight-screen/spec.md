## MODIFIED Requirements

### Requirement: Tilesets and the ASCII fallback

The fight screen and the editor SHALL take the tileset from `--tiles NAME|PATH` (`dark` and `ascii` shipped in the
setting's `tiles/` folder, or any tileset file by path or by name), defaulting to `dark`; the `ascii` tileset SHALL
reproduce the drawing before tiles exactly (floor `· `, glyphs doubled, objects `∘`).

#### Scenario: The frozen drawing

- **WHEN** the frozen arena scene is drawn with the ascii tileset
- **THEN** it equals the frozen arena snapshot of `tests/test_viewport.py` (syrupy, under `tests/__snapshots__/`)

#### Scenario: Dark by default

- **WHEN** `uv run fight --no-browser "Aida Grassi" "Zoie Ross" --map "Night Alley" --auto-place` runs on the shipped
  data and a client connects
- **THEN** the map is drawn with the tileset named `dark`

#### Scenario: Light is no longer shipped

- **WHEN** `uv run fight --tiles light "Aida Grassi" "Zoie Ross"` runs on the shipped data
- **THEN** it exits naming the tileset file it can't read, before anything is served

### Requirement: The footer shows the keys of every turn

The fight screen's footer SHALL show only `x` Act, `d` Dry run, `i` AI suggest, `m` Map, `f` Fighters, `?` Keys and
`ctrl+q` Quit from the fight screen's own bindings, and no command palette entry. Every other binding SHALL
stay bound and do what it did before, without a footer entry. While the map is focused the footer SHALL also show
the map's Enter, Esc, `c` and `z`. Modal screens (placement, roster, sides, add object) SHALL keep their hint line and
SHALL NOT get a footer of their own.

#### Scenario: A short footer

- **WHEN** the fight screen is shown on a 120-column terminal with the actions list focused
- **THEN** the footer shows exactly x, d, i, m, f, ? and ^q, and no ^p palette entry

#### Scenario: Hidden keys still work

- **WHEN** the delay is 0.8 and the user presses `+`, which is not in the footer
- **THEN** the delay is 0.4 and the change is logged, as before

#### Scenario: Map keys while the map is focused

- **WHEN** the user presses `m` and the map gets the focus
- **THEN** the footer also shows Enter "Go there", Esc "Stay", `c` "Recentre" and `z` "Overview"

### Requirement: The keys screen

The fight screen SHALL open, on `?`, a keys screen listing every key of the fight screen in groups, in this order:
General (`?`, `ctrl+c` and `ctrl+q`; no command palette), Turn (`x`, `d`, `w`, `r`, `h`, `u` and
`ctrl+z`), Panes (`t`, `T`, `a`, `o`, `c`, `F`, `D`, `N` and `Esc`), AI (`i`, `A`, `p`, `.`, `+` and `=`, `-`), Map (`m`,
`M`, `v`, `O`, `R`, `b`, `B`, `Z`, then the keys of the focused map: arrows and `h j k l`, `H J K L` and shift+arrows,
PgUp and PgDn, Enter, Esc, `c`, `[` and `]`, `<` and `>`, `z`) and Fight (`f`, `g`, `e`, `n`, `s`, `P`, `K`), one row
per description with every key bound to it. Opened over a modal screen, it SHALL list that screen's keys first. Esc, `?`
or `q` SHALL close it, and opening or closing it SHALL change nothing in the fight (selection, destination, turn,
auto-play timers).

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the keys screen shows the groups General, Turn, Panes, AI, Map and Fight in that order, with `w` under
  Turn, `u ctrl+z` on one row under Turn, no `ctrl+p` under General, `F` under Panes, `+ =` on one row under AI and `shift+←` under Map

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?` and then Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played

#### Scenario: Over the roster

- **WHEN** the roster screen is open and the user presses `?`
- **THEN** the keys screen lists the roster's keys (Esc close, `r` and `ctrl+r` toggle reset) before the General group

## REMOVED Requirements

### Requirement: The fight's screens run on presenters, as before

**Reason**: It held the Textual fight screen and its dialogs, the scenario picker, the slot screen and the apps built
on them (`FightApp`, `ScenarioApp`, `MatchApp`, `StepApp`, `PlaceApp`, `PeaceApp`), run through the adapter, to this
capability's requirements and the manual's fight shots; the cut-over deletes those apps.

**Migration**: This capability's requirements hold for the fight in the browser (`web-fight`); the manual's fight
shots are taken from the browser (`user-docs`); the match and step presenters (`MatchFight`, `StepFight`) and the
world's place and peace presenters stay.
