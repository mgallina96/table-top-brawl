## ADDED Requirements

### Requirement: Typed events

`resolve()` and `upkeep()` SHALL return an outcome whose `events` list holds one typed event per fact of the turn, in
the order the facts happened, each a frozen value of one of the types in `src/fights/engine/events.py` (`Skipped`,
`Moved`, `Interrupted`, `ThenBlocked`, `Charged`, `NowhereToGo`, `Attacked`, `StanceAbsorbed`, `Contested`,
`KeptDown`, `Flew`, `ObjectThrown`, `ObjectBroke`, `Disarmed`, `Dropped`, `Damaged`, `Cushioned`, `Healed`, `BackUp`,
`CaughtBreath`, `ConditionApplied`, `ConditionRemoved`, `Knockdown`, `Down`, `Died`, `PassedOut`, `WokeUp`, `Checked`,
`WantsToYield`, `SubmissionProgress`, `Locked`, `HoldSqueezed`, `Released`, `Compelled`, `ShookOff`, `Steadied`,
`CompulsionEnded`, `Fled`, `Pushed`, `Slid`, `Landed`, `Dragged`, `Fell`, `TerrainEffect`, `Note`). Events SHALL
reference fighters by id; the outcome SHALL carry `names`, the display name of every fighter its events or header
reference, as named when the turn was resolved. Every loss of HP SHALL be one `Damaged` event with its `cause`
(`hit`, `bleeding`, `hold`, `terrain`, `fall`). Emitting events SHALL NOT change which dice are drawn or in what order.

#### Scenario: A jab that downs

- **WHEN** A's jab hits B for 3 damage and takes B to 0 HP
- **THEN** the events include `Attacked` (result "hit"), then `Damaged` (who B's id, amount 3, cause "hit"), then
  `Down` (who B's id), and `names` maps both ids to "A" and "B"

#### Scenario: Bleeding on a skipped turn

- **WHEN** `upkeep()` runs for a downed B with two bleeding instances
- **THEN** the events are `Skipped` (why "is down") and `Damaged` (amount 2, cause "bleeding")

#### Scenario: Same dice

- **WHEN** the same seeded fight is played before and after this change
- **THEN** every roll and every state is the same

### Requirement: Events round-trip as JSON

Every event SHALL serialise to a JSON object with `"type"` (the event's class name) and its fields (tuples as lists,
`frm` written as `from`), and SHALL be rebuilt equal from it; an unknown `type` SHALL be refused with an error. The
whole outcome SHALL round-trip the same way.

#### Scenario: A down event

- **WHEN** `Down(who="9b2c4e1a-7f3d-4c8e-a1b2-3c4d5e6f7a8b")` is serialised
- **THEN** it reads `{"type": "Down", "who": "9b2c4e1a-7f3d-4c8e-a1b2-3c4d5e6f7a8b"}` and rebuilds equal

#### Scenario: Seeded fights

- **WHEN** every outcome of a seeded random fight is serialised and rebuilt
- **THEN** each rebuilt outcome equals the original

### Requirement: Every event type is told

Every event type SHALL have, in `narration.py`'s registry (`TELL`), its words for the beat, the record keys it fills,
its legacy flag (or none) and its summary notice (or none); prose SHALL be built from the events, the header and the
states only, never by parsing a string. A notice SHALL contain no digits and no "turn".

#### Scenario: A type without its words

- **WHEN** an `Event` subclass is added without an entry in `TELL`
- **THEN** `tests/test_events.py` fails naming it

#### Scenario: Forced and warned

- **WHEN** `act --force` adds `Note(kind="forced", text="forced: wrong range (apart; needs striking/clinch)")`
- **THEN** `flags` ends with "forced: wrong range (apart; needs striking/clinch)" and neither the summary nor the beat contains it

## MODIFIED Requirements

### Requirement: Outcome record of an action

The system SHALL return, for every resolved action, a record with at least: `actor`, `action` (id),
`action_name`, `description`, `narration`, `source`, `category`, `aimed` (the action deals damage, its own or the
held object's: a miss of it is said "misses"), `target` (name or null), `object` (for
improvised actions), `result` (`hit`, `crit`, `miss`, `auto` or `interrupted`, the last when a cell effect stopped
the actor before the action), `attack_roll`, `defense_roll`, `margin`, `damage`, `target_conditions`,
`actor_conditions`, `flags`, `actor_state`, `target_state` (when there is a target), `beat` and `summary`, plus
`interrupted` when a cell effect stopped a move of the actor's. The record SHALL be built by `narration.record()` from
the outcome (its header, its states and its events) and SHALL also carry `events` (each event's JSON) and `names`.

#### Scenario: A landed jab

- **WHEN** A jabs B and hits
- **THEN** the record has `result` "hit", the damage dealt, `target` "B", and both states

#### Scenario: A jab that never came

- **WHEN** A trips over a chair on the move before a jab on B
- **THEN** the record has `result` "interrupted", `attack_roll` null, `damage` 0, `target` "B" and `interrupted` with
  the chair's cell

#### Scenario: The facts beside the events

- **WHEN** A jabs B and hits for 3
- **THEN** the record's `damage` is 3 and its `events` include `{"type": "Damaged", "who": <B's id>, "amount": 3,
  "cause": "hit", ...}`

### Requirement: Skipped turns

The system SHALL return, for a turn skipped by someone who can't act, a record with `actor`, `action` null,
`skipped` true, `why` (`is down`, `is out cold`, `can't bring themselves to do what they're compelled to`, or
`does nothing`), `flags`, `actor_state` and a `summary`. Bleeding and condition timers still run on that turn. The
outcome's first event SHALL be `Skipped` with the same `why`.

#### Scenario: Down fighter

- **WHEN** a fighter at 0 HP has their turn skipped
- **THEN** the summary is "<name> is down." plus any flags from the timers ticking

### Requirement: Flags in words

The system SHALL turn `<name>:<tag>` flags into sentences: down ("goes down"), dead ("is dead"), back_up ("is back
on their feet, weakened"), wants_to_yield ("loses their nerve and wants out"), unconscious ("passes out"),
woke_up ("comes to, groggy"), released ("is pulled free of the hold"), submission_locked ("is locked in a hold
they can't escape"), shook_off ("shakes off the compulsion"), steadied ("steadies themselves and stays in the
fight"), fled ("gets away and leaves the fight") and compelled ("is compelled to use <what> against <target>").
The bleeding and hold-damage flags SHALL be reworded without numbers ("keeps bleeding", "is hurt by the hold"),
any other flag containing a number SHALL be left out, and `knockdown` SHALL be left out (being on the ground is
already said). A sentence SHALL NOT be repeated. The flags SHALL be derived from the events (`narration.flags()`:
each event's legacy flag, in event order, names resolved through `names`), and each sentence SHALL come from its
event's notice template (`Down`, `Died`, `BackUp`, `WantsToYield`, `PassedOut`, `WokeUp`, `Released`, `Locked`,
`ShookOff`, `Steadied`, `Fled`, `Compelled`, `Damaged` with cause `bleeding` or `hold`, and the plain notices of
`Dropped`, `NowhereToGo`, `CaughtBreath`, `StanceAbsorbed`, `ObjectThrown`, `ObjectBroke`, `Disarmed`,
`HoldSqueezed`, `CompulsionEnded`, `KeptDown`), not from the flag's text.

#### Scenario: Bleeding

- **WHEN** the flags include "B loses 2 HP to bleeding"
- **THEN** the summary says "B keeps bleeding"

#### Scenario: Out cold said once

- **WHEN** a blow knocks B unconscious
- **THEN** the summary says B is out cold once, not also "B passes out"

#### Scenario: The same strings as before

- **WHEN** a seeded fight's flags are compared with the golden snapshot recorded before this change
- **THEN** every turn's `flags` list is identical, in the same order

### Requirement: Engine facts for tools

The system SHALL report, when they apply: `submission_progress` (on a submission hit), `pass_out_check` and
`yield_check` (with roll, needed and result), `escape_penalty` (an escape attempt from a hold), `released`
(names freed by an interrupt), `compelled` (`{what, target, turns}`), `resist_check` (the victim's resist roll at
the end of their turn), `fled` (true), `range_mod` (a ranged weapon's to-hit modifier at this distance),
`contests` and `kept_down_by` (getting up in a clinch), `healed` and `stamina_gained`. On the grid it SHALL also
report: `moved` (`from`, `to`, `toward` / `away` = the target's name, `dragging`, plus `how`, `place` and the row's
`feature`, `ally` or `object`), `dragged` (`to`, plus `place`: the actor's end place), `landed` and `landed_place`
(a throw's landing cell and its place), `pushed` and `push_blocked` (cells moved and not covered), `against` (the
feature that stopped a push), `flanked_by` and `charged`. A place SHALL be `{rel, name, at}`: `rel` one of `by`,
`near`, `middle`, `across`, `open`, `name` the feature's legend name (null for `middle` and `open`), `at` the
feature instance's first cell in reading order (null likewise). Each of these keys SHALL be derived from the event
that carries the fact (`SubmissionProgress`, `Checked`, `Attacked`, `Released`, `Compelled`, `Fled`, `Contested`,
`KeptDown`, `Healed`, `CaughtBreath`, `Moved`, `Dragged`, `Landed`, `Pushed`, `Charged`), with the same name and shape.

#### Scenario: Locked submission

- **WHEN** a choke's second hit lands
- **THEN** the record has `submission_progress` 2 and the flag `<name>:submission_locked`

#### Scenario: A landing's place

- **WHEN** on the warehouse a throw lands Dario on 16,14
- **THEN** the record has `landed` [16, 14] and `landed_place` {"rel": "by", "name": "a pillar", "at": [15, 15]}

#### Scenario: From the event

- **WHEN** a choke's second hit lands on Dario
- **THEN** the outcome's events include `SubmissionProgress` (progress 2) and `Locked` (who Dario's id), and the record's
  `submission_progress` 2 comes from the first

### Requirement: The summary reads only the outcome

`summary(e)` SHALL be a pure function of the outcome record: every map fact it says SHALL be recorded in the record
by `resolve()` (with the grid and the sheets at resolve time), so the same record always gives the same summary.
`upkeep()` SHALL record no movement facts (nobody moves on a skipped turn). `summary()`, `beat()` and
`narration_line()` SHALL read only the outcome's header, states, `names` and events, and `resolve()` SHALL NOT build
them: callers that show prose ask for it.

#### Scenario: Rebuilt later

- **WHEN** a record of Marco making for the loading door is summarised again after everyone has moved
- **THEN** the summary is the same as when the turn was played

#### Scenario: Rebuilt from JSON

- **WHEN** an outcome is serialised, rebuilt with `outcome_from_json()` and summarised
- **THEN** the summary equals the original outcome's

#### Scenario: Playouts pay no prose

- **WHEN** the AI's lookahead resolves its playout turns
- **THEN** `summary()` and `beat()` are never called

### Requirement: Beat for debugging

The system SHALL give each resolved action a `beat`: one factual sentence with the numbers ("A tries: jab on B;
it works; 3 damage."), listing every flag (the known ones in words, the rest as they are) except
`knockdown`. Each flag's words SHALL come from its event's beat template; a `Note` SHALL not be in the beat.

#### Scenario: Beat keeps numbers

- **WHEN** an action deals 3 damage
- **THEN** its beat contains "3 damage" while its summary does not

#### Scenario: Unchanged beats

- **WHEN** a seeded fight's beats are compared with the golden snapshot recorded before this change
- **THEN** every beat is identical
