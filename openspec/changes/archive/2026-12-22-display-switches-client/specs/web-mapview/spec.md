## ADDED Requirements

### Requirement: The browser holds every level

For a map with levels the node SHALL hold each level's cells and layers, in the order `<` and `>` go through them, and the
client SHALL hold which one shows. The first view SHALL carry the level the host asks to see, the others following it in a
patch; a level asked for before it has come SHALL show as soon as it is in. A change on one level SHALL draw and send only
the levels that show it. A motion SHALL play on every level it touches, whichever shows.

#### Scenario: Up a level at once

- **WHEN** the server stops answering and `>` is pressed on the ground level of `two_level_loft.json`
- **THEN** the mezzanine shows on the next display frame and the title names it

#### Scenario: Only the level that changed

- **WHEN** a fighter on the mezzanine moves between cells with floor under them and nobody below
- **THEN** the ground level's text is drawn again only for the mark over the cell they stand above

#### Scenario: A map with one level

- **WHEN** a fight on the arena is opened
- **THEN** the node holds one level and no patch follows for another

## MODIFIED Requirements

### Requirement: Map keys as MapView answers them

A focused map's view keys SHALL be answered by the client, from the node's `view_keys` (made from `MAP_BINDINGS` and the
owner's bindings): the arrows and `h` `j` `k` `l` move the cursor to the next shaded cell that way (a cell not shaded is
skipped; none: it stays), the window keeping `MARGIN` cells round the cursor; `H` `J` `K` `L` and shift+arrows pan the
window by `PAN` cells and PgUp / PgDn by its height, following off; `c` centres the window on the actor (the cursor when
there is none), following on; `[` / `]` centre the previous / next fighter in the order the owner gives; an owner's key
for `map.fit` (`z` on the replay viewer and the editor's painter and picker, `v` on the placers; `0` on the fight's)
zooms the map to fit, and back; `<` / `>` show the level on the left / right, following off, the cursor going to the
nearest shaded cell of that level. Enter (picks the cursor's shaded cell), Esc and every key the map doesn't bind SHALL go to the host. A view
key that reaches the host SHALL be sent back to the client, which answers it.

#### Scenario: The cursor skips what isn't shaded

- **WHEN** the map's cursor is on (3, 2), the shaded cells are (3, 2), (4, 2) and (6, 2), and `right` is pressed twice
- **THEN** the cursor is on (4, 2), then on (6, 2)

#### Scenario: One level

- **WHEN** `>` is pressed on a focused map of `alley.json`, which has one level
- **THEN** a warning says "This map has one level" and the window doesn't move

#### Scenario: Up a level

- **WHEN** the map of `two_level_loft.json` shows the ground and `>` is pressed
- **THEN** the map shows the mezzanine, following is off, and the cursor is on the mezzanine's shaded cell nearest
  where it was

#### Scenario: Fit and back

- **WHEN** `z` is pressed on a focused map whose owner binds it to `map.fit`, then `z` again
- **THEN** the whole map shows, then the zoom and the window are what they were

#### Scenario: Picking a cell

- **WHEN** a presenter's focused map has its cursor on the shaded cell (5, 4) and `enter` is pressed
- **THEN** the presenter receives `MapPicked` for its map with the cell (5, 4)

#### Scenario: A key before the focus

- **WHEN** `m` and `right` are pressed before the answer to `m` is in
- **THEN** the map has the focus and its cursor has moved one shaded cell right
