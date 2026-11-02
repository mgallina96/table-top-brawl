## ADDED Requirements

### Requirement: Mending wounds

A `mend` step SHALL take its `wounds` (at least 1, default 1) off a living target's knockdowns, never below 0, and
SHALL remove `wounded` when no knockdown is left. It SHALL take an optional `check` (`{stat, dc}`): the actor rolls
the roll `mend_check` (d10 + the stat) and, below the `dc`, nothing is mended and a `Checked` event reports the miss. A
target mended since their last full sleep SHALL not be mended again ("already patched up today"): a mend that takes at
least one knockdown off SHALL set the status key `mended`, which a full sleep (`world-rest`) clears and which a fight
keeps. A target with no knockdown SHALL make the step refuse ("no wounds to tend"). A `Mended` event SHALL report who
was mended, how many wounds and how many are left. On a dead target nothing SHALL happen.

#### Scenario: One wound tended

- **WHEN** B has two knockdowns and `wounded`, and A plays an action with `{"step": "mend"}` on B
- **THEN** B has one knockdown, is still wounded, has `mended`, and the outcome has `Mended` with `left` 1

#### Scenario: The last wound

- **WHEN** B has one knockdown and `wounded`, and is mended for one wound
- **THEN** B has no knockdown and is no longer wounded

#### Scenario: Not twice a day

- **WHEN** B was mended and hasn't slept since
- **THEN** another action with a `mend` step on B is refused with "already patched up today"

#### Scenario: A clumsy hand

- **WHEN** A plays a mend with `"check": {"stat": "WIT", "dc": 9}` on B with two knockdowns, with `{"mend_check": 3}`
  and WIT 4
- **THEN** B still has two knockdowns, has no `mended`, and the outcome has `Checked` (missed) and no `Mended`

#### Scenario: Nothing to tend

- **WHEN** B has no knockdown
- **THEN** an action with a `mend` step on B is refused with "no wounds to tend"

### Requirement: Action charges

An action SHALL accept `charges` (at least 1): how many times a fighter can play it between two recharges. Playing it
SHALL spend one charge whatever its result, counted in the fighter's status key `charges_used` (`{action id: n}`); an
action with none left SHALL be refused ("no charges left until a sleep"). Charges SHALL come back in full (the key
cleared) when a fight starts on a fresh sheet, after a full sleep in a world (`world-rest`), between two steps of a
campaign and between two rounds of a tournament; within one fight they never come back. The action list SHALL show
the charges left beside an action that has them ("1/2"). An action without `charges` SHALL play as today.

#### Scenario: Twice a day

- **WHEN** Aria Calder's `field_dressing` has `"charges": 2` and she plays it twice in a fight
- **THEN** a third `field_dressing` is refused with "no charges left until a sleep", and the action list shows "0/2"

#### Scenario: Spent on a miss

- **WHEN** an action with `"charges": 1` and a roll misses
- **THEN** its charge is spent all the same

#### Scenario: A new fight

- **WHEN** a fighter spent every charge of an action in one fight and a new fight starts on their sheet
- **THEN** the action has all its charges

#### Scenario: Between campaign steps

- **WHEN** a campaign's party fighter spent a charge in the first step
- **THEN** they start the next step with all their charges
