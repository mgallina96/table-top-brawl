## MODIFIED Requirements

### Requirement: Scenario state survives a resume

`fight.settings` SHALL keep a scenario fight's objectives, waves and state (round, preset refs, fled fighters, waves
arrived, the outcome, whether play went on after it), and `--resume` SHALL restore them without reading the scenario
file. Every fighter in the state SHALL be an id (fight-state, Fighter ids): `refs` maps each preset id to a fighter
id, and `fled`, `started`, `seen`, `aftermath` and `aftermath_cycle` hold fighter ids; `names` SHALL map each fighter
id the state has seen to their name, so an objective's text can name a fighter no longer in the scene. A state saved
with names (a `fight.settings` without `version`) SHALL be translated to ids on load.

#### Scenario: Resuming mid-scenario

- **WHEN** a scenario fight in round 5 with the round-4 wave arrived is resumed
- **THEN** the round is 5, the wave doesn't arrive again, and the objectives are checked as before

#### Scenario: Protecting someone who goes down

- **WHEN** a scenario's preset `aida` (sheet `fighters/aida_grassi.json`) must be protected and Aida goes down
- **THEN** `refs` has `"aida": "aida_grassi"` and the outcome's text says "Aida Grassi is down"

#### Scenario: An old scenario state

- **WHEN** a `fight.settings` without `version` has `"scenario_state": {"refs": {"aida": "Aida Grassi"}, "fled":
  ["Aida Grassi"], ...}` and the fight is resumed
- **THEN** `refs` is `{"aida": "aida_grassi"}` and `fled` is `["aida_grassi"]`
