## MODIFIED Requirements

### Requirement: The view switch

The fight screen SHALL have the key `3` ("3D / tactical view", in its Map group) that switches its map between the
3D view and the tactical view (the flat map), both ways, in the browser: the map node SHALL hold what both views draw (`floor`, `solids`, `calls`), whichever shows;
the notice SHALL be "3D view" or "Tactical view", the view switched to. The client SHALL start at once, with no answer to wait for, and SHALL play the transition between them (The tactical transition). Pressing it SHALL have the host write `map_3d`
(true or false) to the data root's `settings.json`, and a fight SHALL open in the view `settings.map_3d()` gives, with
no transition. The 3D view SHALL apply to the fight screen's map only: the editor's maps and the replay viewer SHALL stay
flat.

#### Scenario: Switching on and off

- **WHEN** a fight is open on the arena in the tactical view and the player presses `3`, then `3` again
- **THEN** the 3D view shows after the first press and the tactical view after the second, the notices are
  "3D view" then "Tactical view", and the data root's `settings.json` ends with `"map_3d": false`

#### Scenario: Remembered

- **WHEN** the data root's `settings.json` has `"map_3d": true` and a fight is opened
- **THEN** the 3D view shows with no transition

#### Scenario: A switch with a server that doesn't answer

- **WHEN** the server stops answering and the player presses `3`
- **THEN** the transition plays to its end

### Requirement: The side overlay in 3D

The 3D view SHALL draw every card unlit in its side's colour while the side overlay shows (by the `S` key, or by
itself, the node's `picking`, while the player picks a target on their own turn), with a ring of that colour at its feet (outer radius 0.46
of its footprint, 0.2 of that radius thick) and over it the name tag with the fighter's label, the page's text in the
side's colour, 1.15 times the size of the callouts' text. A lying fighter's tag SHALL be over the lying card. While it
doesn't show no card SHALL have a ring or a name tag.

#### Scenario: Sides shown

- **WHEN** the player presses `S` in the 3D view
- **THEN** every card is drawn flat in its side's colour with its ring and its name tag, and pressing `S` again lights
  them as before and takes the rings and the tags away

#### Scenario: While picking a target

- **WHEN** the player's fighter highlights acid splash (an aimed cone) in 3D, the overlay off by the key
- **THEN** every standing fighter's ring and name tag show; and when they highlight a self action instead, none does

#### Scenario: A fighter down in the overlay

- **WHEN** a fighter lies knocked down and the side overlay is on
- **THEN** their name tag shows over their lying card
