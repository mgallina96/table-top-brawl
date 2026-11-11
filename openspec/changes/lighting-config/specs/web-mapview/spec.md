## ADDED Requirements

### Requirement: The light's look from the setting and the action

The map's `light` field SHALL carry `look`, the active setting's merged lighting without `effects`, with every key
filled: `{eye: {key, min, max, open_s, close_s}, ambient, glow, tint}`. Each fire effect sent with a motion's `play`
SHALL carry `light: {brightness, color, radius}`: the striking action's `light`, each missing key from the setting's
`effects`.

The client SHALL draw with these values in place of the numbers the other light requirements name, which are
the shipped defaults:

- **The darkness:** the ambient of a dark map, the glow and the tint;
- **The eye:** its target brightness (`key`), its limits (`min`, `max`) and its time constants (`open_s` opening up,
  `close_s` closing down);
- **An effect's flames:** each flame cell is a light in the effect's `color`, peaking at `min(1.2, 3/√n) ×
  brightness` for an effect of `n` flame cells, its curve stretched by `√brightness`: it reaches
  `LIGHT_REACH × radius × √brightness` cells and its core is `max(LIGHT_CORE × radius × √brightness, 0.5)`, as an
  inverse-square light `brightness` times brighter would carry. At brightness 1 that is the shipped flame exactly.
  The map's own lights keep their reach of `LIGHT_REACH × N`.

A node or an effect without these fields SHALL be drawn with the shipped defaults.

#### Scenario: The look sent

- **WHEN** the active setting's lighting has `"glow": 0.5` and `"eye": {"key": 0.6}`
- **THEN** a fight map node's `light.look` has `glow` 0.5, `eye.key` 0.6, and every other key at its default

#### Scenario: A brighter breath sent

- **WHEN** a creature whose `fire_breath` has `"light": {"brightness": 2}` breathes on a dark map
- **THEN** the motion's fire effect has `light` `{brightness: 2, color: "#ff8a30", radius: 2.5}`

#### Scenario: A plain firebomb sent

- **WHEN** a firebomb (`lob_firebomb`, no `light`) bursts
- **THEN** its effect's `light` is the setting's `effects`

#### Scenario: Brighter flames drawn

- **WHEN** the same fire effect is drawn on the same dark map, once with brightness 1 and once with brightness 2, the
  eye held still
- **THEN** the darkness next to its cells at its peak is lighter with brightness 2

#### Scenario: The eye's key drawn

- **WHEN** a dark map with one light is shown with `eye.key` 0.6 and, separately, with the default 0.4, each until
  the eye settles
- **THEN** the settled exposure is higher with 0.6

#### Scenario: A blast lights far

- **WHEN** on a dark map 44 cells wide an effect with radius 4 and brightness 9 burns at one end, the eye held still
- **THEN** the darkness at a cell 35 cells away rises above the ambient while it burns, where the same effect at
  brightness 1 leaves it at the ambient
