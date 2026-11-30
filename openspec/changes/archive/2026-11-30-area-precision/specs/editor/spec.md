## ADDED Requirements

### Requirement: Precision in the action and object forms

The object form SHALL edit `precision` as an integer from −5 to 5, and the action form SHALL for a burst (beside its
`aim_range`) or an action that already has one; 0 SHALL remove the key.

#### Scenario: A precise rifle

- **WHEN** the author sets precision 2 on the sniper rifle object and saves
- **THEN** the file has `"precision": 2` on it

#### Scenario: Back to zero

- **WHEN** the author sets an action's precision to 0 and saves
- **THEN** the action has no `precision` key
