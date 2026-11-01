## MODIFIED Requirements

### Requirement: Effect steps apply in a fixed order

The system SHALL apply an action's steps in one fixed order of slots, the same for every action, and within a slot
the steps of `on_hit` before those of `on_crit`, each list in its own order: `dash`; the free move; `close_in`; the
cost; the roll; `throw_held`; on a miss the `on_miss` steps; on a hit `damage` (rolled here) and `break_held`; the
moving steps (`clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `disengage`, `push`) and a fall over an edge;
`condition` steps on the defender, all applied together, then `disarm` and `remove` on the defender; `break_holds`;
`condition` steps on the actor, all applied together, then `remove` on the actor, `self_damage`, `catch_breath`,
`pick_up`; soft ground; `heal`; `use_held`; the damage dealt (with the low-HP nerve check); `submission`, `compel`,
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
