# keyboard Specification

## Purpose
Where a key is on the fight, peace and world screens: the three layers, the panel keys, the view keys, the ctrl+k list and the keys screen.
## Requirements
### Requirement: Three layers of keys

On the fight screen, in a peaceful place and on the world screen, a lowercase letter SHALL act or go to a panel, a capital
SHALL open an edit, a dialog or a rarer feature, and a ctrl key SHALL change the view, save, copy, undo or quit. A lowercase
letter or a capital SHALL do the same whatever panel has the focus, but for `z`, `q` and `v`, which act on the
focused panel, and for a text field, which takes every printable key. No focused component of these screens SHALL bind a
letter of its own.

#### Scenario: The same on the map

- **WHEN** the map has the focus and the user presses `h`, `l` or `c`
- **THEN** each does what it does with the actions focused, and the map's cursor doesn't move

#### Scenario: A letter bound by the map

- **WHEN** a letter is added to the keys of the fight's focused map
- **THEN** the core tests fail, naming the letter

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

### Requirement: A panel's key goes to the panel

`a`, `m`, `l`, `f`, `d` and `s` SHALL show their panel when it is hidden, give back the room of another maximised panel, and focus
theirs. With the panel focused already the key SHALL change nothing: not its size, not its view, not its scroll. A panel
SHALL carry its key at the end of its title ("Log (l)"), and the focused one also the keys among `z`, `q` and `v` it
answers ("Log (l · z q)"), its border lit. A click SHALL still not focus the log.

#### Scenario: Pressed twice

- **WHEN** the user presses `l` and then `l` again
- **THEN** after both the log has the focus, in its own place, scrolled where it was

#### Scenario: Already maximised

- **WHEN** the log is maximised and focused and the user presses `l`
- **THEN** it is still maximised

#### Scenario: A hidden panel

- **WHEN** the details are hidden and the user presses `d`
- **THEN** the details show and have the focus

#### Scenario: Another panel maximised

- **WHEN** the map is maximised and the user presses `l`
- **THEN** every panel is back in its place and the log has the focus

#### Scenario: The keys in the title

- **WHEN** the focus goes from the actions to the log
- **THEN** the log's title reads "Log (l · z q)" and the actions' "Action (a)"

### Requirement: Maximise

`z` SHALL give the focused panel all the room between the header and the footer, and pressed again give the room back, the
focus kept. The one-line choices and the turn panel's buttons SHALL count as the actions. Esc on a maximised panel
other than the map SHALL give the room back and focus the actions, and a key that plays a turn SHALL give it back first. A
maximised log SHALL hold its place while scrolled up, and a turn that starts SHALL leave a panel maximised.

#### Scenario: The log maximised

- **WHEN** the user presses `l`, then `z`, then `z`
- **THEN** the log has all the room, then its own place again, focused throughout

#### Scenario: The fighters maximised

- **WHEN** the fighters have the focus and the user presses `z`
- **THEN** only the fighters' panel shows between the header and the footer

#### Scenario: Acting

- **WHEN** the log is maximised and the user presses `x`
- **THEN** the panels are back in their places and the turn is played

### Requirement: Hide a panel

`q` SHALL hide the focused panel, give its room to its neighbours and focus the actions; on the actions it SHALL do nothing. A
maximised panel SHALL be hidden all the same, the others back in their places. A hidden log SHALL go on recording, and
whether the log is hidden SHALL be kept in the data root's `settings.json` (`hide_log`) for the next fights; the other
panels SHALL show again in the next fight. A hidden panel SHALL come back by its key, and the map also when it is needed (a
cell to pick).

#### Scenario: The log hidden and shown

- **WHEN** the fight screen is shown at 120×35 and the user presses `l`, `q`, then `l`
- **THEN** after `q` the log is gone, the map's window has 7 rows more, the actions have the focus and `hide_log` is true;
  after `l` the log is back with the focus and `hide_log` is false

#### Scenario: The details hidden

- **WHEN** the details have the focus and the user presses `q`
- **THEN** the turn panel has their rows, and the next fight opens with the details shown

#### Scenario: The actions stay

- **WHEN** the actions have the focus and the user presses `q`
- **THEN** nothing changes

### Requirement: Switch a panel's view

`v` SHALL switch the focused panel's view: on the actions, the blocked ones shown or folded; on the fighters, the next order;
on the story, the hidden passages shown or not; on the map, 3D or tactical. On the log and the details it SHALL do
nothing.

#### Scenario: By the focus

- **WHEN** the user presses `a`, `v`, then `f`, `v`
- **THEN** the blocked actions show, then the fighters' order changes and the blocked actions still show

#### Scenario: The map's view

- **WHEN** the map has the focus and shows 3D, and the user presses `v`
- **THEN** the tactical view shows

### Requirement: The view from any panel

The ctrl keys of the map SHALL work whatever panel has the focus and leave it there, answered in the browser with no wait
for the server. ctrl+`,` and ctrl+`.` SHALL do what `<` and `>` do on the other maps. With the map hidden they SHALL
do nothing. In a text field ctrl+left and ctrl+right SHALL stay the field's.

#### Scenario: Panning from the actions

- **WHEN** the actions have the focus on a map bigger than its pane and the user presses ctrl+right
- **THEN** the map's window moves 4 cells right and the actions still have the focus

#### Scenario: Up a level from the log

- **WHEN** the log has the focus, the ground level of `two_level_loft.json` shows and the user presses ctrl+`.`
- **THEN** the mezzanine shows and the log still has the focus

#### Scenario: Every ctrl key arrives

- **WHEN** each ctrl key of the fight screen is pressed in Chromium
- **THEN** the page gets it and the browser does nothing of its own

### Requirement: The ctrl+k list

ctrl+k SHALL open a small list of the settings that have no key of their own, each with its key, what it does and what it is now;
its key SHALL run it and close the list. Esc or ctrl+k SHALL close it, and a key it doesn't have SHALL do nothing. Keys
typed before the list is drawn SHALL count. On the fight screen it SHALL hold `o` the overlays (threat, sight), `r` the
rulers, `s` the log strip's height, `l` the strip's lines, `m` motion on or off, `p` positions in the summary, `+` and `-` the
AI faster and slower, `}` and `{` motion faster and slower; the last four SHALL leave the list open. In the world
screen's DM view it SHALL hold `o`, the overlay.

#### Scenario: One key more

- **WHEN** the user presses ctrl+k and then `r`
- **THEN** the rulers show, the list is closed and the focus is where it was

#### Scenario: Typed fast

- **WHEN** ctrl+k and `o` are pressed before the answer to ctrl+k is in
- **THEN** the threat overlay is on and no list is left open

#### Scenario: Stepping

- **WHEN** the AI's delay is 0.8 and the user presses ctrl+k, `+`, `+` and Esc
- **THEN** the delay is 0.2, the list showing 0.4 and 0.2 on the way, and the list is closed

#### Scenario: A stray key

- **WHEN** the list is open and the user presses `x`
- **THEN** no turn is played and the list stays open

### Requirement: The keys screen finds and runs

`?` SHALL open the keys screen: every key of the screen in groups (on the fight screen General, Turn, Panels, AI, Map, Fight,
and More for the ctrl+k list), one row for each description with every key bound to it, a dialog's own keys first when it is opened over
one. A field on top, focused, SHALL filter the rows by their words and by their keys. Enter SHALL close the screen and do
what the highlighted row's first key does, as if it had been pressed where the focus was; a row of the focused map's keys SHALL
focus the map first. Esc, or `?` in the empty field, SHALL close it. Opening, filtering and closing it SHALL change
nothing in the fight. Every screen that lists its keys SHALL list them this way.

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the groups are General, Turn, Panels, AI, Map, Fight and More in that order, with `u ^z` on one row under Turn and
  the overlays under More as `^k o`

#### Scenario: Find and run

- **WHEN** the log has the focus and the user presses `?`, types "rulers" and presses Enter
- **THEN** the keys screen is closed, the rulers show and the log has the focus

#### Scenario: A key of the page's

- **WHEN** the actions have the focus and the user presses `?`, types "names" and presses Enter
- **THEN** the names and sides show, as by ctrl+i

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?`, types "undo" and presses Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played or taken back

#### Scenario: Over the roster

- **WHEN** the roster is open and the user presses `?`
- **THEN** its own keys are listed before the General group

### Requirement: The keys of peace and of the world

In a peaceful place the fight screen's keys SHALL hold, with `P` to pick a fight, `B` to trade, `y` to talk, `n` the next party
fighter and `L` to leave; outside peace these five SHALL do nothing but for `y`, the second blow's target. On the world screen
`B` SHALL trade and `A` hand the highlighted fighter to the AI or take them back; its other keys SHALL stay, but for the DM view's
overlay, under ctrl+k.

#### Scenario: Peace leaves the fight's letters alone

- **WHEN** in peace the user presses `F`
- **THEN** the dialog that adds and removes fighters opens, as in a fight

#### Scenario: Trading in both

- **WHEN** `B` is pressed in peace next to a trade partner, and on the world map with two living party fighters
- **THEN** each opens its trade

#### Scenario: The AI on the world screen

- **WHEN** a party fighter is highlighted on the world screen and the user presses `A`
- **THEN** the AI plays them, and `a` does nothing

#### Scenario: The DM's overlay

- **WHEN** the DM view is on with the risk heat and the DM presses ctrl+k and `o`
- **THEN** the danger overlay shows

