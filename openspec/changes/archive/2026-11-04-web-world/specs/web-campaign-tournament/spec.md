## MODIFIED Requirements

### Requirement: The compatibility layer shrinks

The compatibility layer SHALL be gone: no fight presenter SHALL have `HOOKS`, `fights.fight` SHALL have no
`FIGHT_STATE`, `fight_hooks()` or `forward_hooks()`, and no `FightApp` class SHALL forward a name to its presenter
(`__getattr__`, `__setattr__`). A `FightApp`'s bindings SHALL run the presenter's actions, its dialogs SHALL be pushed
by the presenter through its context and drawn by the app's `screen_of()`, and every override of the fight's logic
SHALL be a presenter's (a match's `MatchFight`, a step's `StepFight`, a world's place `PlaceFight`).

#### Scenario: Every hook has an override

- **WHEN** a test collects every subclass of `FightApp` in `src/` and the methods each defines
- **THEN** none of them defines `record_step`, `action_keep_going`, `action_pause_auto`, `action_sides`, `finish` or
  `finish_scenario`, and `StepFight` and `PlaceFight` define `record_step`

#### Scenario: No compatibility layer left

- **WHEN** a test looks at `FightPresenter`, `MatchFight`, `StepFight`, `fights.fight` and every `FightApp` class
- **THEN** none has `HOOKS`, `FIGHT_STATE`, `fight_hooks` or `forward_hooks`, no `FightApp` class defines
  `__getattr__`, `__setattr__` or an `open_*` dialog method, `app.board` on a match's app raises `AttributeError`,
  and the app draws the presenter's sides screen with `SidesScreen`

#### Scenario: A place still records through its override

- **WHEN** a world's place fight (`PlaceApp`) reaches its outcome under the adapter
- **THEN** `PlaceFight.record_step()` is the one called, and the chronicle records the place with the people of the
  place
