## ADDED Requirements

### Requirement: Aiming from the command line

`act` SHALL take `--aim X,Y` (`X,Y,LEVEL` above the ground level) for an area action that is aimed, refuse it for an
`around` and for an action that isn't an area action, and print each caught fighter's result in the outcome's JSON.

#### Scenario: A lob from the command line

- **WHEN** `uv run fights-resolve act A lob_firebomb --aim 5,5` is run with B on 5,5 and A holding a molotov
- **THEN** the outcome's JSON lists B among the caught with its result

#### Scenario: Aim without an area

- **WHEN** `--aim 5,5` is given with `jab`
- **THEN** it exits with a message that `jab` takes no aim
