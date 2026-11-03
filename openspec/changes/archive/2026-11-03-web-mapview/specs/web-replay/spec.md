## ADDED Requirements

### Requirement: The viewer's map takes the keys

`m` or a click on the map pane SHALL focus the viewer's map; while it has the focus the map's keys SHALL work as on a
focused map (the cursor over the actor's free move, which the viewer shades; the pans, pages, `c`, `[` / `]`, `<` /
`>`, `z` and the overview), the pane's subtitle SHALL show the cursor's cell and what is there as the fight screen's
does ("go to " and the cell as `R.fmt_cell()` writes it, then `describe_cell(short=True)`'s text), and hovering a cell SHALL show what it is as a tooltip
(`describe_cell()`, the fight screen's text). Enter SHALL change nothing (the viewer never writes). Esc SHALL leave
the overview if it is open, else give the keys back to the viewer, so `←` and `→` step again; `home` and `end` SHALL
step whether the map has the focus or not.

#### Scenario: Into the map and out

- **WHEN** the viewer is at entry 3 of 4, `m` is pressed, then `right`, then `escape`, then `left`
- **THEN** after `right` the map's cursor has moved one shaded cell east and the header still reads "entry 3 of 4";
  after `left` it reads "entry 2 of 4"

#### Scenario: Hovering a fighter

- **WHEN** the mouse moves onto Aida Grassi's cell on the viewer's map
- **THEN** a tooltip is drawn whose text is `describe_cell()`'s for that cell, naming Aida Grassi

### Requirement: A step forward is animated

`→` onto an entry that played a turn SHALL play that turn's animation on the map (`build_animation()` from the state
before the entry to the state after, with the outcome re-resolved from the entry's recorded dice) and then hold its
callouts as the fight screen does with callouts on. `←`, `home` and `end` SHALL never animate, and a key during a
motion SHALL finish it before it is answered.

#### Scenario: Aida's step

- **WHEN** the viewer is at entry 3 of 4 and `right` is pressed
- **THEN** the client gets a `play` for the map whose frames walk Aida Grassi one cell east, and the header reads
  "entry 4 of 4"

#### Scenario: Back is not animated

- **WHEN** the viewer is at entry 4 of 4 and `left` is pressed
- **THEN** no `play` is sent and the patch moves Aida Grassi back one cell
