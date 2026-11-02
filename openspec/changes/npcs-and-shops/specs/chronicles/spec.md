## ADDED Requirements

### Requirement: Flags and NPC facts

The chronicle state SHALL keep `flags` (world flags, in the order set, only accumulating) and `npcs` (per NPC id: its
`fate`, its `carry` and, for a shopkeeper, the day of its last restock). A chronicle without them SHALL load with
none. The load check SHALL drop, with a warning, the facts of an NPC the world no longer has, and the place facts that
name a preset now replaced by an NPC.

#### Scenario: Vince was deleted

- **WHEN** a chronicle has facts for `vince` and the world no longer has that NPC
- **THEN** the load check drops them and warns, and the chronicle loads

### Requirement: Talk and haggle entries

A `talk` entry SHALL name the fighter, the NPC (or preset), the node, the line shown, the choice's text and the
effects applied with their results (objects and counts moved, money moved, flags set, cells revealed, who joined).
Replaying SHALL apply the recorded results and never ask a provider. A `haggle` entry SHALL name the fighter, the NPC,
the roll and whether it met the dc. Undo SHALL take a talk back with its effects, but refuse a talk that joined someone
or started a fight ("words can't be taken back now"); undo SHALL take a haggle back, and haggling again in the same
place in the chronicle draws the same roll.

#### Scenario: Taking back a rumour

- **WHEN** Aida's talk set `heard_about_alley` and revealed the back alley, and the player undoes it
- **THEN** the flag is not set and the cells it revealed are unseen again

#### Scenario: Same roll

- **WHEN** a haggle drew 3, the player undoes it and haggles again
- **THEN** the roll is 3 again
