## ADDED Requirements

### Requirement: Callouts on the map

The fight screen SHALL, with callouts on (`--callouts on`, the default for `fight.py`; off for `FightApp` built without
it), show for each resolved turn a short label next to the actor naming the action (cut to 12 characters; none for a
pure move or a wait) and a label over the target with the first that applies of "dead", "down!", "out cold", the one
condition the turn gave them, "crit!", "hit", "miss", plus "trap!" on each cell whose trap sprang; labels SHALL never
cover the actor's or the target's own cell, SHALL show while the turn animates and `CALLOUT_HOLD` after (or until the
next turn or a key), and SHALL carry no numbers. Dry runs SHALL show none.

#### Scenario: A jab that lands

- **WHEN** Aida lands a jab on Dario
- **THEN** "jab" appears next to Aida and "hit" over Dario, then both go after the hold

#### Scenario: A miss

- **WHEN** the jab misses
- **THEN** "miss" appears over Dario

#### Scenario: The plate stays hidden

- **WHEN** a turn ends next to an unrevealed pressure plate that didn't trigger
- **THEN** no callout is drawn on the plate's cell

### Requirement: A log strip under the expanded map

The expanded map SHALL show a strip of the latest log lines across its bottom, the narrator's lines by default and the
full log after `B`; `b` SHALL cycle its height through 4 lines, 8 lines and hidden; it SHALL follow the newest line
until scrolled up, then hold its place and show "↓ N new" until scrolled back to the bottom. It SHALL not be shown
outside the expanded map. `b` and `B` SHALL be in the Map group, not in the footer.

#### Scenario: Following

- **WHEN** the map is expanded and three AI turns are played
- **THEN** the strip's last three lines are those turns' narrator lines

#### Scenario: Holding

- **WHEN** the user scrolls the strip up and two more turns are played
- **THEN** the strip keeps its place and shows "↓ 2 new"

### Requirement: Toasts for big events

The fight screen SHALL show a toast, and only for these, when the fight is over, a fighter flees or joins, auto-play
pauses (with its reason) and the fight stalls; ordinary turns SHALL NOT toast.

#### Scenario: The end

- **WHEN** the last enemy of Zoie goes down
- **THEN** a toast says the fight is over and names who is left standing
