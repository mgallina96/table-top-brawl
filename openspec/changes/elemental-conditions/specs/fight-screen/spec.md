## MODIFIED Requirements

### Requirement: The roster

The roster SHALL draw, per fighter: the actor's `▶` or the target's `◎`, the map label in the side's colour, the name
(cut with "…"; "AI" after it for an AI-played fighter), HP and stamina as bars with "value/max" written over them, and
the distance to the actor in path steps ("—" for the actor, "off" without a cell); then, wrapped to the roster's width
on further lines, the creature type (not humanoid), the side, "fixed", and every condition in full (timers,
the instances of bleeding, burning and poison, wounds, a submission hold, a compulsion), and what they hold. Every other fighter SHALL be on a
stripe, the actor's lines on their own background and the target's on another. When the roster is too narrow for the
name, the bars SHALL go on a line of their own under it. A click on an opponent's lines SHALL make them the target.

#### Scenario: A hurt target

- **WHEN** Aria Calder, the target, has 9 of 28 HP and is prone for 1 turn and bleeding twice
- **THEN** her bar reads "9/28", a line under her name says "prone (1) · bleeding ×2 (2, 3)", and her lines are on the
  target's background

#### Scenario: A burning fighter

- **WHEN** Aria Calder, the target, burns twice with 2 and 3 turns left
- **THEN** her lines say "burning ×2 (2, 3)"

#### Scenario: A click on the roster

- **WHEN** the user clicks B's lines in the roster
- **THEN** B is the target

## ADDED Requirements

### Requirement: Burning and poisoned fighters on the map

A fighter's map cell SHALL carry a background marker by the first that applies: held (pinned or in a submission hold),
burning (`BURN_BG`), bleeding (`BLEED_BG`), poisoned (`POISON_BG`).

#### Scenario: Burning wins over bleeding

- **WHEN** a fighter is bleeding and burning
- **THEN** their cell has the burning background

#### Scenario: Held wins over burning

- **WHEN** a fighter is pinned and burning
- **THEN** their cell has the held background
