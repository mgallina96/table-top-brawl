# multi-hit-actions Specification

## Purpose
Actions of several sequential hits (`hits`, `spread`): each a contest of its own on one defender, or a whole area
resolution per shell; their targets and aims, lost hits, narration, the animation in sequence, the screen's and the
CLI's picking, the AI's use, and the shipped `flurry` and `barrage`.

## Requirements
### Requirement: Multi-hit action fields

An opponent or area action SHALL accept `hits`, an integer from 2 to 6 (absent: one hit), and `spread`, a boolean that
SHALL need `hits`. An action with `hits` SHALL be invalid with `target: "self"`, and with any of the
steps `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`, `compel`, `disarm`, `flee`,
`close_in`, `dash`, `disengage`, `pick_up`, `use_held`, `catch_breath`, `throw_held` or `break_held`, naming the step.

#### Scenario: Three hits are valid

- **WHEN** an opponent action has `hits` 3 and an `on_hit` `damage` step
- **THEN** it validates

#### Scenario: A barrage is valid

- **WHEN** an area action (burst 1, `aim_range` 40) has `hits` 3 and `spread: true`
- **THEN** it validates

#### Scenario: Too many hits

- **WHEN** an action has `hits` 7
- **THEN** it is rejected

#### Scenario: Spread needs hits

- **WHEN** an action has `spread: true` and no `hits`
- **THEN** it is rejected

#### Scenario: No clinching twice

- **WHEN** an action with `hits` 2 has a `clinch` step
- **THEN** it is rejected, naming `clinch`

### Requirement: The targets of the hits

A command SHALL carry `targets`, the target of each hit in order (repeats allowed); hits it leaves unassigned SHALL go
to the first target, and with no `targets` every hit SHALL go to `target`. A command SHALL be refused when `targets`
is longer than the action's `hits`, when an action without `spread` names a second distinct fighter ("this action
strikes one target"), or when the action could not be taken against any one of the named fighters (with that
target's reason, naming them: "the hit on C: wrong range (apart; needs striking/clinch)").

#### Scenario: Unassigned hits go to the first

- **WHEN** A takes a 3-hit `spread` action with `targets` B, C
- **THEN** the hits go to B, C and B

#### Scenario: One target only

- **WHEN** A takes a 2-hit action without `spread` with `targets` B, C
- **THEN** it is refused ("this action strikes one target")

#### Scenario: A second target out of reach

- **WHEN** A takes `flurry` with `targets` B, C, with B next to A and C 4 cells away
- **THEN** it is refused with C's reason ("the hit on C: wrong range ...")

### Requirement: Each hit is a contest of its own

A multi-hit action SHALL pay its cost once and then play each hit in order as an action on one defender plays its
roll: an `attack` die with the actor's attack side for that target (flank, range, high ground and cover counted; a
charge only for the first hit), a `defense` die on that target with their defense modifiers and stance, an `Attacked`,
its own margin deciding hit, crit and `min_margin` tiers, and on a hit its own `damage` roll and the steps on the
defender (`damage`, `condition` and `remove` on the target, `push`, `heal`) on that target, or on a miss its
`on_miss`. Each hit SHALL be preceded by a `HitBegins` event (actor, target, the hit's number, the number of hits).
The actor's own steps SHALL play once after the last hit, those of `on_hit` when any hit landed and those of
`on_crit` when any was a crit. The dice SHALL be drawn per hit: `attack`, `defense`, then `damage` when it lands.
The outcome's `result` SHALL be the best of the hits' results and its `target` the first target.

#### Scenario: One lands, one misses

- **WHEN** A (TEC 6) takes a 2-hit action (TEC against AGI, `on_hit` 1d4 STR damage) on B (AGI 4), with
  `{"attack": [5, 2], "defense": [3, 6], "damage": [3]}`
- **THEN** the outcome has two `HitBegins` and two `Attacked`, the first a hit and the second a miss, B loses the
  damage of one roll, and the outcome's result is "hit"

#### Scenario: Each hit rolls its own damage

- **WHEN** both hits of a 2-hit action land on B with `{"damage": [2, 4]}`
- **THEN** B loses the damage of the 2 and of the 4 rolls, each with its own `Damaged`

#### Scenario: A crit on the second hit only

- **WHEN** a 2-hit action whose `on_crit` makes the defender prone beats B by 2 and then by 6
- **THEN** B is prone after the second hit, and the outcome's result is "crit"

#### Scenario: Spread over two

- **WHEN** A takes `flurry` with `targets` B, C, both next to A, and both hits land
- **THEN** B and C each take one hit's damage, B first

#### Scenario: The cost once

- **WHEN** A, with 5 stamina, takes a 3-hit action of cost 2
- **THEN** A has 4 stamina after it (the turn's +1, then the cost once)

#### Scenario: The actor's own step once

- **WHEN** a 2-hit action with an `on_hit` condition on the actor lands twice
- **THEN** the actor gets the condition once

#### Scenario: The same as one hit

- **WHEN** a 2-hit action on B lands only its first hit, and the one-hit version of it is taken with the same first
  attack, defense and damage dice
- **THEN** B's state after the two is the same

### Requirement: Area hits

An area action with `hits` SHALL play each hit (a shell) as one area action plays, in order: a `HitBegins` (no
target, the shell's aim), its `AreaStruck` with the fighters it catches then, one `attack` die, a `defense` die and an
`Attacked` for each one caught, its own `damage` roll dealt to each it hit, and its pushes from its own origin; the
cost and the actor's own steps SHALL play once. A command SHALL carry `aims`, the cell of each shell in order, the ones
it leaves unassigned falling on `aim`; without `spread` a second distinct aim SHALL be refused ("this action strikes
one place"), and each aim SHALL be checked as `aim` is (in `aim_range`, seen, someone caught). A later shell whose area
catches nobody SHALL be lost (`HitLost`, reason `nobody`, no dice). A one-shell area action's events SHALL be
unchanged.

#### Scenario: Three shells, two places

- **WHEN** a Mortar takes `barrage` with `aims` 10,4 and 14,4, B at 10,4 and C at 14,4, with `{"attack": [8, 3, 7],
  "defense:B": [2, 4], "defense:C": [5], "damage": [9, 6]}`
- **THEN** the first shell hits B, the second misses C, the third (on 10,4) hits B, and B loses 9 and 6

#### Scenario: Nothing left to hit

- **WHEN** the first shell of a `barrage` on 10,4 kills B, the only one caught there, and the second falls on 10,4 too
- **THEN** the second shell is lost (`nobody`) and the third too, with no more dice

#### Scenario: One place only

- **WHEN** an area action with `hits` 2 and no `spread` is given `aims` 10,4 and 14,4
- **THEN** it is refused ("this action strikes one place")

### Requirement: Lost hits

Before each hit after the first, the hit's target SHALL be checked again: when they were dead before the action,
have fled, or are no longer within the action's range, the hit SHALL be lost, with no dice and a `HitLost` event
(actor, target, the hit's number, the reason `dead`, `fled` or `out_of_reach`). A down or unconscious target SHALL
still be hit. So SHALL the body of one an earlier hit of this action killed: the hit rolls as ever and, on a hit,
deals only its damage (the crit's +2 counted, through the body's resistances), with none of its other steps, and no
second `Died`: the HP goes further past the death line, and the overkill with it (map-effects: the lumps).

#### Scenario: Pushed out of reach

- **WHEN** a 2-hit striking action with `push` 2 on a hit lands its first hit on B
- **THEN** the second hit is lost (`out_of_reach`) and no second `attack` die is drawn

#### Scenario: Blows on the body

- **WHEN** B (max HP 20) is down at 0 and a 4-hit action deals 6 a hit, each also dazing
- **THEN** B dies at −12 on the second hit, the third and fourth land on the body (−18, −24) with their damage only
  (no condition on the body), B dies once, and the lumps carry `over` 0.7 (14 past the death line, −10)

#### Scenario: Down but still a target

- **WHEN** the first hit of a 2-hit action knocks B down
- **THEN** the second hit is rolled against B

### Requirement: Multi-hit narration

The narrator SHALL give each hit its own sentence, in order, and say a lost hit found nobody; the summary SHALL say in
words how many of the hits landed ("lands both", "lands two of three", "misses every blow"), with no digits.

#### Scenario: Two blows told

- **WHEN** a 2-hit action lands its first hit and misses its second
- **THEN** the beat has a sentence for each hit, the hit first, and the summary has no digits

#### Scenario: A blow lost

- **WHEN** a hit is lost because its target is dead
- **THEN** the beat says the blow found nobody

### Requirement: Hits shown in sequence

The map's animation (`build_animation()`, drawn by the fight screen and the web) SHALL show a multi-hit action's hits
one after another: for each hit a flash on that hit's target (the hit or crit colour as for one hit, a miss colour for
a miss), then that hit's pushes, then a gap before the next hit; a lost hit SHALL have no frames. A one-hit action's
frames SHALL be unchanged.

Each hit SHALL be shown whole before the next: a fiery shell's flames SHALL start with that shell's flash and burn
`FIRE_MS` before the next shell flies, and in the browser the marks each hit leaves (its scorch, the blood it draws)
SHALL land with its flash, not all with the motion's end. Every fighter the turn's rolls name SHALL get a callout of
their own (as the target's: what happened to them, else their best roll), shown from their own flash, not only the
first target.

#### Scenario: Two flashes in order

- **WHEN** a 2-hit `spread` action hits B and then misses C
- **THEN** the frames flash B's cell in the hit colour and, after it, C's cell in the miss colour

#### Scenario: Shells one after another

- **WHEN** a `barrage` hits B at 10,4 with its first shell and C at 14,4 with its second
- **THEN** the frames show the first shell's flight and B's flash before the second shell's flight and C's flash

#### Scenario: Each shell burns with its flash

- **WHEN** a fiery `barrage` hits B, then C, then B
- **THEN** each shell's flash frame starts that shell's flames, and the next shell's flash comes at least `FIRE_MS`
  later

#### Scenario: Each shell's marks land with it

- **WHEN** a `barrage`'s shells leave marks in a layers session
- **THEN** the frame of each shell's flash lays the marks of the shells up to it, and the motion's end brings none of
  those again

#### Scenario: Every one struck called out

- **WHEN** a `barrage` hits B at 10,4 and C at 14,4
- **THEN** both get a target callout, C's from the frame that flashes C's cell

#### Scenario: One hit unchanged

- **WHEN** `jab` hits B
- **THEN** the frames are the same as before this change

### Requirement: Picking the hits' targets

The fight screen SHALL show, for a selected `spread` action, a selector per hit after the first, listing the
fighters the action could be taken against (the selected target first) and defaulting to the selected target; the
command it sends SHALL carry those targets. For a `spread` area action the aiming SHALL ask for each shell's cell in
turn, the confirm key sending the remaining shells onto the first aim. `fights-resolve act` SHALL take
`--targets ID,ID,...` and `--aims X,Y;X,Y;...`.

#### Scenario: The second hit picked

- **WHEN** the user selects `flurry` on B and sets the second hit to C
- **THEN** the command sent has `targets` B, C

#### Scenario: Two shells aimed

- **WHEN** the user aims `barrage` at 10,4, then at 14,4, then confirms
- **THEN** the command sent has `aims` 10,4 and 14,4, and the third shell falls on 10,4

#### Scenario: The command line

- **WHEN** `fights-resolve act A flurry B --targets B,C` is run
- **THEN** the outcome has a `HitBegins` on B and one on C

### Requirement: The AI and multi-hit actions

`expect()` SHALL value a multi-hit action as its hits taken in order on the target as the earlier hits leave them.
For a `spread` action the AI SHALL consider every hit on one foe (every shell on one aim) and one share: the hits
given out one at a time, each to the foe (an area's: the aim, among its six best) it adds the most to as the earlier
hits leave everyone, among up to six foes in reach; a share that puts every hit on one is not added. A hit SHALL be
valued on everyone it reaches as the earlier hits of the action leave them, and a hit on a foe those are expected to
have taken as far as the actor's lethality goes (down at 0 HP; dead below -max_hp/2; out of the fight for
unconscious) SHALL be worth nothing, on one defender or shared out alike; a foe who was that far gone before the
action is still not worth attacking.

#### Scenario: Two hits are worth more

- **WHEN** `expect()` values a 2-hit action and the same action with one hit on a healthy B
- **THEN** the expected damage of the 2-hit one is greater

#### Scenario: A split considered

- **WHEN** the AI's candidates are listed for an actor with `flurry` and two foes of 1 HP next to them
- **THEN** one candidate is `flurry` with `targets` naming both foes

#### Scenario: Six hits shared over weak foes

- **WHEN** the AI's candidates are listed for an actor with a 6-hit `spread` strike (2d6 a hit) and three foes of
  2 HP next to them
- **THEN** the one share's `targets` name all three foes, one per hit, and it is worth more than every hit on one

#### Scenario: A killer stays longer on each

- **WHEN** the same actor's lethality is down, then dead
- **THEN** at down the first three hits go to three foes, at dead the first two go to the same foe

#### Scenario: A split barrage considered

- **WHEN** the AI's candidates are listed for an actor with `barrage` and two foes of 2 HP far apart
- **THEN** one candidate's `aims` name two cells

#### Scenario: Three shells on three aims

- **WHEN** the AI's candidates are listed for an actor with `barrage` and three foes of 2 HP far apart
- **THEN** one candidate's `aims` name three cells

### Requirement: The Mortar's barrage

The modern-city Mortar SHALL have `barrage` ("barrage": improvised, area burst 1 with `aim_range` 40, cost 4, `hits`
3, `spread`, TEC against AGI with −1 to hit, needing a held `mortar`, and per shell the mortar round's `on_hit`:
2d8 piercing damage, burning and prone on a margin of 3).

#### Scenario: Barrage in the shipped data

- **WHEN** the shipped Mortar creature is loaded
- **THEN** it has `barrage` with `hits` 3, and it validates

### Requirement: The common flurry

The common actions SHALL include `flurry` ("flurry of blows": strike, opponent, range striking and clinch, cost 2,
`hits` 2, `spread`, TEC against AGI with −1 to hit, humanoids, 1d4 STR damage on each hit).

#### Scenario: Flurry in the pool

- **WHEN** a humanoid fighter with no actions of their own is next to a foe
- **THEN** `flurry` is legal against that foe

