## MODIFIED Requirements

### Requirement: The view switch

The fight screen SHALL switch its map, on `v` while the map has the focus, between the
3D view and the tactical view (the flat map), both ways, in the browser: the map node SHALL hold what both views draw (`floor`, `solids`, `calls`), whichever shows;
the notice SHALL be "3D view" or "Tactical view", the view switched to. The client SHALL start at once, with no answer to wait for, and SHALL play the transition between them (The tactical transition). Pressing it SHALL have the host write `map_3d`
(true or false) to the data root's `settings.json`, and a fight SHALL open in the view `settings.map_3d()` gives, with
no transition. The 3D view SHALL apply to the fight screen's map only: the editor's maps and the replay viewer SHALL stay
flat.

#### Scenario: Switching on and off

- **WHEN** a fight is open on the arena in the tactical view and the player presses `m`, `v`, then `v` again
- **THEN** the 3D view shows after the first press and the tactical view after the second, the notices are
  "3D view" then "Tactical view", and the data root's `settings.json` ends with `"map_3d": false`

#### Scenario: Remembered

- **WHEN** the data root's `settings.json` has `"map_3d": true` and a fight is opened
- **THEN** the 3D view shows with no transition

#### Scenario: A switch with a server that doesn't answer

- **WHEN** the server stops answering and the player presses `m` and `v`
- **THEN** the transition plays to its end

### Requirement: Input during the transition

The fight map's node SHALL carry the view switch's key on the focused map (`v`) among its `view_keys`, in the detail view of a
client that draws the layers. During a transition the client SHALL treat input so: the view key SHALL reverse the transition from
where it is (the time already played played back); any other key SHALL end it at its destination before the key is
answered in the client or sent; a press on the map SHALL end it at its destination and SHALL then be taken by the view that
shows; a pointer move SHALL send nothing; a motion (`play`) reaching the map SHALL end it at its destination and play
there.

#### Scenario: The view key mid-way reverses

- **WHEN** a transition toward the tactical view is 150 ms in and the player presses `v`
- **THEN** the `morph` hook reads `3d` with the progress it had, falling, and the transition ends in the 3D view
  about 150 ms later

#### Scenario: A key mid-way

- **WHEN** a transition toward the tactical view is running and the player presses ctrl+right
- **THEN** the transition has ended in the tactical view before the pan, and the tactical view pans

#### Scenario: A click mid-way

- **WHEN** a transition toward the tactical view is running and the player clicks a floor cell
- **THEN** the transition ends in the tactical view and the host takes the click on that cell

#### Scenario: A turn arrives mid-way

- **WHEN** a transition toward the 3D view is running and an AI turn's motion reaches the map
- **THEN** the transition ends in the 3D view and the motion plays there
