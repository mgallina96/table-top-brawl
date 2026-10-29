## MODIFIED Requirements

### Requirement: Rounds

The fight screen SHALL count rounds in a scenario fight, starting at 1 and adding one each time the turn order wraps,
show the round and the first objective with a count or a round in the sub-title, and keep the round in the fight state's
`scenario` (fight-state), so that taking a turn back restores the round it was played in.

#### Scenario: The second round

- **WHEN** the last fighter in the order ends their turn
- **THEN** the sub-title says "Round 2"

#### Scenario: Back into the previous round

- **WHEN** round 2 has just begun with Zoya Mitchell up and the turn before it, Aida Grassi's last turn of round 1, is
  taken back
- **THEN** the sub-title says "Round 1" and Aida Grassi is up

### Requirement: Scenario state survives a resume

`fight.state` SHALL keep a scenario fight's progress as its `scenario` object (round, preset refs, fled fighters, waves
arrived, the outcome, whether play went on after it, a tournament match's extra round), and `fight.settings` SHALL keep
its objectives and waves; `--resume` SHALL restore them without reading the scenario file. Every fighter in the state
SHALL be an id (fight-state, Fighter ids): `refs` maps each preset id to a fighter id, and `fled`, `started`, `seen`,
`aftermath` and `aftermath_cycle` hold fighter ids; `names` SHALL map each fighter id the state has seen to their name,
so an objective's text can name a fighter no longer in the scene. A scenario state still in `fight.settings`
(`scenario_state`, with `round`) SHALL be read into the state's `scenario` on load, one saved with names (a
`fight.settings` without `version`) translated to ids first.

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

#### Scenario: Taking back an arrival

- **WHEN** Guard dog 4 arrives at the start of round 4 of Dogs in the Alley, Zoya Mitchell plays the first turn of the
  round, and two turns are taken back
- **THEN** Guard dog 4 is not in the fight, the wave is not among those arrived, the round is 3, and the wave arrives
  again when round 4 begins
