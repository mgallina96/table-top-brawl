## MODIFIED Requirements

### Requirement: The fight's screens run on presenters, as before

The fight's screens SHALL run on presenters through the Textual adapter (the fight screen, its dialogs: the map
picker, placement, the roster dialog, the sides screen, the add-object screen, the target list, the scene tags and the
keys screen; the scenario picker and the slot screen), with every key, message, toast, log line, file written and result of the fight-screen
requirements unchanged. `FightApp` and `ScenarioApp` SHALL keep their constructors, `run()` and `ready`; the fight's
state SHALL be read and written on the presenter a `FightApp` draws (`app.fight`), never forwarded from the app, and
`FightApp` SHALL open the fight's dialogs as the web host does, through the presenter's context. A tournament's match and a campaign's step SHALL be presenters of their own
(`MatchFight` and `StepFight`, built on the fight's presenter) run by `MatchApp` and `StepApp`; the apps the world
builds on `StepApp` (a world's place and peaceful place) SHALL keep their keys and behaviour, their overrides being
their own presenters' (`PlaceFight`, `PeaceFight`). The sides screen SHALL take the sides it locks and what a changed AI tick reports to as
arguments. The manual's fight screenshots (`scenario-picker`, `slot-screen`, `map-picker`, `placement`, `fight`,
`move-preview`, `then-preview`, `ai-suggestion`, `big-map`, `overview`, `levels`, `threat-overlay`, `keys`), shot
again, SHALL be the same as before the change, their generated ids aside.

#### Scenario: A jab as before

- **WHEN** the fight of A and B (A first) runs under the adapter, `jab` is highlighted with B the target, and `x` is
  pressed with the dice scripted `{"attack": 9, "defense": 5, "damage": 1}`
- **THEN** the log holds the jab's lines as before, B is up, and the fight's state and log files are what `FightApp`
  wrote before the change

#### Scenario: The fight's pictures

- **WHEN** `docs/manual/screenshots.py --only scenario-picker slot-screen map-picker placement fight move-preview
  then-preview ai-suggestion big-map overview levels threat-overlay keys` runs after the change
- **THEN** every SVG equals the committed one once their generated ids are normalised

#### Scenario: A tournament match's undo is still refused

- **WHEN** a match of the Back Alley Cup whose winner is recorded is open in its match app and `u` is pressed
- **THEN** the turn isn't taken back and a warning says "The match is recorded: it can't be taken back", as before

#### Scenario: The slot screen from a campaign

- **WHEN** a campaign's step opens the slot screen for its living party
- **THEN** it is the slot presenter pushed by the campaign's presenter, with the party's sheets offered, and Enter with
  every slot filled gives the campaign the scenario and the sheets as before

#### Scenario: A match is its own presenter

- **WHEN** a match of the Back Alley Cup is opened in its match app
- **THEN** the app's presenter is a `MatchFight`, and `MatchApp` defines no method of `FightLogic`'s or
  `FightPresenter`'s but Textual's own (`action_keys`, `check_action`)
