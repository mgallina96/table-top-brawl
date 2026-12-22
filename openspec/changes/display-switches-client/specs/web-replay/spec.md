## MODIFIED Requirements

### Requirement: The fight screen as the viewer draws it

The viewer's view SHALL be laid out by the client as the fight screen is (`web-client`'s "The fight screen laid out in the
browser"), with no pane to hide, and hold: the header (the title "Brawl" and, as the sub-title, the folder's name and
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
