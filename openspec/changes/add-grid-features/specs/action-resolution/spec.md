## MODIFIED Requirements

### Requirement: Legality

The system SHALL refuse an action, giving a reason, when:

- the actor is dead, down or unconscious;
- the actor doesn't have stamina for its cost;
- the actor is prone or pinned and the action lacks `allow_prone` or `allow_pinned`;
- any `requires` condition fails: creature type (`self_type`, `target_type`), tags (`*_tags` all, `*_tags_any` one entry
  where an entry may be an AND group, `*_tags_not` none), `min_stat`, conditions on either side (`self_has`, `self_not`,
  `target_has`, `target_not`, `target_has_any`), scene tag (`env_tag`, from the scene's tags and the map's `tags`),
  map features next to either side (`self_near`, `target_near`: the character's cell or a neighbour has every listed
  tag), held object (`holding_tag`, `not_holding`, `target_holding`), clinch state (`clinched`, `not_clinched`),
  `not_in_reach`, `target_pinned_by_self` or `target_pins_someone`;
- an opponent action has no defender, the defender is dead, or the distance isn't in its `range`.

Every condition SHALL be judged from the actor's cell after the turn's move. A compulsion on the actor SHALL further
restrict what is legal (see the compulsion spec).

#### Scenario: Scene tag missing

- **WHEN** an action requires `env_tag: "blinding"` and neither the scene tags nor the map's tags include blinding
- **THEN** it is refused with "scene has no 'blinding' (pass --env)"

#### Scenario: Not next to a wall

- **WHEN** wall_slam is tried on a defender in the middle of the room
- **THEN** it is refused with "defender isn't next to a wall"

#### Scenario: Excluded tag

- **WHEN** an action has `requires.target_tags_not: ["undead"]` and the defender is tagged undead
- **THEN** it is refused with "defender is tagged undead"

#### Scenario: Down characters remain targets

- **WHEN** an action requires `target_has: ["down"]` and the defender is down
- **THEN** the defender is a legal target
