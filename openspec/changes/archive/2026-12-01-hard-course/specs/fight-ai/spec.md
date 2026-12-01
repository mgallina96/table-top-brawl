## ADDED Requirements

### Requirement: Falls are priced with their landing

The AI's expected events of a fall SHALL include the `shoved` effects of the cell the fall lands on (`fall_landing()`'s
cell), as the rules apply them, besides the fall's damage, its prone chance and an obstacle's `shoved` effects.

#### Scenario: Not onto the spikes

- **WHEN** an AI fighter can shove an enemy off a ledge onto a plain floor, or off another ledge onto spikes (`shoved`:
  1d6), both falls one level
- **THEN** the shove onto the spikes is worth more

#### Scenario: A runner minds the spikes

- **WHEN** a runner chooses between two equally long jumps whose short landings fall onto spikes on one side and onto
  a plain floor on the other
- **THEN** the jump over the plain floor scores higher

### Requirement: Push traps are priced by where they push

The AI's expected events of a cell effect with `push` SHALL be the effect's own events, plus the `shoved` events along
the push's way from that cell (a fall when it ends in open air), weighted by the chance that the effect applies (1, or
1 minus the check's chance). Hidden cells SHALL stay unknown to the AI.

#### Scenario: Round the plate

- **WHEN** a runner on a walkway can step on a visible spring plate (enter: AGI against 7, push 2 into open air) or
  jump over it with an 80% chance
- **THEN** the AI's pick is the jump

#### Scenario: A plate against a wall

- **WHEN** a visible plate pushes into a wall cell (no cell covered) and has no damage or condition
- **THEN** stepping on it is priced as harmless

### Requirement: Dropping when it is the shorter way

The path steps towards a fighter's goal SHALL count drop links: from a standable cell next to open air on its level, to
the cell a fall from that open air lands on, at a cost of `DROP_STEPS` (6) per level fallen. The AI SHALL list a drop
(a jump aimed at adjacent open air) only when the drop's landing has fewer path steps to the goal than the take-off
cell's way without that drop, and SHALL value it as one sure landing: the fall's events and the goal progress from the
landing cell. A fighter with no goal SHALL never be offered a drop by the field.

#### Scenario: Can't make the pillars

- **WHEN** a runner (AGI 2, jumping reach 2) stands at the start of a pillar section whose first gap needs a jump of
  length 3, and the section's pit leads by a stair to the section's end
- **THEN** the AI's pick is a drop into the pit, then the walk to the stair

#### Scenario: Can make the pillars

- **WHEN** a runner with AGI 8 stands at the same place
- **THEN** the AI's pick is a jump onto the first pillar

#### Scenario: No goal, no drop

- **WHEN** a brawler with no goal stands on the Loft's mezzanine next to its open edge, with an enemy on the ground
  floor
- **THEN** no drop is among the AI's listed moves
