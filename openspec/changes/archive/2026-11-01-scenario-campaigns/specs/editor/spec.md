## ADDED Requirements

### Requirement: Campaigns in the editor

The editor SHALL list the campaigns of `--campaigns DIR` (default `data/campaigns/`) in a Campaigns section and SHALL
edit one in a form: its name, briefing, party size and roster (entries added from the fighters folder and the common
creatures, removed and reordered), its start step, its steps as an ordered list (each with its id, a scenario picked
from the scenarios folder, side, briefing, win and lose texts, `sets` rows of a flag and a `when`, `joins` rows and
`next` rows of a result, flags, not_flags and a `go` chosen among the steps and endings) and its endings (id, result,
text). Saving SHALL run the campaign lint, whose errors block the save, and show its warnings. New, Copy and Delete
SHALL work on campaigns as on the other records.

#### Scenario: Branching on a flag

- **WHEN** the author adds to a step a `sets` row `boss_spared` when `alive: boss` and a first `next` row of result win,
  flags `boss_spared`, go `rooftop`, and saves
- **THEN** the file's step has `"sets": [{"flag": "boss_spared", "when": {"alive": "boss"}}]` and `next` starts with
  `{"result": "win", "flags": ["boss_spared"], "go": "rooftop"}`

#### Scenario: A dead end refused

- **WHEN** the author removes a step's only option for a loss and saves
- **THEN** the save is refused with "steps: alley: nothing to go to after a loss"
