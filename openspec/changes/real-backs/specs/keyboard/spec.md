## MODIFIED Requirements

### Requirement: The fight screen's keys

The fight screen's keys SHALL be these, and where another requirement names a key of this screen it SHALL be the one here:

- **Turn:** `x` act, `X` dry run, `t` the next target, `T` the target from a list, `h` where it hits, `o` the next object, `c` the
  next compel target, `y` the next target of the second blow, `r` the range, `w` slip away to, `W` then move to, `u` and
  ctrl+z take the last turn back.
- **Panels:** `a` actions, `m` map, `l` log, `f` fighters, `d` details, `s` story, `z` maximise, `q` hide, `v` switch
  the view, Esc back to the actions.
- **AI:** `i` suggest, `A` the AI plays them, `p` pause, `.` step.
- **Map:** ctrl+arrows pan, ctrl+plus and ctrl+minus zoom, ctrl+0 fit, ctrl+`,` and ctrl+`.` the level on the left and on
  the right, ctrl+home recentre, ctrl+i names and sides, `g` grab the bodies (map-3d-drag), and while one is in the hand `f` turns it over; on the focused map the arrows, PgUp, PgDn, Enter, Esc, `[`
  and `]`.
- **Fight:** `F` add or remove fighters, `S` sides, `E` edit a fighter, `O` add an object, `G` scene tags, `N` narrate, `Y` copy the
  summary, `K` keep going.
- **General:** ctrl+k more, `?` keys, ctrl+c copy the selected text, ctrl+q quit.

#### Scenario: Old letters

- **WHEN** the user presses `M`, `D`, `V`, `Z`, `b`, `e`, `0` or `3` on the fight screen
- **THEN** nothing happens

#### Scenario: A dry run

- **WHEN** jab and a target are selected and the user presses `X`
- **THEN** the dry run is shown and no turn is played

#### Scenario: Grab from any panel

- **WHEN** the log has the focus, the map shows 3D and the user presses `g`
- **THEN** the grab mode is on and the log still has the focus

#### Scenario: Two uses of a letter

- **WHEN** the grab mode is on and the player presses `f` with a body in the hand, then lets it go and presses `f` again
- **THEN** the first turns the body over with the focus where it was, and the second goes to the Fighters panel
