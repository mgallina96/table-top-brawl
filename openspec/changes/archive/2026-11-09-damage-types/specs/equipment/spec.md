## MODIFIED Requirements

### Requirement: Equipment pieces

An object SHALL accept `wear`: a `slot` (`head`, `body`, `hands`, `feet` or `accessory`) and at least one of `stats`
(a bonus or penalty per stat, −3 to +3, not 0), `resistant` (a list of damage types), `mods`
(`attack` and `defense`, each per action category, `shot` or `all`, −3 to +3), `immune` (a list of conditions and
damage types) and `resist` (a list of `{cond, check: {stat, dc}}`). An object with `wear` SHALL carry the tag
`equipment`, the tag SHALL need a `wear`, and an object SHALL not have both `wear` and `use`. Only conditions an
action, an object or a cell can give SHALL be accepted in `immune` and `resist` (not `down`, `wounded`, `pinned` or
`compelled`). A `wear` with `soak` SHALL be rejected.

#### Scenario: A helmet

- **WHEN** an object is `{"name": "motorcycle helmet", "tags": ["light", "equipment"], "weight": 2, "wear": {"slot":
  "head", "mods": {"defense": {"strike": 1}}, "resist": [{"cond": "dazed", "check": {"stat": "END", "dc": 8}}]}}`
- **THEN** it is accepted

#### Scenario: Gear without the tag

- **WHEN** an object has a `wear` and tags `["light"]`
- **THEN** it is rejected, saying a `wear` needs the tag `equipment`

#### Scenario: Immune to being down

- **WHEN** an object's `wear` has `"immune": ["down"]`
- **THEN** it is rejected, naming `down` as a condition gear can't stop

#### Scenario: Soak is gone

- **WHEN** an object's `wear` has `"soak": {"blunt": 2}`
- **THEN** it is rejected

## REMOVED Requirements

### Requirement: Soaking damage

**Reason**: Replaced by resistance and immunity by damage type (`damage-types`); flat soak was a second reduction
layer.
**Migration**: Use `wear.resistant` for a damage type, `wear.mods.defense` for lighter protection.
