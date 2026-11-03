## ADDED Requirements

### Requirement: The fight's screens run on presenters, as before

The fight's screens SHALL run on presenters, as before.
The fight screen, its dialogs (the map picker, placement, the roster dialog, the sides screen, the add-object screen,
the target list, the scene tags and the keys screen), the scenario picker and the slot screen SHALL run on presenters
through the Textual adapter, with every key, message, toast, log line, file written and result of the fight-screen
requirements unchanged. `FightApp` and `ScenarioApp` SHALL keep their constructors, `run()`, `ready` and the
attributes other modules read. The apps built on `FightApp` (a tournament's match, a campaign's step, a world's place
and peaceful place) SHALL keep their keys and behaviour, their overrides called by the fight's presenter. The manual's
fight screenshots (`scenario-picker`, `slot-screen`, `map-picker`, `placement`, `fight`, `move-preview`,
`then-preview`, `ai-suggestion`, `big-map`, `overview`, `levels`, `threat-overlay`, `keys`), shot again, SHALL be the
same as before the change, their generated ids aside.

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
- **THEN** it is the slot presenter pushed by the campaign app, with the party's sheets offered, and Enter with every
  slot filled gives the campaign app the scenario and the sheets as before
