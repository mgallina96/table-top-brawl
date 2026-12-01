## MODIFIED Requirements

### Requirement: Turns are animated on the map

The fight screen SHALL, with motion on and the map shown, animate a resolved turn on the map before going on: the
mover stepping along the recorded path at `MOVE_STEP` a cell whatever its length (a longer move takes longer), a
thrown object or shot flying along the recorded line at `FLY_STEP` a cell, a flash on the target's cell for a hit or a crit (none for a miss: red for a hit, brighter for a crit, shown at
full colour for `HIT_FLASH`, then fading back to the cell's own background over the `HIT_FADE` frames), a pushed or
thrown defender sliding to their
end cell, a move after the action, and a flash on each cell whose terrain effect applied; the final frame SHALL be the
real state. Before a move after the action the action's moment SHALL hold `ACT_BEAT` with the fighters in place, its
effects (the flight, the flash) over, so it reads before the actor moves on; a move before an action with no frame of
its own (a miss) SHALL get that beat too, a pure move never. A move before an action that has frames SHALL be
followed by an `ACT_BEAT` with the fighters where the move left them before the action plays, so a turn reads move,
beat, action, beat, move; a beat SHALL only separate two sections, so an action with no move before or after it takes
no longer than its own frames. Every duration of the animation SHALL be divided by the motion speed (`Motion
speed`). The fight SHALL go on only once the animation has finished (or a key or click finished it). Dry runs
SHALL NOT be animated.

#### Scenario: A beat between the sections

- **WHEN** a fighter walks up to a foe and hits them, and the same fighter hits a foe already beside them
- **THEN** the first turn holds `ACT_BEAT` between the last step and the hit's flash, and the second turn's frames
  are only the hit's own

#### Scenario: Watching an AI turn

- **WHEN** an AI-played fighter dashes 6 cells and the map is shown
- **THEN** the fighter is drawn on each cell of the path in turn before ending on the destination

#### Scenario: A bottle thrown

- **WHEN** a bottle is thrown at a target 4 cells away
- **THEN** the bottle's glyph is drawn on each cell of the line, then the target's cell flashes if it hit

#### Scenario: A hit flashes and fades

- **WHEN** a jab hits (or crits)
- **THEN** the target's cell is `HIT_BG` (`CRIT_BG`) for one frame, then each `HIT_FADE` frame lays that colour at a
  smaller share over the cell's own background, then the cell is drawn as it is

#### Scenario: The roster flashes with the map

- **WHEN** a jab hits (or crits) with motion on
- **THEN** the target's lines in the roster take the flash of the frame the map shows (the same colour, fading at the
  same share over the row's own background), drawn with that frame, and are plain again once the motion is over

#### Scenario: A long move at the same speed

- **WHEN** an AI-played fighter runs 24 cells with motion on and the motion speed is 1
- **THEN** the move's frames take 24 x `MOVE_STEP` (1.2 s), each step `MOVE_STEP`, and a 6-cell move's steps are
  `MOVE_STEP` too

#### Scenario: A long shot takes longer

- **WHEN** one shot flies 4 cells and another 12 cells, with motion on
- **THEN** the second flight takes `FLY_STEP` x 8 longer than the first

## ADDED Requirements

### Requirement: Motion speed

The fight screen SHALL keep a motion speed per fight (default 1), a multiplier that divides every duration of a
turn's animation (its frames and the effects a host draws with them; not `CALLOUT_HOLD`), applied from the next
motion. `}` SHALL step it to the next rung of `MOTION_SPEEDS` (0.5, 0.75, 1, 1.5, 2, 3) above it and `{` to the next
one below (from an off-ladder value, the nearest rung in that direction); at either end of the ladder it SHALL leave
the speed as it is and say so in a warning. Every change SHALL be logged (`Motion speed: ×1.5`), notified, and shown
in the sub-title (`motion ×1.5`) while the speed is not 1. `--motion-speed X` SHALL set it at the start (a positive
finite number; anything else is a usage error). The saved fight settings (`fight.settings`) SHALL include
`motion_speed`, `--resume` SHALL restore it (`--motion-speed` given with `--resume` wins), and a settings file without
it SHALL load with 1. The keys and the speed SHALL work in the terminal and in the browser.

#### Scenario: Faster

- **WHEN** the motion speed is 1 and the user presses `}` twice
- **THEN** the speed is 1.5, then 2, each change logged, and the sub-title says `motion ×2`

#### Scenario: Slower at the end of the ladder

- **WHEN** the motion speed is 0.5 and the user presses `{`
- **THEN** the speed stays 0.5 and a warning says it is already as slow as it goes

#### Scenario: Off the ladder

- **WHEN** the fight starts with `--motion-speed 1.2` and the user presses `}`
- **THEN** the speed is 1.5

#### Scenario: Twice as fast

- **WHEN** the motion speed is 2 and a fighter walks 4 cells
- **THEN** each step of the move lasts `MOVE_STEP` / 2 (25 ms)

#### Scenario: A bad value

- **WHEN** `fight` is started with `--motion-speed 0`
- **THEN** it exits with a usage error naming `--motion-speed`

#### Scenario: Resume keeps it

- **WHEN** a fight is played at motion speed 1.5, closed, and resumed without `--motion-speed`
- **THEN** its motion speed is 1.5; a `fight.settings` without `motion_speed` resumes at 1
