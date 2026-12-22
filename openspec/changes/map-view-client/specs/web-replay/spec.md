## MODIFIED Requirements

### Requirement: The viewer's map takes the keys

`m` or a click on the map pane SHALL focus the viewer's map; while it has the focus the map's keys SHALL work as on a
focused map (the cursor over the actor's free move, which the viewer shades; the pans, pages, `c`, `[` / `]`, `<` /
`>`, `z` for the whole map and back, ctrl+plus and ctrl+minus), the pane's subtitle SHALL show the cursor's cell and what is there as the fight screen's
does ("go to " and the cell as `R.fmt_cell()` writes it, then `describe_cell(short=True)`'s text), and hovering a cell SHALL show what it is as a tooltip
(`describe_cell()`, the fight screen's text). Enter SHALL change nothing (the viewer never writes). Esc SHALL give
the keys back to the viewer, so `←` and `→` step again; `home` and `end` SHALL
step whether the map has the focus or not.

#### Scenario: Into the map and out

- **WHEN** the viewer is at entry 3 of 4, `m` is pressed, then `right`, then `escape`, then `left`
- **THEN** after `right` the map's cursor has moved one shaded cell east and the header still reads "entry 3 of 4";
  after `left` it reads "entry 2 of 4"

#### Scenario: The whole map

- **WHEN** the viewer's map has the focus on a map bigger than its pane and `z` is pressed, then `z` again
- **THEN** the whole map shows, then the window and the zoom are what they were, and the entry shown never changed

#### Scenario: Hovering a fighter

- **WHEN** the mouse moves onto Aida Grassi's cell on the viewer's map
- **THEN** a tooltip is drawn whose text is `describe_cell()`'s for that cell, naming Aida Grassi

### Requirement: The fight screen as the viewer draws it

For a size in cells the client sends, the viewer's view SHALL lay the fight screen out with the fight screen's own
arithmetic (`fight_layout()`) and hold: the header (the title "Brawl" and, as the sub-title, the folder's name and
"entry N of M"), the fighters' bar (the cards `roster_cards()` gives for the fight at that entry, the fight screen's
own function, with no target), the map pane (the cells `map_text()` draws for that entry's state on the whole level shown, with
the fight's tileset and side colours, the client showing those its window holds), the turn panel over the details, left of the map, as their titled, bordered panes, the log (the
narrator's lines of the entries up to that one, styled as the fight screen's log styles them) and the footer (the
viewer's keys). A fight opens at its last entry.

#### Scenario: The same fighters' bar as the fight screen

- **WHEN** a fight folder of Dogs in the Alley played four entries is opened in the viewer and, on a copy, in the
  fight screen with `--resume`
- **THEN** the viewer's cards are the ones `roster_cards()` gives for the fight the screen holds, but for the target's mark

#### Scenario: The map cell by cell

- **WHEN** the viewer is resized to 160×45 cells at that fight's last entry
- **THEN** the map pane's cells are exactly what `map_text()` draws for that state on the whole level

### Requirement: A step forward is animated

`→` onto an entry that played a turn SHALL play that turn's animation on the map (`build_animation()` from the state
before the entry to the state after, with the outcome re-resolved from the entry's recorded dice) and then hold its
callouts as the fight screen does with callouts on. `←`, `home` and `end` SHALL never animate, and a key during a
motion SHALL finish it before it is answered, but for the map's view keys, which leave it playing.

#### Scenario: Aida's step

- **WHEN** the viewer is at entry 3 of 4 and `right` is pressed
- **THEN** the client gets a `play` for the map whose frames walk Aida Grassi one cell east, and the header reads
  "entry 4 of 4"

#### Scenario: Back is not animated

- **WHEN** the viewer is at entry 4 of 4 and `left` is pressed
- **THEN** no `play` is sent and the patch moves Aida Grassi back one cell
