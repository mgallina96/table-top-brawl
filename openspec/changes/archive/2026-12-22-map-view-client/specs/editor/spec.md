## MODIFIED Requirements

### Requirement: Placing a scenario's entries on its map

The scenario form SHALL draw the scenario's map with the editor's tileset:
- presets as fighter labels, slots as `S1`, `S2`…, and objects by the tileset's object rules;
- slot zones and presets' zones shaded;
- the selected wave's fighters, and the zone of the selected objective or trigger.

It SHALL open with the whole map shown: at 100% when its 2 x width by height cells fit the placer, zoomed to fit when
they don't.

On the placer:
- `f`, `s` and `o` SHALL add a preset (to the selected wave when one is selected), a slot or an object on the cursor
  cell, and `w` SHALL add a wave;
- Enter or a click SHALL move the selected entry there, except a preset with a `count` above 1, which SHALL be refused
  with a notice to mark a zone;
- `z` SHALL mark the zone of the selected slot (for every slot of its side), objective, trigger, wave fighter or preset
  (which loses its `at`);
- `c` SHALL clear a slot's cell and zone;
- Delete SHALL remove the selected entry.

A blocking or taken cell SHALL be refused. Each edit SHALL be one undo step.

#### Scenario: Adding a guard dog

- **WHEN** the cursor is on 22,4 of the alley and `f` picks the creature `guard_dog`
- **THEN** the scenario gains `{"creature": "guard_dog", "at": [22, 4]}` and the placer draws it there

#### Scenario: A zone for the players

- **WHEN** slot S1 (side `players`) is selected and `z` marks 1,3 and 4,6
- **THEN** S1 and every other `players` slot get `"zone": [1, 3, 4, 6]` and no `at`

#### Scenario: A wall cell

- **WHEN** Enter is pressed with a preset selected and the cursor on the alley's wall at 0,0
- **THEN** nothing moves and the reason is shown

#### Scenario: Undo

- **WHEN** an object is added and ctrl+z is pressed
- **THEN** the scenario is as it was and the file isn't dirty

#### Scenario: Night Alley whole at 200x50

- **WHEN** Dogs in the Alley is opened in an editor sized 200x50
- **THEN** the placer draws all 32x12 cells of Night Alley, none cut off

#### Scenario: A zone for a preset

- **WHEN** a guard dog preset at 22,4 is selected and `z` marks 20,3 and 23,5
- **THEN** the preset has `"zone": [20, 3, 23, 5]` and no `at`, and the placer shades that zone

#### Scenario: Moving a counted preset

- **WHEN** a preset with `"count": 6` in a zone is selected and Enter is pressed on a free cell
- **THEN** the preset keeps its zone and a notice says to mark a zone

### Requirement: Tilesets in the editor

The editor SHALL list every tileset file of `--tilesets DIR` (default `data/tiles/`) under a "Tilesets" group after
Scenarios, and show a tileset form when one is highlighted. The form SHALL have:
- its tiles, each drawn in its own glyph and colours, and the selected tile's fields: glyph, fg, bg, variants,
  checker, join, lines, light, light_color, and its 3D shape: height, inset and face (a list);
- the floor tile, the default rules and the object rules, the last of each kept catch-all;
- the side colours and `side_sample`;
- a preview strip that redraws as the tileset changes.

New tile SHALL ask for a snake_case name no tile of the tileset has, and SHALL add it to every tileset when "add to
every tileset" is ticked (the default). Renaming a tile SHALL rename it in every tileset that has it, in their floor
and default rules, and in the legends of the maps the editor holds, after one confirmation listing them. New tileset
SHALL copy the highlighted one under a new name.

The right panel SHALL show `balance.lint_tileset()` against the other tilesets the editor holds (ascii aside); ctrl+s
SHALL refuse while a changed tileset has errors. When the editor holds the tileset it draws with (`--tiles`), the map
painter, the placer and the tile pickers SHALL draw with the in-memory record. After a save the engine and the map
drawing SHALL load the saved file. Each edit SHALL be one undo step, and an untouched tileset SHALL save byte for byte.

#### Scenario: A pool table in both tilesets

- **WHEN** the user adds the tile `pool_table` with "add to every tileset" ticked, gives it the glyph `▦▦` in dark, and
  saves
- **THEN** `data/tiles/dark.json` and `data/tiles/light.json` both have `pool_table`, and the bar's legend picker
  lists it

#### Scenario: Live preview in the painter

- **WHEN** the editor draws with dark and dark's `wood_table` fg is changed, unsaved
- **THEN** the bar's painter draws its tables in the new colour

#### Scenario: Renaming a tile maps use

- **WHEN** `wood_table` is renamed `table` and the confirmation accepted
- **THEN** dark and light have `table` and no `wood_table`, and the bar's table legend entry says `"tile": "table"`,
  all unsaved

#### Scenario: A bad colour

- **WHEN** a tile's fg is set to `#12345`
- **THEN** the lint shows the schema's colour message and ctrl+s refuses

#### Scenario: A taller counter

- **WHEN** the dark tileset is open, `bar_counter` is selected and its height is set to 0.6
- **THEN** `tiles.bar_counter.height` is 0.6, and the open fight's map in 3D draws the bar 0.6 tall after a save
