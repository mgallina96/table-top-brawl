## ADDED Requirements

### Requirement: Scenarios are placed on the arena

The scenario built for an action SHALL place the attacker and the defender on the default arena at a distance the
action can be used from (adjacent for striking and clinch, 3 cells for apart, 2 for closing actions), with the
bystander for interrupts adjacent to the defender. A dash scenario SHALL give a destination within twice the
attacker's speed, and a disengage scenario a free cell to move to.

#### Scenario: Closing action

- **WHEN** tackle is analysed
- **THEN** the defender stands 2 cells from the attacker and the action isn't blocked

#### Scenario: Shipped actions still set up

- **WHEN** any shipped action is analysed against every-stat-5 baselines on the arena
- **THEN** it isn't blocked
