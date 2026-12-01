# mark-ageing Specification

## Purpose
TBD - created by archiving change stacking-marks. Update Purpose after archive.
## Requirements
### Requirement: Blood ages by rounds in the browser

The web client SHALL shade a blood mark by the rounds since it was made. A blood mark here is a `drip`, `blood`,
`spray`, `pool`, `lumps`, `smear`, `track`, `splash`, `splat` or `smudge` whose material is `blood` (no `gore` field
or `"gore": "blood"`).

- **Its age:** `age` = clamp(node `round` − mark `round`, 0, `AGE_ROUNDS` (12)). A mark of round 0 on a node of round
  ≥ 1 SHALL have the full age.
- **Its shade:** the colour the mark settles to today (dried from `rgb(150,14,22)` to `rgb(78,8,12)`, its own `blood`
  colour dried the same way, or the heat's char under `gore-effects`) SHALL be mixed toward `AGED` (`rgb(42,24,16)`)
  by `age ÷ AGE_ROUNDS`.
- **With the arrival:** the 7-second drying of `web-mapview` SHALL run first, toward the age-0 shade. The ageing
  applies from the next round on.
- **Never gone:** an aged mark SHALL keep its shape and opacity. Only its colour changes.
- **Others:** a mark of another material, a `scorch`, a `singe`, a `charred` and `debris` SHALL NOT be aged.
- **The flag:** the ageing SHALL apply with the gore flag on or off.

The Textual map SHALL draw marks as before, with no ageing.

#### Scenario: Fresh this round

- **WHEN** a node of round 5 holds a settled `pool` of round 5
- **THEN** it is drawn in `rgb(78,8,12)`

#### Scenario: Halfway

- **WHEN** a node of round 11 holds a settled `pool` of round 5
- **THEN** it is drawn in `rgb(78,8,12)` mixed halfway toward `rgb(42,24,16)`

#### Scenario: Old blood

- **WHEN** a node of round 30 holds a settled `pool` of round 5
- **THEN** it is drawn in `rgb(42,24,16)`, with the same shape as when it was fresh

#### Scenario: Oil doesn't age

- **WHEN** a node of round 30 holds a `pool` of round 5 carrying `"gore": "oil"`, with the gore flag on
- **THEN** it is drawn as a round-5 node would draw it

#### Scenario: A new round

- **WHEN** a patch raises the node's `round` from 5 to 6 and adds no mark
- **THEN** every settled blood mark of round 5 or later is drawn one twelfth further toward `AGED`

#### Scenario: Arriving in an old fight

- **WHEN** a patch adds a fresh `blood` mark of round 20 to a node of round 20
- **THEN** it dries from `rgb(150,14,22)` to `rgb(78,8,12)` over 7 seconds, and isn't darkened further that round

