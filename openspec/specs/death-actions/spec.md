# death-actions Specification

## Purpose
TBD - created by archiving change death-actions. Update Purpose after archive.
## Requirements
### Requirement: Death actions on sheets and creatures

An action SHALL accept an optional `trigger` whose only value is `death`; an action with it is a death action. A death
action SHALL have `target: "area"` with an `area` of shape `around`, whose `size` SHALL be from 0 to the usual maximum
(0 only for a death action); it SHALL NOT have `spread`, any step on the actor (`self_damage`, `throw_held`,
`break_held`, or a step with `"on": "self"`) or any step an area action refuses. A death action breaking one of these
SHALL be rejected, naming the field or step. A sheet's or creature template's actions MAY hold several death actions.
The balance lint SHALL report a death action in a setting's common action pool, naming it.

#### Scenario: A valid death action

- **WHEN** a creature template's actions hold `{"id": "acid_burst", "name": "burst into acid", "category": "strike",
  "target": "area", "trigger": "death", "area": {"shape": "around", "size": 1}, "roll": {"attack": "END",
  "defense": "AGI"}, "on_hit": [{"step": "damage", "dice": "1d6", "type": "acid"}], "always": [{"step": "spill",
  "kind": "acid", "turns": 3, "damage": "1d4"}]}`
- **THEN** it validates

#### Scenario: Size zero

- **WHEN** the same death action has `"area": {"shape": "around", "size": 0}`
- **THEN** it validates, and an `around` of size 0 without `trigger` is rejected, naming `area.size`

#### Scenario: Not an area

- **WHEN** an action has `"trigger": "death"` and `"target": "opponent"`
- **THEN** it is rejected, naming `trigger`

#### Scenario: Not around

- **WHEN** a death action has `"area": {"shape": "burst", "size": 1, "aim_range": 4}`
- **THEN** it is rejected, naming the shape

#### Scenario: No step on the dead

- **WHEN** a death action has a `self_damage` step
- **THEN** it is rejected, naming the step

#### Scenario: Not for everyone

- **WHEN** a setting's common actions hold a death action
- **THEN** the lint reports it, naming the action

### Requirement: A death action is never taken

The rules SHALL refuse a command that takes a death action ("only as it dies"), so the AI never picks one, and the
fight's action picker SHALL leave death actions out.

#### Scenario: Refused

- **WHEN** a fighter with the `acid_burst` death action asks `why_not()` to take it
- **THEN** the reason is "only as it dies"

#### Scenario: The AI never picks it

- **WHEN** the AI chooses a turn for a fighter whose only area action is a death action, with foes all around
- **THEN** its choice is not the death action

### Requirement: Death actions fire when their fighter dies

At the end of every turn, played or skipped, before the traits and the splits, the rules SHALL fire, for each `Died`
of the turn in the order they happened, each death action of the dead fighter in the order of their actions. Deaths
caused by a death action SHALL be added to the end of that order, so they fire their own death actions in the same
pass. A fighter's death actions SHALL fire once at most: a fighter who goes down, passes out or wants to yield fires
nothing, and fires when they die later, except a fighter with a `split`: their `Down` SHALL count as their death
(they split and leave the fight, never to die later). Each firing SHALL emit a `LastAct(who, action)` before the events of the
action itself. The traits and splits that follow SHALL hear every `Died` and `Down` of the turn, those caused by death
actions included.

#### Scenario: Killed outright

- **WHEN** A kills M, who has the `acid_burst` death action, with B standing next to M
- **THEN** the outcome has M's `Died`, then a `LastAct` naming M and `acid_burst`, then the burst's events on B

#### Scenario: Down is not dead

- **WHEN** A hits M to 0 HP and M goes down without dying
- **THEN** there is no `LastAct`

#### Scenario: A splitter's down is its death

- **WHEN** A hits M, who has a `split` and the `acid_burst` death action, to 0 HP with B standing next to M, and M goes
  down without dying
- **THEN** the outcome has M's `Down`, then a `LastAct` naming M and `acid_burst`, then the burst's events on B, then
  M's `Split`

#### Scenario: Dies later

- **WHEN** M, down and bleeding, dies from bleeding at the end of its own turn
- **THEN** that turn's outcome has M's `LastAct`

#### Scenario: A chain

- **WHEN** M1 and M2 each have an exploding death action that deals 30 damage, stand side by side, both at 5 HP, and A
  kills M1
- **THEN** M1's explosion kills M2, and the outcome has M1's `LastAct` then M2's `LastAct`, each once

#### Scenario: Traits hear the chain

- **WHEN** a ghoul with `leader_falls` stands 3 cells from an allied `ghoul_alpha` killed by a death action
- **THEN** the ghoul's `TraitFired` follows the death action's events

#### Scenario: Burst and split

- **WHEN** a blob with both a `split` and a death action with a `spill` dies
- **THEN** the outcome has its `LastAct` and the `SpillLaid` before its `Split`

#### Scenario: Nothing changes without death actions

- **WHEN** a seeded fight whose fighters have no death action is played
- **THEN** it draws the same dice and reaches the same states as before this change

### Requirement: How a death action plays

A death action SHALL play as an area action whose actor is the dead fighter: its area SHALL be the dead fighter's own
cells (else its `died_at` cell) and every cell within `size` of them, under the area's usual line-of-effect and
blocking-cell rules. It SHALL catch every other fighter alive, placed and not fled whose footprint meets the area,
allies included, in the area's usual order. It SHALL cost nothing and SHALL ignore `requires` and `charges`. When it
catches somebody, its one attack die SHALL be rolled for the dead fighter and SHALL add only the action's attack stat
and `to_hit` (no wounds, conditions, stance or held weapon); each fighter caught SHALL roll their defense as against
any area. When it catches nobody it SHALL roll no attack and only its `always` steps SHALL apply. A dead fighter with
neither cells nor `died_at` SHALL fire nothing.

#### Scenario: The puddle where it fell

- **WHEN** a medium M at (5,5) dies with a death action of `around` size 0 holding a `spill` of `"turns": 3`, nobody
  next to it
- **THEN** (5,5) holds an acid spill with `left` 3 and `by` M, and no attack is rolled

#### Scenario: A ring and the middle

- **WHEN** M at (5,5) dies with a death action of `around` size 1 holding a `spill`
- **THEN** the nine floor cells from (4,4) to (6,6) hold a spill each

#### Scenario: The blast catches friend and foe

- **WHEN** M at (5,5) dies with an explosion of `around` size 1 (`roll` STR against AGI), its foe A at (6,5) and its
  ally C at (5,4), with `{"attack:M": 6, "defense:A": 3, "defense:C": 9, "damage": 5}`
- **THEN** A is hit and loses 5 HP, C is not hit, and the attack total is M's STR plus 6

#### Scenario: No penalty for being dead

- **WHEN** M dies prone and wounded, and its death action has `"to_hit": 1`
- **THEN** the death action's attack total is M's attack stat, plus the die, plus one

#### Scenario: Walls shield

- **WHEN** M at (5,5) explodes with `around` size 1 and B stands at (7,5) behind a wall at (6,5)
- **THEN** B is not caught

### Requirement: A death action in words

The narrator SHALL tell a `LastAct` as a line on the dead fighter before the action's own lines, saying that they do
it as they die, with the action's name ("As it dies, Blobling 1 bursts into acid"); no digits and no "turn". The
outcome's JSON SHALL carry the `LastAct` like any event.

#### Scenario: The line

- **WHEN** M, named "Blobling 1", fires `acid_burst` (named "burst into acid") as it dies
- **THEN** the narration has a line on Blobling 1 naming the burst, with no digits and no "turn", before the line of
  the spill

