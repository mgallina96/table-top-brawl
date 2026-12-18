# action-resolution Specification

## Purpose

The core rules engine (`resolve.py`): how one action, which is the actor's whole turn, is checked for legality, rolled
and applied to the characters' `current_status`. It covers rolls, damage, conditions and their timers, distance, going
down, dying, passing out, healing and the action pool each character draws from. It never decides when a fight ends; it
only reports flags.
## Requirements
### Requirement: One action is one turn

The system SHALL treat resolving one action, with the move before it and the move after it, as the actor's whole
turn. At the start it SHALL clear the actor's `guarding` and `bracing` and give +1 stamina (capped at the maximum,
and not while `winded`). It SHALL then move the actor to the requested cell, if any (an action with a `dash` step carries the
movement itself), subtract the action's `cost` once the actor stands where the action is made from (after the move
and a `close_in` step), and resolve the action from there. After the action it SHALL move the actor to the
requested second cell (`then`), if any and still legal, and only then apply the turn's `shoved` and `stay` cell
effects, bleeding and the actor's condition timers. A cell effect that incapacitates the actor on the move before the
action SHALL end the turn there: the action is not taken and its cost not paid (see grid-movement, "A fall on the way
ends the turn"); the end of the turn runs as usual.

#### Scenario: Stamina at the start of a turn

- **WHEN** an actor with 5 of 10 stamina, not winded, uses an action costing 2
- **THEN** they end with 4 stamina (5 + 1 − 2)

#### Scenario: Winded actors don't recover

- **WHEN** a winded actor with 5 stamina uses an action costing 2
- **THEN** they end with 3 stamina

#### Scenario: Moving is free

- **WHEN** an actor with 5 of 10 stamina moves 3 cells and uses an action costing 2
- **THEN** they end with 4 stamina

#### Scenario: Moving after is free too

- **WHEN** an actor with 5 of 10 stamina and speed 3 moves 1 cell, uses an action costing 2 and then moves 2 cells
- **THEN** they end with 4 stamina

#### Scenario: Bleeding after the second move

- **WHEN** a bleeding actor jabs and then moves
- **THEN** the bleeding loss is applied once the actor stands on the second cell, and the outcome's flags list it
  after the jab's

#### Scenario: No cost for an action never taken

- **WHEN** an actor with 5 of 10 stamina trips on the move before a jab costing 1 and falls prone
- **THEN** they end with 6 stamina (5 + 1) and the jab is not rolled

### Requirement: Opposed d10 rolls

For an action with a `roll` aimed at an opponent, the system SHALL roll d10 + the actor's `roll.attack` stat +
`roll.to_hit` + the actor's attack modifiers against d10 + the defender's `roll.defense` stat + the defender's defense
modifiers. A stat spec `"A|B"` SHALL use the higher of the two stats. A margin above 0 SHALL be a hit, and a margin of
5 or more SHALL be a crit. An action without a `roll` SHALL always hit and never crit.

#### Scenario: Crit threshold

- **WHEN** the attack total is 14 and the defense total is 9
- **THEN** the result is a crit (margin 5)

#### Scenario: A tie misses

- **WHEN** the attack total equals the defense total
- **THEN** the result is a miss

#### Scenario: Better of two stats

- **WHEN** an action has `roll.attack` `"STR|AGI"` and the actor has STR 4, AGI 8
- **THEN** the roll adds 8

#### Scenario: No roll

- **WHEN** the common `help` (no `roll`) is used
- **THEN** no attack or defense die is rolled and the result is `auto`

### Requirement: Condition modifiers

Each condition SHALL carry an attack modifier, a defense modifier and a default duration in the owner's turns, and MAY
carry a speed factor (`CONDITIONS` in `engine/vocab.py` and its speed-factor table). For example:
- dazed −2/−2 for 2 turns;
- pinned 0/−3 until removed;
- down 0/−10 until removed;
- bolstered +2/+1 for 2 turns;
- slowed 0/0, speed ×0.5, for 2 turns;
- rooted 0/0, speed ×0, for 1 turn;
- hastened 0/0, speed ×1.5, for 2 turns;
- burning 0/0 for 4 turns, poisoned 0/0 for 5 turns and wet 0/0 for 3 turns (see "Stacking conditions", "Wet and
  burning cancel each other" and "Slippery").

The modifiers of every condition on a character SHALL add up, and their speed factors SHALL multiply (see grid-movement,
"Speed"). `cornered` SHALL lower defense by 2 only against a defense that uses AGI. Each knockdown SHALL be a permanent
−1 to attack and defense, and 0 stamina SHALL be −2 to both.

#### Scenario: Cornered only against AGI defense

- **WHEN** a cornered defender defends with `STR`
- **THEN** cornered changes nothing
- **WHEN** they defend with `STR|AGI`
- **THEN** their defense is 2 lower

#### Scenario: Out of stamina

- **WHEN** a character has 0 stamina
- **THEN** their attack and defense are both 2 lower

#### Scenario: A leg kick slows

- **WHEN** `leg_kick` hits B
- **THEN** B is slowed for 2 turns, and the narrator line says B is slowed

#### Scenario: A sprint hastens

- **WHEN** A uses `sprint`
- **THEN** A is hastened for 2 turns

### Requirement: Stances absorb one attack

A `guarding` defender SHALL get +3 defense against `strike`, `improvised` and `dirty` actions, and a `bracing` one +3
against `grapple` and `movement` actions. The stance SHALL be used up by that attack, and it SHALL last until the
owner's next turn, including a turn they skip.

#### Scenario: Guard used up

- **WHEN** a guarding defender is attacked with a strike
- **THEN** their defense gets +3 and they are no longer guarding

### Requirement: Damage

On a hit, a `damage` step SHALL roll its `dice` (or, with `held: true`, the held object's dice, thrown dice after a
`throw_held`), add (stat − 4) // 2 when its `stat` (or the held object's `damage_stat`) is set, add 2 on a crit,
deal at least 1, and add 1 after a charge. Damage SHALL lower HP and may take it below 0.

#### Scenario: Damage stat bonus

- **WHEN** a `{"step": "damage", "dice": "1d6", "stat": "STR"}` step rolls 3 for an actor with STR 8, without a crit
- **THEN** it deals 5 damage (3 + (8 − 4) // 2)

### Requirement: Conditions from an action

The system SHALL apply each `condition` step of a list that applies (`on_hit`, `on_crit` on a crit, `on_miss` on a
miss) to the defender, or to the actor when it has `"on": "self"`. A step SHALL be skipped when the roll's margin is
below its `min_margin`. Its `turns` SHALL override the default duration of timed conditions and be ignored by
conditions that last until removed. The `condition` steps on one side SHALL be applied together, so a condition listed
twice keeps the longest timer and each `bleeding`, `burning` or `poisoned` step is its own instance.

#### Scenario: min_margin

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "dazed", "min_margin": 3}]` and hits with margin 2
- **THEN** the defender is not dazed

#### Scenario: turns override

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "rattled", "turns": 2}]` and hits
- **THEN** the defender is rattled for 2 of their own turns

#### Scenario: Two burns in one hit

- **WHEN** an action has two `burning` steps in `on_hit` and hits
- **THEN** the defender has two burning instances of 4 turns each

#### Scenario: The price of a miss

- **WHEN** the haymaker (`on_miss: [{"step": "condition", "on": "self", "cond": "off_balance"}]`) misses
- **THEN** the actor is off balance and the defender is unchanged

### Requirement: Condition timers

At the end of a character's own turn, the system SHALL lower each timed condition by 1 and remove it at 0. Conditions
that last until removed (`null` timer) SHALL stay. Conditions the actor gained during that same turn SHALL not tick.

#### Scenario: A fresh condition lasts its full time

- **WHEN** an actor makes themselves off balance (1 turn) during their own turn
- **THEN** they are still off balance after that turn, and it ends at the end of their next turn

### Requirement: Bleeding stacks

Each `bleeding` application SHALL be a separate instance with its own timer (default 5 turns). At the end of the
bleeder's own turn they SHALL lose 1 HP per instance, which can down or kill them, and each instance's timer SHALL then
tick.

#### Scenario: Two instances

- **WHEN** a character with two bleeding instances ends their turn
- **THEN** they lose 2 HP

### Requirement: Distance between characters

Distance between two characters SHALL be `apart`, `striking` or `clinch`, derived from their positions on the map
and the clinch relations in the fight state (see grid-movement and grappling), never stored. Characters who are
dead, fled, unplaced or not in the scene SHALL be `apart`. An action's `range` SHALL list the distances it can be used
from (default: all), checked from the actor's cell after the move. Its `clinch` and `unclinch` steps SHALL add or end the clinch
relation on a hit, and SHALL move fighters only as closing and slipping away describe. Leaving a clinch SHALL release
a pin or submission between the two.

#### Scenario: Symmetric

- **WHEN** A and B become clinched
- **THEN** A's distance to B and B's distance to A are both clinch, from the one relation

#### Scenario: Keyed by id

- **WHEN** "Aida Grassi" (`aida_grassi.json`) and "Zoie Ross" (`zoie_ross.json`) become clinched
- **THEN** the state's `grapples` hold one clinch whose `holder` and `held` are `aida_grassi` and `zoie_ross` (the one that made it first)

#### Scenario: Wrong range

- **WHEN** an action with `range: ["clinch"]` is tried from striking distance
- **THEN** it is not legal ("wrong range")

#### Scenario: The dead are out of reach

- **WHEN** A, clinched with B, dies
- **THEN** B is apart from A, no longer clinched, and A has no position

### Requirement: Legality

The system SHALL refuse an action, giving a reason, when:

- the actor is dead, down or unconscious;
- the actor doesn't have stamina for its cost;
- the actor is prone or pinned and the action lacks `allow_prone` or `allow_pinned`;
- any `requires` condition fails: creature type (`self_type`, `target_type`), tags (`*_tags` all, `*_tags_any` one entry
  where an entry may be an AND group, `*_tags_not` none), `min_stat`, conditions on either side (`self_has`, `self_not`,
  `target_has`, `target_not`, `target_has_any`), scene tag (`env_tag`, from the scene's tags and the map's `tags`),
  map features next to either side (`self_near`, `target_near`: the character's cell or a neighbour has every listed
  tag), held object (`holding_tag`, `not_holding`, `target_holding`), clinch state (`clinched`, `not_clinched`),
  `not_in_reach`, `target_pinned_by_self` or `target_pins_someone`;
- an opponent action has no defender, the defender is dead, or the distance isn't in its `range`.

Every condition SHALL be judged from the actor's cell after the turn's move. A compulsion on the actor SHALL further
restrict what is legal (see the compulsion spec).

#### Scenario: Scene tag missing

- **WHEN** an action requires `env_tag: "blinding"` and neither the scene tags nor the map's tags include blinding
- **THEN** it is refused with "scene has no 'blinding' (pass --env)"

#### Scenario: Not next to a wall

- **WHEN** wall_slam is tried on a defender in the middle of the room
- **THEN** it is refused with "defender isn't next to a wall"

#### Scenario: Excluded tag

- **WHEN** an action has `requires.target_tags_not: ["undead"]` and the defender is tagged undead
- **THEN** it is refused with "defender is tagged undead"

#### Scenario: Down characters remain targets

- **WHEN** an action requires `target_has: ["down"]` and the defender is down
- **THEN** the defender is a legal target

### Requirement: Going down

When HP reaches 0 or below, the character SHALL go down: they get `down` (−10 defense; it counts as prone) and the
permanent `wounded`, their knockdown count goes up by one, they drop what they hold, any submission on them ends, and
the flag `<name>:down` is raised. A down character SHALL not act but SHALL remain targetable.

#### Scenario: Knocked down

- **WHEN** a character at 3 HP takes 5 damage
- **THEN** they are at −2 HP, down and wounded, with one more knockdown

### Requirement: Death

A character SHALL be dead when HP is below −(max HP / 2). The dead SHALL be untargetable and unhealable, drop what they
hold, and raise `<name>:dead` once. Cleaning up the scene after every action (`cleanup`) SHALL put everyone apart from
the dead, release their pins, and drop any compulsion targeting them.

#### Scenario: Dead threshold

- **WHEN** a character with 20 max HP falls to −11 HP
- **THEN** they are dead (−10 would still be only down)

#### Scenario: No clinch with a corpse

- **WHEN** a character clinched with someone dies and the scene is cleaned up
- **THEN** the survivor is apart from them

### Requirement: Holders who can't act let go

When cleaning up the scene, someone who can no longer act (down or unconscious) SHALL release whoever they pinned or
held. When they have become unable to act since the last cleanup, every clinch they are in SHALL end as well (the pair
are at striking distance, still next to each other). Clinches that opponents start with them later SHALL stay (see the
grappling spec, "A clinch ends when one of the pair goes down").

#### Scenario: Pinner knocked out

- **WHEN** A pins B and A goes down
- **THEN** after cleanup B is no longer pinned, and A and B are at striking distance

#### Scenario: Cleanup again changes nothing

- **WHEN** A is down and already let go, B has clinched A again, and the scene is cleaned up twice
- **THEN** A and B are still clinched and no note is returned

### Requirement: Unconscious

`unconscious` SHALL be a timed condition that stops the character from acting while HP stays above 0, gives −10 defense
and counts as prone. Inflicting it by any route SHALL drop the held object, end a submission on them (a pin stays) and
raise `<name>:unconscious`. It SHALL do nothing to someone already down. At the end of each of their skipped turns the
timer SHALL tick, and at 0 they SHALL wake up dazed (`<name>:woke_up`). A single hit of 4 or more damage SHALL wake them
early, but not the hit that knocked them out. A `remove` step on the defender for `unconscious` SHALL also wake them.

#### Scenario: Hard hit wakes

- **WHEN** an unconscious character takes 4 damage in one hit
- **THEN** they wake up dazed

#### Scenario: The knockout blow doesn't wake

- **WHEN** a 6-damage hit makes someone unconscious
- **THEN** they stay unconscious

### Requirement: Who can act

A character SHALL be able to take a turn only while HP is above 0 and they aren't unconscious. Others SHALL skip their
turns through upkeep: no action, but bleeding, condition timers and hold effects still run, and a stance still ends.

#### Scenario: Down fighter's turn

- **WHEN** a down character with one bleeding instance has their turn
- **THEN** the turn is skipped and they lose 1 HP

### Requirement: Healing

A `heal` step SHALL restore its `dice` in HP to a living target, up to max HP. A target brought back above 0 SHALL lose
`down` and raise `<name>:back_up`, but keep `wounded` and their knockdown count. The common `help` action SHALL heal
1d4 to a downed target from striking or clinch distance, automatically.

#### Scenario: Back up

- **WHEN** a downed character at 0 HP is healed for 3
- **THEN** they have 3 HP, are no longer down, and are still wounded

### Requirement: Catching breath

A `catch_breath` step SHALL restore its `stamina` plus END // 4 stamina, up to the maximum. If anyone is within
striking or clinch distance, the actor SHALL become off balance.

#### Scenario: Breathing in reach

- **WHEN** an actor with END 8 uses catch_breath (`{"step": "catch_breath", "stamina": 4}`) while clinched
- **THEN** they gain 6 stamina and are off balance

### Requirement: Low HP nerve check

When a hit leaves a character above 0 HP but at or below 30% of max HP, they SHALL roll d10 + NRV (−2 if rattled)
against 7, or 9 on later checks. A failed check SHALL make them want to yield (see the compulsion spec), unless
`willing_to_yield` is false.

#### Scenario: First check

- **WHEN** a character with 20 max HP drops to 5 HP and rolls d10 + NRV = 6
- **THEN** they want to yield

### Requirement: Each character's action pool

Each character SHALL be able to use the common pool plus the actions in their own sheet. An own action with the id of a
common action SHALL replace it for that character. A common action whose `requires.self_type` excludes the character's
creature type SHALL not be in their pool at all.

#### Scenario: Override by id

- **WHEN** a sheet has its own `jab`
- **THEN** that character's pool has their jab, not the common one

#### Scenario: Beasts don't see hand moves

- **WHEN** a beast's pool is listed
- **THEN** it has no `jab` (the common jab is humanoid only)

### Requirement: Dice are drawn by purpose

The system SHALL draw every die of the rules through one dice object (`fights.engine.dice.Dice`), asking for each
roll by name and by the fighter it is about: `roll(name, who, spec)` for a die or a sum of dice (`"1d10"`, `"2d6"`)
and `tiebreak(name, who)` for initiative's tie-break. The names SHALL be those of `dice.ROLLS`: `attack`, `defense`,
`damage`, `heal`, `use`, `use_check`, `nerve`, `pass_out`, `yield`, `hold_damage`, `resist`, `gear_check`, `cell_check`,
`cell_damage`, `fall_check`, `spread`, `fall_damage` and `initiative`; a name outside them SHALL be refused. `resolve()`, `upkeep()`, the CLI, the fight
screen, the rating's duels, `balance.simulate()` and the AI's playouts SHALL all roll through it, and no rule SHALL
call `randint()` or `random()` itself. A `Dice` built on a seed SHALL draw, for each roll, one `randint(1, S)` per
die of its spec from `random.Random(seed)` and, for a tie-break, one `random()`, in the order the rules ask, so that
a seed gives the same fight it gave before rolls had names.

#### Scenario: The same seed, the same jab

- **WHEN** `uv run fights-resolve act "Aida Grassi" jab "Zoie Ross" --seed 3 --dry-run` is run before and after the
  change
- **THEN** the two outcomes are identical, rolls, parts and damage included

#### Scenario: A damage roll is one roll

- **WHEN** a hit with `damage` `"2d6"` is resolved on `Dice(7, record=True)`
- **THEN** the damage die total equals the sum of two `randint(1, 6)` from `random.Random(7)` after the attack and
  defense d10s, and the roll is recorded once, as `damage` for the defender with spec `2d6`

#### Scenario: A misspelt roll

- **WHEN** a rule asks `dice.roll("nerv", t)`
- **THEN** it fails with a `ValueError` naming `nerv`

#### Scenario: Unchanged ratings

- **WHEN** `uv run fights-rating "Zoie Ross" -n 10` is run before and after the change
- **THEN** it prints the same level and range, and `uv run pytest tests/test_frozen_ai.py` passes with its
  snapshots as they were

### Requirement: One command, one new state

The engine SHALL take one action as a `Command` (actor, action, target, others, object, compel target, `to`, `then`,
`away`, `land`, scene tags; fighters by id, the action by id in the actor's pool or inline, the object as an index
into the ground or a new object) and SHALL resolve it as `resolve(state, command, dice)`, returning the new state and
the outcome record, without changing the state it was given. `why_not(state, command)` SHALL give the reason the
command isn't legal (None when it is) from the same arguments, and `upkeep(state, actor, dice)` and
`cleanup(state)` SHALL likewise return new states. The sides and the map SHALL come from the state; scene tags from
the command when it gives them, else from the state. `others` absent SHALL mean every present fighter besides the
actor and the target.

#### Scenario: The input is untouched

- **WHEN** a state where A holds a beer bottle and B has hp 20 is resolved with A's `swing_object` on B, which breaks
  the bottle and deals 5
- **THEN** the returned state gives B hp 15 and A empty hands, and the given state still gives B hp 20 and A the
  bottle

#### Scenario: The same command twice

- **WHEN** one state is resolved twice with the same command and two `ScriptedDice` scripted `attack` 9, `defense` 2 and `damage` 3
- **THEN** both outcomes and both returned states are equal

#### Scenario: A pick-up from the ground by index

- **WHEN** two stones lie at 4,4 and A picks up the command's object 1
- **THEN** the returned ground has the stone of index 0, A holds a stone, and the given state's ground still has
  two

#### Scenario: Scene tags from the command

- **WHEN** the state's scene tags are empty and a command with env `wall` uses an action that `requires` `env_tag`
  `wall`
- **THEN** `why_not()` allows it, and the same command without env is refused

### Requirement: Actions are requirements plus effect steps

The system SHALL read an action as action-level fields (`id`, `name`, `description`, `narration`, `category`,
`target`, `range`, `cost`, `allow_prone`, `allow_pinned`, an optional `roll`), a `requires` object whose every key is
one requirement predicate, and up to five lists of effect steps: `before` (before the roll), `always` (after the
roll, hit or miss), `on_hit` (a hit, a crit, an automatic action, a self action, a won contest against clinchers),
`on_crit` (also on a crit) and `on_miss` (on a miss). Each step SHALL be an object `{"step": TYPE, ...}` of one of
the registered types (`damage`, `kill`, `heal`, `self_damage`, `catch_breath`, `condition`, `remove`, `clinch`, `unclinch`,
`slip_away`, `throw`, `close_in`, `dash`, `disengage`, `push`, `drag`, `flee`, `disarm`, `pick_up`, `throw_held`,
`break_held`, `submission`, `break_holds`, `compel`). A step in `on_hit` or `on_crit` with a `min_margin` SHALL be
skipped when the roll's margin is below it, and SHALL apply when the action has no roll.

#### Scenario: A tier on a push

- **WHEN** an action has `on_hit: [{"step": "push", "cells": 2, "min_margin": 4}]` and hits with margin 3
- **THEN** the defender is not pushed

#### Scenario: Always, hit or miss

- **WHEN** the common `throw_object` (`always: [{"step": "throw_held"}]`) misses
- **THEN** the object leaves the actor's hand and lies on the defender's cell

#### Scenario: A closing step-in before the roll

- **WHEN** the common tackle (`before: [{"step": "close_in"}]`) is used from 2 cells away and misses
- **THEN** the actor stands next to the defender and is prone

### Requirement: Effect steps apply in a fixed order

The system SHALL apply an action's steps in one fixed order of slots, the same for every action, and within a slot
the steps of `on_hit` before those of `on_crit`, each list in its own order: `dash`; the free move; `close_in`; the
cost; the roll; `throw_held`; on a miss the `on_miss` steps; on a hit `damage` (rolled here) and `break_held`; the
moving steps (`clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `disengage`, `push`) and a fall over an edge;
`condition` steps on the defender, all applied together, then `disarm` and `remove` on the defender; `break_holds`;
`condition` steps on the actor, all applied together, then `remove` on the actor, `self_damage`, `catch_breath`,
`pick_up`; soft ground; `heal`; `use_held`; the damage dealt (with the low-HP nerve check); `kill`; `submission`, `compel`,
`flee`; the end of the turn. The same seed SHALL give the same outcome as before the actions moved to steps.

#### Scenario: Damage is dealt after the shove

- **WHEN** an action with a `damage` step and a `push` step hits and pushes the defender onto a soft cell
- **THEN** the damage dealt is the rolled damage minus the cell's `soft`

#### Scenario: The same dice, the same outcome

- **WHEN** a fixture action is resolved with a seed before and after its migration to steps
- **THEN** the two outcomes' events and the states after are identical

#### Scenario: A consumable after the heal

- **WHEN** an opponent action with a `heal` step (`1d4`) and a `use_held` step is used with painkillers on a downed B
  with `{"heal": 2, "use": 3}`
- **THEN** the outcome has the `heal` step's `Healed` (2) and `BackUp` first, then the painkillers' `Healed` (3) and
  `ItemUsed`, and B has 5 HP

### Requirement: Steps report what they do

Each step type SHALL be one class with its own params model and SHALL provide `check` (the legality it adds, with its
reason), `apply` (the change it makes, as typed events), `describe` (its words for the fight screen's details, the
editor and the manual) and `expected` (the events it would emit within an outcome class, with chances and exact
distributions for numbers, without drawing dice or changing the state). Each requirement predicate SHALL provide
`check` and `describe`.

#### Scenario: Expected damage

- **WHEN** the expectation of the haymaker's `damage` step (`1d8`, `stat` STR) is asked on a hit for an actor with
  STR 6
- **THEN** it reports `Damaged` with a mean of 5.5 and the distribution of 1d8 + 1

#### Scenario: Words for a step

- **WHEN** the fight screen shows the details of the common shove
- **THEN** its effects say the defender is pushed 1 cell on a hit and falls prone on a crit

### Requirement: Stacking conditions

The system SHALL treat `bleeding`, `burning` and `poisoned` (`vocab.STACKING`) alike: each application SHALL be a
separate instance with its own timer (the table's default, or the step's `turns`), stored as a list of remaining turns.
At the end of the bearer's own turn, kind after kind in that order, they SHALL lose 1 HP per instance, of the kind's
damage type and subject to the bearer's resistance and immunity (`damage-types`), through a
`Damaged` whose `cause` is the condition's name, which can down or kill them (a fighter who died of one kind takes none
of the next), and each instance's timer SHALL then tick, except the instances gained during that same turn. A skipped
turn (`upkeep`) SHALL tick them too. `burning` and `poisoned` SHALL have no attack or defense modifier and no other
effect of their own beyond what the requirements below say; `remove` SHALL take all instances of a kind off.

#### Scenario: Two burning instances

- **WHEN** a character with `burning: [2, 4]` ends their turn
- **THEN** they lose 2 HP (a `Damaged` with amount 2, cause "burning" and a fire part of 2) and have `burning: [1, 3]`

#### Scenario: Poison is bleeding under its own name

- **WHEN** a character with `poisoned: [5]` ends their turn
- **THEN** they lose 1 HP (cause "poisoned") and have `poisoned: [4]`

#### Scenario: Fire and a cut

- **WHEN** a character with one burning and one bleeding instance ends their turn
- **THEN** a `Damaged` of cause "bleeding" and one of cause "burning" are emitted, in the order of `STACKING`
  (bleeding, burning, poisoned), 1 HP each

#### Scenario: A fresh burn does not tick

- **WHEN** a character sets themselves alight during their own turn (`burning` gained, default 4 turns)
- **THEN** after that turn they have `burning: [4]` and have lost 1 HP; it ticks to 3 at the end of their next turn

#### Scenario: A downed fighter still burns

- **WHEN** `upkeep()` runs for a downed character with two burning instances
- **THEN** the events are `Skipped` (why "is down") and `Damaged` (amount 2, cause "burning")

### Requirement: Wet and burning cancel each other

The system SHALL make `wet` and `burning` cancel each other in `R.apply()`, the one place every source of a condition
goes through (an action's `condition` steps, a held object's `inflicts`, a hold's conditions, a cell effect, a spread, a
fall). Giving `wet` to a burning character SHALL remove every burning instance and store `wet`. Giving `burning` to a
wet character SHALL remove `wet` and store no burning. Each removal SHALL emit a `ConditionRemoved` with cause
"cancel". A condition that was not stored SHALL NOT be reported as applied (no `ConditionApplied`, not in a cell effect's
`conditions`, not in the conditions that are fresh). Inside one batch of conditions the non-stacking ones SHALL apply
first and the stacking ones after, so a batch of `wet` and `burning` leaves neither.

#### Scenario: Doused

- **WHEN** a thrown `water bucket` (`inflicts: ["wet"]`) hits A, who has `burning: [3, 1]`
- **THEN** A has no burning and `wet: 3`, and the events include a `ConditionRemoved` of burning with cause "cancel"
  and a `ConditionApplied` of wet

#### Scenario: Dried instead

- **WHEN** B, with `wet: 2`, is shoved onto the Pit's brazier (shoved: 1d6 damage and `burning`) and the damage die is 3
- **THEN** B loses 3 HP, has no burning and no wet, and the events have a `ConditionRemoved` of wet with cause "cancel"
  and no `ConditionApplied` of burning

#### Scenario: A puddle puts the fire out

- **WHEN** a burning A with `burning: [2]` walks onto a cell whose enter effect gives `wet`
- **THEN** A has `wet: 3` and no burning

#### Scenario: Both in one batch

- **WHEN** an action gives the defender `wet` and `burning` in one batch
- **THEN** the defender has neither

### Requirement: Burning spreads in a clinch

The system SHALL, at the end of the turn of a burning character, after the burning damage and before the timers tick,
roll the named roll `spread` for each of their clinch partners in `clinch_partners()` order (partners who are dead or not
in the scene are skipped): d10 plus the partner's AGI against `SPREAD_DC` (9). A total below 9 SHALL give the partner
`burning` through `R.apply()` (4 turns), reported as a `ConditionApplied` with cause "spread" and `by` the burning
character; every roll SHALL be reported as a `Checked` with check "spread". With no clinch partner nothing SHALL be
rolled. A skipped turn SHALL spread too.

#### Scenario: The partner is caught

- **WHEN** A, burning, ends their turn clinched with B (AGI 5) and the `spread` die is 3
- **THEN** the total is 8, B has `burning: [4]`, and a `ConditionApplied` of burning on B has cause "spread" and `by` A

#### Scenario: The partner jumps clear

- **WHEN** the same with the `spread` die at 4
- **THEN** the total is 9, B does not burn, and the `Checked` shows needed 9 and passed

#### Scenario: Not in a clinch

- **WHEN** A, burning, ends their turn standing next to B with no clinch
- **THEN** no `spread` roll is drawn

#### Scenario: A wet partner

- **WHEN** A is burning, clinched with B who has `wet: 2`, and B's `spread` total is 8
- **THEN** B loses wet and does not burn

### Requirement: Slippery

The system SHALL make a wet fighter slippery. Against an action whose `on_hit` or `on_crit` puts the defender prone or
pushes them, the wet defender's defense roll SHALL have a part "slippery" of -1; against an action that clinches or pins
them, a part "slippery" of +1; an action that does both SHALL add no part. The AGI check of a cell effect (`cell_check`)
and of a fall (`fall_check`) of a wet fighter SHALL carry a part "wet" of -1. A dry fighter SHALL have none of these.

#### Scenario: A trip on a wet floor

- **WHEN** B, wet, defends with AGI 5 against `trip`
- **THEN** B's defense roll has the part ["slippery", -1] and totals die + 4

#### Scenario: Hard to hold

- **WHEN** B, wet, defends against `grab` (which clinches)
- **THEN** B's defense has the part ["slippery", 1]

#### Scenario: The tackle nets out

- **WHEN** B, wet, defends against `tackle` (clinch and prone)
- **THEN** B's defense has no slippery part

#### Scenario: A wet fall

- **WHEN** a wet fighter with AGI 5 falls and the `fall_check` die is 2
- **THEN** the check's parts include ["wet", -1] and its total is 6

### Requirement: Putting out the flames

The system SHALL offer two common actions against burning. `put_out` ("stop, drop and roll", recovery, a self action
costing 2 stamina, allowed while prone) SHALL require the actor to be burning and not clinched, remove every burning
instance (a `ConditionRemoved`) and make the actor prone. `smother` ("beat out the flames", recovery, an opponent
action at striking or clinch range costing 2 stamina, humanoids only) SHALL require the target to be burning, with no
roll, and remove every burning instance from the target. Neither SHALL be legal against anyone not burning.

#### Scenario: Stop, drop and roll

- **WHEN** A, with `burning: [3, 2]` and 6 stamina, uses `put_out`
- **THEN** A has no burning, is prone, has 4 stamina left, and the events include `ConditionRemoved` of burning

#### Scenario: Not while held

- **WHEN** A is burning and clinched with B
- **THEN** `why_not()` refuses `put_out`

#### Scenario: A friend beats it out

- **WHEN** C stands beside the burning A and uses `smother` on A
- **THEN** A has no burning and is not prone, and C is unchanged

#### Scenario: Nothing to put out

- **WHEN** A is not burning
- **THEN** `put_out` and `smother` against A are refused

### Requirement: Killing outright

A `kill` step SHALL take a living defender just past the death line, whatever their HP, resistances and immunities, with
no dice: a `Damaged` of cause `kill` with no parts, then `Died`. It SHALL leave no blood, soil, lumps or overkill. On a
dead defender nothing SHALL happen. The AI SHALL expect it as all the HP between the defender and death.

#### Scenario: One touch

- **WHEN** A hits B, at full HP and resistant to blunt, with an action whose `on_hit` is `[{"step": "kill"}]`
- **THEN** B is dead just past the death line, and the turn leaves no mark and no overkill

#### Scenario: A miss

- **WHEN** the same action misses
- **THEN** B is unhurt

### Requirement: Mending wounds

A `mend` step SHALL take its `wounds` (at least 1, default 1) off a living target's knockdowns, never below 0, and
SHALL remove `wounded` when no knockdown is left. It SHALL take an optional `check` (`{stat, dc}`): the actor rolls
the roll `mend_check` (d10 + the stat) and, below the `dc`, nothing is mended and a `Checked` event reports the miss. A
target mended since their last full sleep SHALL not be mended again ("already patched up today"): a mend that takes at
least one knockdown off SHALL set the status key `mended`, which a full sleep (`world-rest`) clears and which a fight
keeps. A target with no knockdown SHALL make the step refuse ("no wounds to tend"). A `Mended` event SHALL report who
was mended, how many wounds and how many are left. On a dead target nothing SHALL happen.

#### Scenario: One wound tended

- **WHEN** B has two knockdowns and `wounded`, and A plays an action with `{"step": "mend"}` on B
- **THEN** B has one knockdown, is still wounded, has `mended`, and the outcome has `Mended` with `left` 1

#### Scenario: The last wound

- **WHEN** B has one knockdown and `wounded`, and is mended for one wound
- **THEN** B has no knockdown and is no longer wounded

#### Scenario: Not twice a day

- **WHEN** B was mended and hasn't slept since
- **THEN** another action with a `mend` step on B is refused with "already patched up today"

#### Scenario: A clumsy hand

- **WHEN** A plays a mend with `"check": {"stat": "WIT", "dc": 9}` on B with two knockdowns, with `{"mend_check": 3}`
  and WIT 4
- **THEN** B still has two knockdowns, has no `mended`, and the outcome has `Checked` (missed) and no `Mended`

#### Scenario: Nothing to tend

- **WHEN** B has no knockdown
- **THEN** an action with a `mend` step on B is refused with "no wounds to tend"

### Requirement: Action charges

An action SHALL accept `charges` (at least 1): how many times a fighter can play it between two recharges. Playing it
SHALL spend one charge whatever its result, counted in the fighter's status key `charges_used` (`{action id: n}`); an
action with none left SHALL be refused ("no charges left until a sleep"). Charges SHALL come back in full (the key
cleared) when a fight starts on a fresh sheet, after a full sleep in a world (`world-rest`), between two steps of a
campaign and between two rounds of a tournament; within one fight they never come back. The action list SHALL show
the charges left beside an action that has them ("1/2"). An action without `charges` SHALL play as today.

#### Scenario: Twice a day

- **WHEN** Aria Calder's `field_dressing` has `"charges": 2` and she plays it twice in a fight
- **THEN** a third `field_dressing` is refused with "no charges left until a sleep", and the action list shows "0/2"

#### Scenario: Spent on a miss

- **WHEN** an action with `"charges": 1` and a roll misses
- **THEN** its charge is spent all the same

#### Scenario: A new fight

- **WHEN** a fighter spent every charge of an action in one fight and a new fight starts on their sheet
- **THEN** the action has all its charges

#### Scenario: Between campaign steps

- **WHEN** a campaign's party fighter spent a charge in the first step
- **THEN** they start the next step with all their charges

