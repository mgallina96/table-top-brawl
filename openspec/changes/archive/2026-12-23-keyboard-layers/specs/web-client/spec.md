## MODIFIED Requirements

### Requirement: The fight screen laid out in the browser

The client SHALL lay out a view marked `layout: "fight"` (the fight screen's and the replay viewer's) from the window's
size and the panes shown, by the sizes of `fight-screen`'s "Map-first layout", and SHALL show and hide its panes itself:
any one pane maximised, and any but the turn panel hidden. The host SHALL send every pane whatever
is shown, with no size. A pane hidden and shown again SHALL keep its scroll, and the map its view.

#### Scenario: A pane hidden with a server that doesn't answer

- **WHEN** the server stops answering and the user presses `l` and `q`
- **THEN** the log is gone and the map has its rows on the next display frame

#### Scenario: Nothing sent for a switch

- **WHEN** the user maximises the map with `z`
- **THEN** the host's answers hold no pane and no cell of the map

#### Scenario: A pane keeps its place

- **WHEN** the log is scrolled up 20 lines, the map maximised and brought back
- **THEN** the log is where it was scrolled

#### Scenario: Every key has one side

- **WHEN** each key bound on the fight screen is pressed with the actions focused, then with the map focused
- **THEN** the client answers those listed in the tree's `switches` and the map's `view_keys`, the host every other, and none
  is answered by both
