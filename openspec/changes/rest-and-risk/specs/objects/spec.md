## ADDED Requirements

### Requirement: Mending supplies

A consumable's `use` SHALL accept `mend` (a number of wounds, at least 1), applied by `use_held` after `heal` and
before `stamina`, by the rules of the `mend` step (the once-per-sleep `mended` limit included; an object whose `use`
mends refuses on a target with nothing it can do: no knockdown and nothing else in its `use` that applies, or
`mended`). The common objects SHALL include `first aid kit` (light, consumable, 3 uses): mends one wound and removes
bleeding. The common actions SHALL include `patch_up` ("patch them up": recovery, an opponent action at striking or
clinch distance, cost 2, humanoids, automatic, on a hit a `mend` step with `"check": {"stat": "INT", "dc": 8}`), legal
on a downed or unconscious person.

#### Scenario: A first aid kit

- **WHEN** A holding a first aid kit with 3 uses uses it on B, who has one knockdown, `wounded` and is bleeding
- **THEN** B has no knockdown, is neither wounded nor bleeding, has `mended`, and A holds the kit with `"uses": 2`

#### Scenario: Patched up by hand

- **WHEN** A (INT 6) plays `patch_up` on B with two knockdowns, with `{"mend_check": 4}`
- **THEN** B has one knockdown and `mended`

#### Scenario: Nothing a kit can do

- **WHEN** A holds a first aid kit and B has no knockdown, isn't bleeding, or has `mended` and isn't bleeding
- **THEN** using it on B is refused, and no use is spent
