## ADDED Requirements

### Requirement: Actions are requirements plus effect steps

The system SHALL read an action as action-level fields (`id`, `name`, `description`, `narration`, `category`,
`target`, `range`, `cost`, `allow_prone`, `allow_pinned`, an optional `roll`), a `requires` object whose every key is
one requirement predicate, and up to five lists of effect steps: `before` (before the roll), `always` (after the
roll, hit or miss), `on_hit` (a hit, a crit, an automatic action, a self action, a won contest against clinchers),
`on_crit` (also on a crit) and `on_miss` (on a miss). Each step SHALL be an object `{"step": TYPE, ...}` of one of
the registered types (`damage`, `heal`, `self_damage`, `catch_breath`, `condition`, `remove`, `clinch`, `unclinch`,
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
`pick_up`; soft ground; `heal`; the damage dealt (with the low-HP nerve check); `submission`, `compel`, `flee`; the
end of the turn. The same seed SHALL give the same outcome as before the actions moved to steps.

#### Scenario: Damage is dealt after the shove

- **WHEN** an action with a `damage` step and a `push` step hits and pushes the defender onto a soft cell
- **THEN** the damage dealt is the rolled damage minus the cell's `soft`

#### Scenario: The same dice, the same outcome

- **WHEN** a fixture action is resolved with a seed before and after its migration to steps
- **THEN** the two outcomes' events and the states after are identical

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

## MODIFIED Requirements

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

- **WHEN** an action rolls `attack: "STR|AGI"` and the actor has STR 4, AGI 8
- **THEN** the roll adds 8

#### Scenario: No roll

- **WHEN** the common `help` (no `roll`) is used
- **THEN** no attack or defense die is rolled and the result is `auto`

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
twice keeps the longest timer and each `bleeding` step is its own instance.

#### Scenario: min_margin

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "dazed", "min_margin": 3}]` and hits with margin 2
- **THEN** the defender is not dazed

#### Scenario: turns override

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "rattled", "turns": 2}]` and hits
- **THEN** the defender is rattled for 2 of their own turns

#### Scenario: The price of a miss

- **WHEN** the haymaker (`on_miss: [{"step": "condition", "on": "self", "cond": "off_balance"}]`) misses
- **THEN** the actor is off balance and the defender is unchanged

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
