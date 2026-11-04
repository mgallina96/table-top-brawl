## MODIFIED Requirements

### Requirement: The editor in the browser

`uv run editor --web` SHALL serve the editor to a browser tab through the web host, with every flag of `editor`
(the folders, `--mirror`, `--no-mirror`, `--tiles`, `--open`, `--setting`) and `--port`, `--lan` and `--no-browser`
as `fight --web` has them, on a free port unless `--port` is given, and open the browser unless `--no-browser`. Its
first screen SHALL be the Textual editor's: the header "Brawl editor" with the active setting, the tree focused with
Common actions expanded and the first action by category and id open in the form, the right column, the footer.
`--open world:NAME[/ID]` SHALL open that world's form, at its place, entry or NPC when an id is given, with the
warnings the Textual editor gives for a world or an id it doesn't have. ctrl+q SHALL end the program (asking first
when something is unsaved) and the tab SHALL show that it ended.

#### Scenario: The first action in a tab

- **WHEN** `editor --web --no-browser --port 8767` runs on the fixture data and a client connects at 200×50
- **THEN** the first screen shows the tree focused with "Records (t)" on its border, the action `brace` (the first of
  the common file by category and id) open in the Form tab, and the tabs reading "Form (F)" and "JSON (n)"

#### Scenario: Quitting with nothing unsaved

- **WHEN** nothing has been edited and ctrl+q is pressed in the tab
- **THEN** the program ends with no question and the client shows that it ended

#### Scenario: A world opened from the command line

- **WHEN** `editor --web --no-browser --open world:Ashford/anchor` runs on the fixture data and a client connects
- **THEN** the Form tab shows Ashford's world form with the place `anchor` (The Anchor) selected in its details, and
  the tree's cursor is on Ashford

### Requirement: The editor's keys in the browser

The editor's keys SHALL work in the browser as in the terminal: the panel keys `t`, `F`, `n` and `i`, and `M` (the
painter or a placer), `g` (the glyphs), `e` (the entries), `d` (the entry's fields), `b` (the briefing), `p` (the
people), `T` (the tiles) and `R` (the tile's rules) whenever no text field has the focus (a key whose panel the open
record lacks toasting "No <panel> for this record"), Esc leaving a text field for the panel that holds it or the tree,
the tree's `m` and Esc, ctrl+z and ctrl+y on a map, scenario, tournament, campaign, world or tileset, the painter's,
the placers' and the map picker's own keys, and ctrl+s, ctrl+n with its second key, ctrl+e and ctrl+q. The client
SHALL keep the browser from acting on ctrl+s, ctrl+e, ctrl+q, ctrl+z and ctrl+y while they are bound and the focus
is not in a text the client edits.

#### Scenario: From a field to the tree

- **WHEN** an action is open, its `name` field has the focus and Esc then `t` are pressed in the browser
- **THEN** after Esc the action form has the focus, after `t` the tree has it, and the field's text is unchanged

#### Scenario: Export stays in the page

- **WHEN** a fighter is open in Chromium and ctrl+e is pressed
- **THEN** the browser's address bar doesn't take the focus and the Export dialog opens

#### Scenario: The painter after a field

- **WHEN** Night Alley is open, its `name` field has the focus, and Esc, `M`, `right` are pressed in the browser
- **THEN** the painter has the focus with its cursor one cell east of where it was, and the map's name is unchanged

#### Scenario: Undo stays in the page

- **WHEN** a cell of Night Alley has been painted in Chromium and ctrl+z is pressed with the painter focused
- **THEN** the browser does nothing of its own, the cell is back as it was, and the map is no longer unsaved

#### Scenario: The entries after a field

- **WHEN** Dogs in the Alley is open, its `name` field has the focus, and Esc, `e`, `down` are pressed in the browser
- **THEN** the entry list has the focus with its highlight one row down, and the scenario's name is unchanged

### Requirement: No Textual in the web editor

The web editor SHALL load no `textual` module: not when the web host and the editor's presenters are imported, the
fixture data's records loaded, or an editor session run that edits a record of every kind.

#### Scenario: A fresh interpreter edits a record

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.editor`, runs an editor session on the fixture
  data, sets the haymaker's `cost` to 4 and saves into a temporary copy
- **THEN** the saved common file has the haymaker's `cost` 4 and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: A fresh interpreter paints a map

- **WHEN** a fresh Python runs an editor session on a temporary copy of the fixture data, opens Night Alley, selects
  `#` in the palette, paints it on (2, 2) with `space`, and saves
- **THEN** `maps/alley.json`'s row 2 has `#` at column 2, and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: A fresh interpreter places a slot

- **WHEN** a fresh Python runs an editor session on a temporary copy of the fixture data, opens Dogs in the Alley,
  adds a slot to it with `s` on the placer, and saves
- **THEN** `scenarios/dogs_in_the_alley.json` has three slots, and no module whose name starts with `textual` is in
  `sys.modules`

### Requirement: The map side drawn as Textual draws it

Every component's rectangle SHALL equal the region the Textual editor gives the widget of the same id, at 200×50,
160×50 and 120×40, for the map form (Night Alley; the Two Level Loft on its mezzanine), the tileset form (`dark` with
`wood_table` selected), the scenario form (Dogs in the Alley with a slot selected; Wolves in the Park with an
objective selected), the tournament form (the Back Alley Cup), the campaign form (Fixture Night on its second step)
and the world form (Ashford on its region map). At 200×50 the renderer's cells SHALL equal the Textual editor's
screen cell for cell for each of those forms, the legend dialog of The Bar's pressure plate, the New map dialog, a
picker with a dimmed option, the map picker in zone mode with an anchor, and the scenario form with its difficulty
fixed (the worker's result set); the briefing's text aside, as the JSON tab's is.

#### Scenario: Night Alley cell for cell

- **WHEN** Night Alley is open at 200×50 with `#` selected and an outline's anchor on (2, 2) and the cursor on (4, 4),
  drawn by the renderer and by the Textual editor
- **THEN** every cell is equal (character, colours, bold, italic, underline, strike), the outline's preview included

#### Scenario: The tileset at three sizes

- **WHEN** `dark` is open with `wood_table` selected and is laid out at 200×50, 160×50 and 120×40
- **THEN** at each size the tile list's, the tile's fields' and the preview strip's rectangles equal the regions the
  Textual editor gives `ts-tiles`, its tile fields and its preview

#### Scenario: The scenario beside or above

- **WHEN** Dogs in the Alley is laid out at 200×50 and at 120×40
- **THEN** the placer's and the entry list's rectangles equal Textual's at each size: beside each other at 200×50 and
  stacked at 120×40 if Textual stacks them there

## REMOVED Requirements

### Requirement: The kinds not in the web version yet

**Reason**: every kind is in the web version now: `web-editor-maps` brought maps and tilesets, and this change brings
scenarios, tournaments, campaigns and worlds, which open, edit and save in the browser, with New, Copy, Delete,
Export and `--open` acting on them (the requirements below).

**Migration**: none for data or users; the notices "<Kinds> aren't in the web version yet" and "<Verb> <kind> isn't
in the web version yet" are gone, and the tests that checked them check the forms instead.

## ADDED Requirements

### Requirement: Scenarios in the browser

Opening a scenario SHALL show the Textual editor's scenario form: its fields, the briefing, the status line, the
placer (the map with the presets in side colours, the slots, the objects and the zones, the selected entry on
`SELECT_BG`), the entry list and the selected entry's, objective's or wave's fields, side by side or stacked as the
form's width allows. The placer SHALL answer its keys as in Textual (`f`, `s`, `o`, `w`, Enter or a click moving the
selected entry, `z` and `y` and `x` marking a zone by two corners or a drag, `Y`, `X`, `c`, `delete`, `v` for the
overview, `<` and `>`), every change SHALL be one undo step, and the sides' fields SHALL suggest the scenario's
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

### Requirement: A scenario's difficulty in the browser

The scenario form's right column SHALL show the scenario's level and, for the fighters named in its "rate for" field,
its difficulty, worked out as in Textual on a worker 0.6 s after the last edit, a result for an older edit dropped,
the cached result shown at once, drawn by `render_difficulty()`.

#### Scenario: Rated for two

- **WHEN** Dogs in the Alley is open, "Aida Grassi, Zoie Ross" is typed in "rate for" and the worker finishes
- **THEN** the right column shows the scenario's level and its difficulty for Aida Grassi and Zoie Ross as
  `render_difficulty()` draws them

#### Scenario: An edit while rating

- **WHEN** the rating's worker is running and a dog's cell is moved on the placer
- **THEN** the first worker's result is never shown and the difficulty shown is that of the moved dog

### Requirement: Tournaments in the browser

Opening a tournament SHALL show the Textual editor's tournament form: the name, seed, round limit, format, entrants
mode, playoff and full recovery fields, the entrants list with its buttons (each row's file as its tooltip), the
rounds with their scenario and extra turns, and the lines that say how many rounds the entrants need; each edit SHALL
change the tournament as in Textual. The pickers SHALL dim and refuse what Textual's do (a fighter already in, a
scenario the entrants can't play), and a round's extra turns SHALL take 0 to `HIGH_RISK_MAX` only.

#### Scenario: The Back Alley Cup's rounds

- **WHEN** the Back Alley Cup is open
- **THEN** the rounds' line reads "4 participants: 2 rounds" and the entrants list shows its four entrants in order

#### Scenario: Extra turns out of range

- **WHEN** the first round's extra turns field gets "2", then "11"
- **THEN** after "2" the first round is `{"scenario": "tournament_duel", "high_risk": 2}`; after "11" the field is drawn
  invalid as Textual draws it and the round is unchanged

#### Scenario: A fighter already in

- **WHEN** `+ participant` is pressed on the Back Alley Cup
- **THEN** the picker lists "fighter: Aida Grassi  (in already)" dimmed and not pickable, and the creatures pickable

### Requirement: Campaigns in the browser

Opening a campaign SHALL show the Textual editor's campaign form: the name, briefing, party and start, the step chosen
in its choice with its id, scenario, side, briefing, win and lose texts and its sets, joins and next rows, and the
endings; each edit SHALL change the campaign as in Textual, the step's scenario picked among the editor's scenarios.

#### Scenario: The park step

- **WHEN** Fixture Night is open and its step choice is set to the second step
- **THEN** the step's fields show `park`, Wolves in the Park and the briefing "The park, and its wolves."

### Requirement: Worlds in the browser

Opening a world SHALL show the Textual editor's world form: the name, briefing, party, roster and start, the maps
one at a time with the world placer of the map shown (entries, places, maps below, roads, groups and marks, numbered
as the list numbers them), the selected thing's details, the unplaced places and maps, the roaming groups, the people
(NPCs with their home, shop and dialogue outline) and the stories (arcs with a row per campaign step). The world
placer SHALL answer its keys as in Textual (`p`, `m`, `r`, `g`, `s`, `z`, `delete`, `<`, `>`, Enter, Esc, `v`), each
thing made through its pickers as one undo step, and the `pick` button beside a cell or a zone SHALL open the map
picker on that map.

#### Scenario: The start put on the map

- **WHEN** Ashford is open on its region map, the placer's cursor is put on (7, 7) and `s` is pressed
- **THEN** Ashford's `start` is `{"map": "region", "at": [7, 7]}` and the start field reads "7,7"

#### Scenario: A person added

- **WHEN** `+ NPC` is pressed on Ashford
- **THEN** its `npcs` holds one NPC with the id `npc1`, the name "Npc 1" and its home at the place `anchor`, shown in
  the people section

#### Scenario: A story added

- **WHEN** `+ arc` is pressed on Ashford
- **THEN** its `arcs` holds `{"id": "arc1", "campaign": "fixture_night", "places": {}}` and the arc shows a row per step
  of Fixture Night, starting `alley` and `park`

### Requirement: The map picker in the browser

The map picker SHALL show the map it is opened on (the editor's record of it, unsaved edits included) with its marks
shaded and numbered and their labels listed under it, as Textual's does; in cell mode Enter or a click SHALL pick the
cursor's cell, in zone mode Enter on two corners or a drag from one to the other SHALL pick the zone with its corners
sorted, and Esc SHALL cancel.

#### Scenario: To town re-zoned by a drag

- **WHEN** Ashford's entry To town is selected, the `pick` button beside its zone is pressed, and in the picker the
  mouse goes down on (4, 3) and up on (2, 2)
- **THEN** the picker showed Ashford Region with To town numbered 1, it closed, and To town's zone is `[2, 2, 4, 3]`

### Requirement: New, Copy, Delete and Export of scenarios, tournaments, campaigns and worlds in the browser

New, Copy, Delete and Export SHALL act in the browser as in the Textual editor on scenarios, tournaments, campaigns
and worlds, asking in the same dialogs (New scenario: a name and a map; New tournament, campaign and world: a name), a
refused value said in the dialog, and a delete confirmed first with the question naming what uses the record, as
Textual's does (the tournaments and campaigns naming a scenario).

#### Scenario: A new scenario

- **WHEN** the Scenarios group is highlighted, ctrl+n is pressed, "Back Lot Brawl" is typed as the name, Night Alley
  is chosen as its map, and Create is pressed
- **THEN** Back Lot Brawl is in the tree marked unsaved with its form open on Night Alley, and no file is written
  before ctrl+s

#### Scenario: A scenario deleted

- **WHEN** Death Match is open, Delete is pressed and the question is answered Delete
- **THEN** the question began "Delete the scenario 'Death Match'", Death Match is gone from the tree, its file counts
  as unsaved, and after ctrl+s `scenarios/death_match.json` doesn't exist

### Requirement: The whole editor at parity

The editor's scenarios, tournaments, campaigns and worlds SHALL be at parity in the browser, as wave 6's record half
and `web-editor-maps`' maps and tilesets are: their cells equal Textual's (the requirement above), their behaviour that
of their tests on the presenter harness (at least as many as their `tui_editor` tests before this change, counted per
file: 119 of them move, `tests/test_select.py`'s marker test stays), a browser smoke test driving the placer with keys
and the mouse, a side-by-side page of the six shots `scenario-placer`, `scenario-objectives`, `scenario-difficulty`,
`editor-tournament`, `editor-campaign` and `editor-world` signed off by the user, and their speed within the roadmap's
budget against the Textual editor. `tests/bench_ui.py --editor` SHALL print, median and p95, for Textual and the web,
beside the rows of wave 6 and of `web-editor-maps`: the placer's cursor and opening Ashford's world form. No test SHALL
assert the timings. Once the user signs off the pages of the fourteen editor shots (wave 6's four, `web-editor-maps`'
four and these six), the parity table's two editor rows SHALL be one "editor" row with every column ticked.

#### Scenario: The placer in Chromium

- **WHEN** the web editor is open in Chromium (Playwright), Dogs in the Alley is opened from the tree, "First in" is
  selected, `z` is pressed and the mouse drags over the placer from (4, 1) to (6, 3)
- **THEN** the next paints show the two slots' zone shaded on the placer and the scenario's node marked unsaved

#### Scenario: The placer's rows

- **WHEN** `uv run python tests/bench_ui.py --editor` runs with Chromium available
- **THEN** it prints, beside the rows of the record half and of the maps and tilesets, a row each for the placer's
  cursor and opening Ashford, for Textual and for the web

#### Scenario: No map-side test left in Textual

- **WHEN** the `tui_editor` tests are collected after the change
- **THEN** they are the adapter's tests and `tests/test_select.py`'s marker test only, and every test name the map side
  had before `web-editor-maps` is collected from the harness
