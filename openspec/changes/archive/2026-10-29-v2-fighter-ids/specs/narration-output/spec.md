## ADDED Requirements

### Requirement: Fighters in the record by id

Every field of an outcome record that refers to a fighter SHALL hold the fighter's id (fight-state, Fighter ids),
never the name: `actor`, `target`, `released`, `kept_down_by`, each `contests` entry's `vs`, `moved.toward`,
`moved.away`, `moved.dragging`, `moved.ally`, `flanked_by`, `compelled.target`, and the `range` keys and `pinned_by` inside
`actor_state` and `target_state`. The record SHALL carry `names`: an object mapping the id of every fighter the record
mentions (the actor, the target, and anyone in those fields or a tag flag) to their name. The summary and the beat
SHALL say fighters by these names, so their words don't change. The prose flags (bleeding, hold damage, "is held in
a", "is kept down by", "absorbs part of it", drops, "is disarmed of", "has nowhere to go") SHALL stay sentences with
names.

#### Scenario: A jab between readable stems

- **WHEN** "Aida Grassi" (`aida_grassi.json`) jabs "Zoie Ross" (`zoie_ross.json`) and hits
- **THEN** the record has `actor` "aida_grassi", `target` "zoie_ross", `names` {"aida_grassi": "Aida Grassi",
  "zoie_ross": "Zoie Ross"}, and its summary starts with "Aida Grassi"

#### Scenario: Same words as before

- **WHEN** the same seeded action is resolved once with sheets whose stems equal their names and once with uuid-named
  copies of them
- **THEN** both summaries and both beats are identical

## MODIFIED Requirements

### Requirement: Outcome record of an action

The system SHALL return, for every resolved action, a record with at least: `actor` (id), `action` (id),
`action_name`, `description`, `narration`, `source`, `category`, `aimed` (the action deals damage, its own or the
held object's: a miss of it is said "misses"), `target` (id or null), `names` (`{id: name}`), `object` (for
improvised actions), `result` (`hit`, `crit`, `miss`, `auto` or `interrupted`, the last when a cell effect stopped
the actor before the action), `attack_roll`, `defense_roll`, `margin`, `damage`, `target_conditions`,
`actor_conditions`, `flags`, `actor_state`, `target_state` (when there is a target), `beat` and `summary`, plus
`interrupted` when a cell effect stopped a move of the actor's.

#### Scenario: A landed jab

- **WHEN** A jabs B and hits
- **THEN** the record has `result` "hit", the damage dealt, `target` B's id, and both states

#### Scenario: A jab that never came

- **WHEN** A trips over a chair on the move before a jab on B
- **THEN** the record has `result` "interrupted", `attack_roll` null, `damage` 0, `target` B's id and `interrupted`
  with the chair's cell

### Requirement: Skipped turns

The system SHALL return, for a turn skipped by someone who can't act, a record with `actor` (id), `names`, `action`
null, `skipped` true, `why` (`is down`, `is out cold`, `can't bring themselves to do what they're compelled to`, or
`does nothing`), `flags`, `actor_state` and a `summary`. Bleeding and condition timers still run on that turn.

#### Scenario: Down fighter

- **WHEN** a fighter at 0 HP has their turn skipped
- **THEN** the summary is "<name> is down." plus any flags from the timers ticking

### Requirement: Flags in words

The system SHALL turn `<id>:<tag>` flags into sentences, saying the fighter by the record's `names`: down ("goes
down"), dead ("is dead"), back_up ("is back on their feet, weakened"), wants_to_yield ("loses their nerve and wants
out"), unconscious ("passes out"), woke_up ("comes to, groggy"), released ("is pulled free of the hold"),
submission_locked ("is locked in a hold they can't escape"), shook_off ("shakes off the compulsion"), steadied
("steadies themselves and stays in the fight"), fled ("gets away and leaves the fight") and compelled ("is compelled
to use <what> against <target>"). The bleeding and hold-damage flags SHALL be reworded without numbers ("keeps
bleeding", "is hurt by the hold"), any other flag containing a number SHALL be left out, and `knockdown` SHALL be left
out (being on the ground is already said). A sentence SHALL NOT be repeated.

#### Scenario: Bleeding

- **WHEN** the flags include "B loses 2 HP to bleeding"
- **THEN** the summary says "B keeps bleeding"

#### Scenario: Out cold said once

- **WHEN** a blow knocks B unconscious
- **THEN** the summary says B is out cold once, not also "B passes out"

#### Scenario: A tag flag by id

- **WHEN** the flags include "zoie_ross:down" and `names` maps `zoie_ross` to "Zoie Ross"
- **THEN** the summary says "Zoie Ross goes down"

### Requirement: Engine facts for tools

The system SHALL report, when they apply: `submission_progress` (on a submission hit), `pass_out_check` and
`yield_check` (with roll, needed and result), `escape_penalty` (an escape attempt from a hold), `released`
(the ids freed by an interrupt), `compelled` (`{what, target, turns}`, `target` an id), `resist_check` (the victim's
resist roll at the end of their turn), `fled` (true), `range_mod` (a ranged weapon's to-hit modifier at this
distance), `contests` and `kept_down_by` (getting up in a clinch; ids), `healed` and `stamina_gained`. On the grid it
SHALL also report: `moved` (`from`, `to`, `toward` / `away` = the target's id, `dragging` (an id), plus `how`,
`place` and the row's `feature`, `ally` (an id) or `object`), `dragged` (`to`, plus `place`: the actor's end place), `landed`
and `landed_place` (a throw's landing cell and its place), `pushed` and `push_blocked` (cells moved and not covered),
`against` (the feature that stopped a push), `flanked_by` (an id) and `charged`. A place SHALL be `{rel, name, at}`:
`rel` one of `by`, `near`, `middle`, `across`, `open`, `name` the feature's legend name (null for `middle` and
`open`), `at` the feature instance's first cell in reading order (null likewise).

#### Scenario: Locked submission

- **WHEN** a choke's second hit lands
- **THEN** the record has `submission_progress` 2 and the flag `<id>:submission_locked`

#### Scenario: A landing's place

- **WHEN** on the warehouse a throw lands Dario on 16,14
- **THEN** the record has `landed` [16, 14] and `landed_place` {"rel": "by", "name": "a pillar", "at": [15, 15]}
