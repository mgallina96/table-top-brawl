## MODIFIED Requirements

### Requirement: Scenario from requirements

The system SHALL build throwaway attacker and defender sheets (from a baseline or a real sheet, with fresh
status and the sheet's tags kept, but no own actions) set up so the action is legal, by placing them at the action's
range and then letting every requirement predicate of the action and every step of the action arrange what it needs:
the attacker's stats raised to `min_stat` (noted), creature types as required, the tags the action asks for added
(the first `*_tags_any` entry) and the tags it excludes removed, conditions on either side, a pin, a held object of
the needed tag, the scene tag, a pinned bystander for a `break_holds` step, an object to pick up for a `pick_up`
step, a compulsion target for a `compel` step with `target: choose`, a run-up for `roll.charge`, and two cells between
the pair for a `close_in` step. Each assumption SHALL be listed in the report's notes. If the action still isn't
legal, the report SHALL hold the reason instead of figures. Every predicate and step type SHALL define its
arrangement or declare that it needs none.

#### Scenario: Excluded tag on a real sheet

- **WHEN** an action with `target_tags_not: ["armored"]` is analysed against a sheet tagged armored
- **THEN** the defender is untagged for the scenario and the notes say "defender untagged armored"

#### Scenario: Shipped actions can be set up

- **WHEN** any shipped action is analysed against every-stat-5 baselines
- **THEN** it isn't blocked

#### Scenario: A step type without an arrangement

- **WHEN** a step type is registered with no `arrange()` and without declaring that it needs none
- **THEN** the registry test fails naming it

### Requirement: Builder score

The system SHALL compute the builder's heuristic for damaging opponent actions: (average of the `damage` step's dice +
1.5 × number of `condition` steps on the defender in `on_hit` + `roll.to_hit`) / cost (cost at least 1).

#### Scenario: Score of a 1d6 strike

- **WHEN** an action has a `1d6` damage step and one condition step on the defender in `on_hit`, no to_hit and costs 2
- **THEN** its builder score is (3.5 + 1.5) / 2 = 2.5
