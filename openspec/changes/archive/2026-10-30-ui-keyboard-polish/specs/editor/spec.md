## ADDED Requirements

### Requirement: Every panel of the editor has a focus key

The editor SHALL let the user focus every panel from the keyboard with a plain key that works whenever no text field has
the focus, and SHALL write the key at the end of the panel's border title, or on its tab for the form and JSON areas.
The keys SHALL be: `t` the records tree ("Records (t)"), `F` the form (the Form tab, "Form (F)": it opens the tab and
focuses the open record's form, for a map, scenario or tileset its first field), `n` the JSON ("JSON (n)": it opens the
tab and focuses the text), `i` the figures ("Figures (i)"), `M` the map being painted or the scenario's placer ("Map
(M)"), `g` the glyph palette ("Glyphs (g)"), `e` the scenario's entries ("Entries (e)"), `d` the selected entry's
fields ("Entry (d)"), `b` the briefing ("Briefing (b)"), `p` a tournament's people ("People (p)"), `T` a tileset's tiles
("Tiles (T)") and `R` the selected tile's rules ("Rules (R)"). No key SHALL collide with a binding that is active when
no text field has the focus (the tree's `m`, the painter's `r o e -`, the placer's `f s o w z c v`, the map's `h j k l H
J K L c z`). A key whose panel isn't shown for the open record SHALL not move the focus and SHALL say so in a toast.
Esc SHALL leave a text field (an input, a choice or a text area of the centre or right column, or the JSON text) by
moving the focus to the panel that holds it, or to the tree when no panel does, and SHALL not edit or cancel anything;
the next Esc or panel key then acts as it does outside a field. The tree, the painter and the placer SHALL keep their
own Esc (clear the marks, drop the anchor, cancel the zone). An open choice list closes on the first Esc.

#### Scenario: From a field to the tree

- **WHEN** an action is open, its `name` field has the focus and the user presses Esc, then `t`
- **THEN** after Esc the action form has the focus, after `t` the tree has it, the field's text is unchanged and the
  tree's border reads "Records (t)"

#### Scenario: Typing is not stolen

- **WHEN** the `name` field has the focus and the user types "bite", which contains `t` and `i`
- **THEN** the field holds "bite" and no panel took the focus

#### Scenario: The JSON tab

- **WHEN** the Form tab is showing, nothing is being typed, and the user presses `n`
- **THEN** the JSON tab is showing, its text has the focus, and the tab reads "JSON (n)"

#### Scenario: Leaving the JSON text

- **WHEN** the JSON text has the focus and the user presses Esc, then `F`
- **THEN** after Esc the tree has the focus (the text holds no panel), after `F` the Form tab is showing with the form focused

#### Scenario: The painter

- **WHEN** a map is open with its name field focused and the user presses Esc, then `M`
- **THEN** the painter has the focus and its border reads "Map (M)"

#### Scenario: A panel that isn't there

- **WHEN** an action is open and the user presses `M`
- **THEN** the focus does not move and a toast says there is no map

#### Scenario: The painter keeps Esc

- **WHEN** the painter has the focus with an anchor set and the user presses Esc
- **THEN** the anchor is dropped and the painter keeps the focus

#### Scenario: A list open in a choice

- **WHEN** the attacker choice is open in the figures and the user presses Esc twice
- **THEN** the first closes the list and the second moves the focus to the figures panel

### Requirement: The tree's buttons line up

The buttons under the tree (New, Copy, Export, Delete, Folder, Rename, Move) SHALL have their labels left-aligned in
their cells, so that the labels in a column start at the same offset whatever their length.

#### Scenario: Two rows

- **WHEN** the editor starts at 160x50
- **THEN** the labels "New" and "Folder" start at the same cell offset in their buttons, and so do "Copy" and "Rename"
  and "Export" and "Move"

## MODIFIED Requirements

### Requirement: Levels in the map form

The map form SHALL show a level bar above the painter, one entry per level (the ground first, named by the map's
`ground_name`, then each level above in order, from left to right), and SHALL paint the level selected. The bar SHALL add
a level on top (all open air, using the legend's open-air entry, added as "open air" with a free glyph when there is
none), rename a level (the ground's rename writes `ground_name`), remove a level (after a confirmation; never the
ground) and move a level up or down (never below the ground). `<` / `>` in the painter SHALL change the level painted to
the previous / next entry of the bar, so `<` paints the level on the left and `>` the one on the right. Renaming a
glyph, removing a legend entry and resizing the map SHALL apply to every level. Undo and redo SHALL cover level changes,
`ground_name` and `dark`. The level painted SHALL show the level below faintly through its open-air cells (onion skin).

#### Scenario: A new level

- **WHEN** the author adds a level to a map with no open-air entry and saves
- **THEN** the file has `levels` with one level the map's size, all of a new "open air" entry with `open: true`

#### Scenario: Keys follow the bar

- **WHEN** a map has the levels "the bar floor", "the mezzanine" and "the roof", the mezzanine is painted and the
  author presses `<` on the painter, then `>` twice
- **THEN** the painter shows the bar floor, then the mezzanine, then the roof, and each time the highlighted button of
  the bar is the one to the left, then to the right, of the one before

#### Scenario: Resizing a leveled map

- **WHEN** the author makes a two-level map one column wider
- **THEN** both levels' rows are one column wider

#### Scenario: Undo a removed level

- **WHEN** the author removes the mezzanine and presses undo
- **THEN** the mezzanine is back with its rows

#### Scenario: Onion skin

- **WHEN** the author paints the mezzanine
- **THEN** its open-air cells show the ground level's tiles faintly

### Requirement: Levels in the scenario placer

The scenario placer SHALL show one level at a time with `<` / `>` (`<` the level on the left, `>` the one on the
right, ground first); an entry, slot or object placed on a level above the ground SHALL be written with its level
(`[x, y, z]`), a zone drawn there with its 5th number, and entries already on a level SHALL show on that level.

#### Scenario: A slot upstairs

- **WHEN** the author switches the placer to the mezzanine with `>` and places the Red slot
- **THEN** the slot's `at` is `[x, y, 1]`

#### Scenario: Read back

- **WHEN** a scenario has an object at `[3, 2, 1]`
- **THEN** the placer shows it on the mezzanine, not on the ground
