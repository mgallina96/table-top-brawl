## ADDED Requirements

### Requirement: Turns are animated on the map

The fight screen SHALL, with motion on and the map shown, animate a resolved turn on the map before going on: the
mover stepping along the recorded path (at most `MOVE_MAX` in total), a thrown object or shot flying along the recorded
line, a flash on the target's cell for a hit or a crit (none for a miss), a pushed or thrown defender sliding to their
end cell, and a flash on each cell whose terrain effect applied; the final frame SHALL be the real state. Dry runs
SHALL NOT be animated.

#### Scenario: Watching an AI turn

- **WHEN** an AI-played fighter dashes 6 cells and the map is shown
- **THEN** the fighter is drawn on each cell of the path in turn before ending on the destination

#### Scenario: A bottle thrown

- **WHEN** a bottle is thrown at a target 4 cells away
- **THEN** the bottle's glyph is drawn on each cell of the line, then the target's cell flashes if it hit

### Requirement: Motion never gets in the way

Any key or click during an animation SHALL finish it at once (the real state drawn) and SHALL then do what it does
normally; a new turn SHALL finish any running animation first; the auto-play delay SHALL start only once the turn's
animation has finished.

#### Scenario: Skipping

- **WHEN** the user presses `x` while the previous turn's animation is playing
- **THEN** the map shows the real state and the action is acted

#### Scenario: The AI waits for the motion

- **WHEN** an AI turn's animation takes 0.4 s and the delay is 0.8 s
- **THEN** the next AI turn is played no earlier than 1.2 s after the first was resolved

### Requirement: Motion can be turned off

Motion SHALL be on by default for `fight.py` (`--motion on|off`), off for `FightApp` built without it (library use and
tests), and toggled by `Z` (Map group, not in the footer, logged and shown in the sub-title, not saved).

#### Scenario: Off in tests

- **WHEN** a `FightApp` is built without `motion=`
- **THEN** turns are not animated
