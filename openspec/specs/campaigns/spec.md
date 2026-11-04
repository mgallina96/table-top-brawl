# campaigns Specification

## Purpose
TBD - created by archiving change scenario-campaigns. Update Purpose after archive.
## Requirements
### Requirement: Campaign files

The system SHALL read campaigns from `data/campaigns/*.json` (`--campaigns DIR`; `_`-prefixed keys are notes): a
`name`, an optional `briefing`, a `party` (`size` from 1 to 6, an optional `roster` of entries each a `sheet` or a
`creature`), a `start` step id, `steps` and `endings`. A step SHALL have an `id` (snake_case), a `scenario` (resolved
like `--scenario`), an optional `side` (the party's side in it; default the side of the scenario's first slot), an
optional `briefing`, `win_text` and `lose_text`, optional `sets` (`{flag, when}`), optional `joins` (`{sheet | creature,
when}`) and `next`, an ordered list of `{result?, flags?, not_flags?, go}`. An ending SHALL have an `id`, a `result`
(`win` or `lose`) and a `text`. Step and ending ids SHALL be unique together, and `go` and `start` SHALL name one of
them. A campaign SHALL be found by its file, its file name or its name.

#### Scenario: A straight line

- **WHEN** a campaign's two steps each have `"next": [{"go": "<the next id>"}]` and the last goes to an ending
- **THEN** it loads, and its steps play in that order whatever their results

#### Scenario: An unknown step

- **WHEN** a step's `next` has `{"go": "roof"}` and there is no step or ending `roof`
- **THEN** loading it fails with "steps: alley: next goes to unknown step 'roof'"

### Requirement: Campaign checks

`balance.campaign_errors()` SHALL report, and the loader and the editor SHALL refuse a campaign with: a step whose
scenario doesn't resolve or has lint errors; a scenario with no slot on the party's side, or with a slot on another
side; a `sets` rule naming a preset id the scenario doesn't have; a step with no `next` option that matches a win
without flags, or none that matches a loss without flags; a roster smaller than `party.size`; a `joins` or roster entry
that doesn't resolve. It SHALL warn for a step or an ending nothing goes to and for a flag that is tested but never
set.

#### Scenario: No way on after a loss

- **WHEN** a step's only `next` option is `{"result": "win", "go": "warehouse"}`
- **THEN** the lint has the error "steps: alley: nothing to go to after a loss"

#### Scenario: A flag nobody sets

- **WHEN** an option tests `"flags": ["boss_spared"]` and no step sets `boss_spared`
- **THEN** the lint warns "flag 'boss_spared' is tested but never set"

#### Scenario: A preset the scenario doesn't have

- **WHEN** a step's `sets` has `{"flag": "spared", "when": {"alive": "boss"}}` and its scenario has no preset `boss`
- **THEN** the lint has the error "steps: alley: unknown preset 'boss'"

### Requirement: The party

A new campaign SHALL ask for its starting party: exactly `party.size` fighters, from the `roster` when there is one,
else from the fighters folder's sheets and the common creatures (a sheet at most once, creatures any number of times,
numbered "Thug", "Thug 2"). Before each step the player SHALL fill the scenario's slots on the party's side from the
living party, in party order by default, nobody twice; a party smaller than those slots SHALL leave the last ones
empty. After a step, its `joins` whose `when` holds (`win`, the default, `lose`, `always`, or `{flag}` set) SHALL join
the party at its end, with their starting status, played by the player.

#### Scenario: Picking the crew

- **WHEN** a campaign has `"party": {"size": 2}` and the player picks Aida Grassi and a thug
- **THEN** the party is Aida Grassi and Thug, and the first step's two party slots hold them in that order

#### Scenario: An ally joins

- **WHEN** a step with `"joins": [{"sheet": "fighters/<Zoie Ross>.json"}]` is won
- **THEN** Zoie Ross is in the party for the next step, at full HP

#### Scenario: More fighters than slots

- **WHEN** the party has three living fighters and the next scenario has two party slots
- **THEN** the slot screen offers the three, and the one not picked sits the step out with their status unchanged

### Requirement: What the party carries

After each step every party fighter alive SHALL carry into the next: half their max HP back on top of what they ended
with (at least 1, at most the max), their knockdowns healed by one (`wounded` kept while any is left), full stamina,
no conditions and no position, and the object they hold and their pack as the step ended (consumables with the uses
they have left). A fighter dead at the end of a step SHALL be out of the campaign for good. A fighter who fled SHALL
carry on. When no party fighter is left alive, the campaign SHALL end at the ending `party_lost` (a loss, "No one is
left to go on.").

#### Scenario: Hurt and loaded

- **WHEN** Aida Grassi (max HP 28) ends a step at 6 HP, with one knockdown, holding a kitchen knife and a bandage with 1
  use in her pack
- **THEN** she starts the next step at 20 HP, with no knockdown, holding the kitchen knife and the bandage with 1 use

#### Scenario: Gone for good

- **WHEN** the thug dies in the first step
- **THEN** he is struck through on the campaign screen and never offered for a slot again

#### Scenario: Nobody left

- **WHEN** the last living party fighter dies in a step
- **THEN** the campaign ends at `party_lost`, whatever the step's `next` says

### Requirement: Flags and branching

At a step's outcome the system SHALL set every flag of its `sets` whose `when` holds: `win` or `lose` (the step's
result for the party: the outcome's side winning, or another side losing a `protect`, is a win; anything else a loss),
`always`, or `{alive | dead | fled: preset id}` (the preset's fighter at the outcome: fled when it fled, dead when its
status is dead, else alive). Flags SHALL only accumulate. The next step SHALL be the `go` of the first `next` option
whose `result` (absent: either) is the step's result, every flag of whose `flags` is set and none of whose `not_flags`
is; a `go` to an ending SHALL end the campaign with that ending's result and text.

#### Scenario: Sparing the boss

- **WHEN** the alley is won with its preset `boss` down but alive, and its `next` is `[{"result": "win", "flags":
  ["boss_spared"], "go": "rooftop"}, {"result": "win", "go": "warehouse"}, {"go": "captured"}]` with `sets` `[{"flag":
  "boss_spared", "when": {"alive": "boss"}}]`
- **THEN** `boss_spared` is set and the next step is `rooftop`

#### Scenario: The boss died

- **WHEN** the same step is won and the boss is dead
- **THEN** `boss_spared` is not set and the next step is `warehouse`

#### Scenario: A loss

- **WHEN** the same step is lost
- **THEN** the campaign ends at the ending `captured` with its text

### Requirement: Campaign state and resume

A campaign SHALL be played in a folder of the logs folder (`<date>_<time>_campaign`) holding `campaign.json` (its
version, the campaign as loaded, the party in order, the fighters, their statuses between steps, who the AI controls,
the dead, the flags, the history of steps played with their result and text, the step in progress and its fight
folder, the next step, and the ending once over), written atomically after every change, beside one fight folder per
step played. `uv run fight --resume <folder>` SHALL go back to the campaign screen, or reopen the step in progress with
its fight as saved. A step's fight SHALL end at its outcome (no `K`), and a step whose fight is quit before its outcome
SHALL stay the step in progress.

#### Scenario: Quit mid-step

- **WHEN** the player quits during the second step's fight in round 3 and resumes the campaign's folder
- **THEN** the second step's fight reopens at round 3, and after its outcome the campaign screen shows both steps in
  the history

#### Scenario: After the ending

- **WHEN** a campaign that reached an ending is resumed
- **THEN** the campaign screen shows the ending's text and result, and nothing can be played

### Requirement: The campaign screen

`uv run fight --campaign NAME|PATH` SHALL start a campaign: the party screen, then the campaign screen. The campaign
screen SHALL show the campaign's name, the story so far (each step played with its scenario, result and text), the
party (each fighter's HP of max, wounds, held object and pack; the dead struck through; who the AI plays) and the next
step's briefing; Enter SHALL play the next step, `a` SHALL toggle the highlighted fighter's AI, and ctrl+q SHALL quit
with the state saved. A step's fight SHALL be the fight screen on its scenario with the sides set by the step.

#### Scenario: The first look

- **WHEN** a campaign is started and its party picked
- **THEN** the campaign screen shows no steps played, the party at full HP, and the first step's briefing

#### Scenario: Back from a step

- **WHEN** the first step is won
- **THEN** the campaign screen shows it in the story with its `win_text`, the party as carried, and the next step's
  briefing

### Requirement: Deadlines in a campaign file

A campaign step SHALL accept an optional `deadline` (whole days, at least 1), and a `next` option SHALL accept
`"result": "late"`. Played standalone, a campaign SHALL ignore both: a `late` option never matches. The campaign lint
SHALL warn about a step with a `deadline` and no `late` option ("steps: park: late goes to the built-in too_late") and
about a `late` option on a step with no `deadline` ("steps: park: a late option without a deadline is never taken").

#### Scenario: Standalone as before

- **WHEN** the Night Shift campaign, whose `park` step has `"deadline": 2` and a `late` option, is played with
  `--campaign`
- **THEN** it plays as before, and the `late` option is never taken

#### Scenario: A deadline with nowhere to go

- **WHEN** a step has `"deadline": 1` and no `late` option
- **THEN** the campaign lint warns "steps: park: late goes to the built-in too_late"

### Requirement: The party picker, the campaign screen and a step run on presenters, as before

The party picker, the campaign screen and a campaign's step SHALL run on presenters (`Party`, `Campaign`,
`StepFight`) through the Textual adapter, with every key, message, sub-title, file written and result of the campaign
and fight-screen requirements unchanged: the party picker's `space`, `minus`, Enter, Esc and its panel keys `f` and
`p`; the campaign screen's Enter (the slot screen for the living party), `a`, its panel keys `s`, `p` and `n`, ctrl+q
and `?`; a step's outcome recorded at once, a stalled party's loss, `K` refused, undo refused once recorded, Enter
back to the campaign, and control saved at once with the party's sides locked. `PartyApp`, `CampaignApp` and
`StepApp` SHALL keep their constructors, `run()`, `ready` and the attributes other modules and the tests read, and
`StepApp` SHALL stay the base the world's place and peaceful place build on. The manual's `campaign-screen`
screenshot, shot again, SHALL be the same as before the change, its generated ids aside.

#### Scenario: The party must be full

- **WHEN** Fixture Night's party picker (party size 2) is in the harness, Aida Grassi is added with `space` and Enter
  is pressed
- **THEN** the message line says "pick 1 more for the party (space adds the highlighted one)" and the picker is still
  shown

#### Scenario: A sheet once, a creature twice

- **WHEN** on that picker Aida Grassi is added twice
- **THEN** the message line says "Aida Grassi is in the party already" and the party reads "1 of 2"; adding Wolf twice
  instead gives the party Wolf and Wolf 2

#### Scenario: Back from a step, as before

- **WHEN** Fixture Night's first step (Dogs in the Alley) is won in the harness and Enter is pressed after its outcome
- **THEN** the campaign screen shows "1. Dogs in the Alley  won" in the story with its `win_text`, Zoie Ross in the
  party, and "Next: Wolves in the Park"

#### Scenario: The campaign's picture

- **WHEN** `docs/manual/screenshots.py --only campaign-screen` runs after the change
- **THEN** the SVG equals the committed one once its generated ids are normalised

