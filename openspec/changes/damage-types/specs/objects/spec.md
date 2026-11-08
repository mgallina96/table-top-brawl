## MODIFIED Requirements

### Requirement: Common equipment

The common objects SHALL include, each tagged `equipment`:
- `leather jacket` (body, weight 3): defense +1 for strikes;
- `kevlar vest` (body, weight 5): resistant to piercing, AGI −1;
- `motorcycle helmet` (head, light, weight 2): defense +1 for strikes, resist dazed with an END check of dc 8;
- `gas mask` (head, light, weight 1): immune to poisoned and blinded, WIT −1;
- `work gloves` (hands, light, weight 1): attack +1 for grapples;
- `brass knuckles` (hands, light, weight 1): attack +1 for strikes;
- `steel-toe boots` (feet, weight 3): resist slowed with a STR check of dc 7;
- `lucky charm` (accessory, light, weight 1): NRV +1.

#### Scenario: The common pieces

- **WHEN** the common objects are loaded
- **THEN** the eight pieces are there, each with its slot, and every one passes the object lint

#### Scenario: The vest against a pistol

- **WHEN** B wearing a kevlar vest is shot for 8
- **THEN** B loses 4 HP
