## ADDED Requirements

### Requirement: An action's effect light

An action SHALL accept an optional `light`, an object with any of these keys:

- `brightness`: a number from 0 to 10;
- `color`: `#rrggbb`;
- `radius`: a number above 0 and at most 10.

An explicit null, an unknown key or a value out of range SHALL be refused, with the field's path in the message. A
`light` on an action that is never fiery (its steps give no `burning`) SHALL be accepted and SHALL draw a lint
warning that it lights nothing, since it may be fiery through a held object.

#### Scenario: A brighter breath

- **WHEN** the creature action `fire_breath` has `"light": {"brightness": 2, "color": "#ffd060"}`
- **THEN** the creature template loads

#### Scenario: Out of range

- **WHEN** an action has `"light": {"brightness": -1}`
- **THEN** it is refused with a message naming `light.brightness`

#### Scenario: Null light

- **WHEN** an action has `"light": null`
- **THEN** it is refused as an explicit null

### Requirement: The lighting file's fields

A setting's `lighting.json` SHALL accept only the following, and SHALL refuse anything else, a wrong type or a value
out of range, naming the key:

- `eye`: an object of any of
  - `key` (above 0, below 1);
  - `min` (above 0);
  - `max` (at most 100, and not below the merged `min`);
  - `open_s` and `close_s` (above 0, at most 10);
- `ambient`, `glow` and `tint`: each from 0 to 1;
- `effects`: an object with `brightness`, `color` and `radius`, as an action's `light`;
- `_`-prefixed notes.

#### Scenario: The shipped file

- **WHEN** the shipped `base` setting's `lighting.json` is read
- **THEN** it is valid, and equals the built-in defaults

#### Scenario: An unknown key

- **WHEN** a `lighting.json` has `"exposure": 2`
- **THEN** it is refused, naming `exposure`
