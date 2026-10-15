# narration-output Specification

## Purpose

Every resolved action and every skipped turn produces one outcome record. It carries a plain-language `summary`
for a narrator who knows nothing about the engine, the engine's facts (rolls, damage, conditions, flags,
states) for tools, and a factual one-line `beat` for debugging. The fight screen logs the summary, and the CLI
prints the whole record as JSON.
## Requirements
### Requirement: Outcome record of an action

The system SHALL return, for every resolved action, a record with at least: `actor`, `action` (id),
`action_name`, `description`, `narration`, `source`, `category`, `target` (name or null), `object` (for
improvised actions), `result` (`hit`, `crit`, `miss` or `auto`), `attack_roll`, `defense_roll`, `margin`,
`damage`, `target_conditions`, `actor_conditions`, `flags`, `actor_state`, `target_state` (when there is a
target), `beat` and `summary`.

#### Scenario: A landed jab

- **WHEN** A jabs B and hits
- **THEN** the record has `result` "hit", the damage dealt, `target` "B", and both states

### Requirement: Skipped turns

The system SHALL return, for a turn skipped by someone who can't act, a record with `actor`, `action` null,
`skipped` true, `why` (`is down`, `is out cold`, `can't bring themselves to do what they're compelled to`, or
`does nothing`), `flags`, `actor_state` and a `summary`. Bleeding and condition timers still run on that turn.

#### Scenario: Down fighter

- **WHEN** a fighter at 0 HP has their turn skipped
- **THEN** the summary is "<name> is down." plus any flags from the timers ticking

### Requirement: States in bands

The system SHALL describe each side's state with raw numbers (hp, max_hp, stamina, max_stamina, knockdowns,
bleeding stacks, conditions, holding, range, pinned_by, dead) and with bands a narrator can use: `hp_band` is
`dead`, `down` (HP 0 or less), `fresh` (above 75% of max), `hurt` (above 45%), `badly hurt` (above 20%) or
`barely standing`; `stamina_band` is `fresh` (above 60%), `tiring` (above 25%) or `exhausted`.

#### Scenario: Badly hurt

- **WHEN** a fighter has 6 of 20 HP
- **THEN** their `hp_band` is `badly hurt`

### Requirement: Summary for a narrator

The system SHALL build the summary as a few plain sentences, each starting with a capital and ending the whole
with a period: who used what on whom (the action name, followed by its `narration`, else its `description`, in
parentheses, and the object if one was used), whether it worked, how hard it landed, and what changed. The
preposition SHALL be "facing" for movement, "on" for recovery and "against" otherwise. A self action that just
happens (`auto`, no target) SHALL be said through its effects only.

#### Scenario: A narrated strike

- **WHEN** Cyclops lands `squeeze` (narration "squeezes her") on Luz for 9 of her 32 HP
- **THEN** the summary starts "Cyclops: squeeze (squeezes her) against Luz Avalos: a heavy hit"

#### Scenario: A miss

- **WHEN** an action misses
- **THEN** the head sentence ends with ", but it fails"

### Requirement: No numbers and no turns

The summary SHALL NOT contain digits or the word "turn" once the fighters' names, the action's name and its
description are removed. Damage SHALL be a severity word by share of the target's max HP: under 10% "a glancing
blow", under 20% "a solid hit", under 35% "a heavy hit", otherwise "a brutal hit", with ", perfectly placed" on a
crit. A hit without damage SHALL say "it works" (or "it works perfectly" on a crit).

#### Scenario: Severity

- **WHEN** a hit deals 3 damage to a target with 32 max HP
- **THEN** the summary says "a glancing blow"

#### Scenario: Checked on every simulated turn

- **WHEN** the random-fight simulation plays any turn
- **THEN** its summary passes the no-digits, no-"turn" check

### Requirement: Flags in words

The system SHALL turn `<name>:<tag>` flags into sentences: down ("goes down"), dead ("is dead"), back_up ("is back
on their feet, weakened"), wants_to_yield ("loses their nerve and wants out"), unconscious ("passes out"),
woke_up ("comes to, groggy"), released ("is pulled free of the hold"), submission_locked ("is locked in a hold
they can't escape"), shook_off ("shakes off the compulsion"), steadied ("steadies themselves and stays in the
fight"), fled ("gets away and leaves the fight") and compelled ("is compelled to use <what> against <target>").
The bleeding and hold-damage flags SHALL be reworded without numbers ("keeps bleeding", "is hurt by the hold"),
any other flag containing a number SHALL be left out, and `knockdown` SHALL be left out (being on the ground is
already said). A sentence SHALL NOT be repeated.

#### Scenario: Bleeding

- **WHEN** the flags include "B loses 2 HP to bleeding"
- **THEN** the summary says "B keeps bleeding"

#### Scenario: Out cold said once

- **WHEN** a blow knocks B unconscious
- **THEN** the summary says B is out cold once, not also "B passes out"

### Requirement: What is not worth saying

The summary SHALL say nothing about conditions on someone who ended the action dead, only `pinned` and
`bleeding` about someone who went down, and no distance sentence when either side died. For grapple and movement
actions otherwise it SHALL end with the distance ("they are apart", "they are within arm's reach", "they are
locked together"). It SHALL add "<target> looks <hp_band>" unless the target is fresh, down or dead, and
"<actor> is exhausted" when the actor's stamina band is exhausted and they are still up.

#### Scenario: Killed in a clinch

- **WHEN** a squeeze kills its target
- **THEN** the summary doesn't say "they are locked together"

### Requirement: Engine facts for tools

The system SHALL report, when they apply: `submission_progress` (on a submission hit), `pass_out_check` and
`yield_check` (with roll, needed and result), `escape_penalty` (an escape attempt from a hold), `released`
(names freed by an interrupt), `compelled` (`{what, target, turns}`), `resist_check` (the victim's resist roll at
the end of their turn), `fled` (true), `range_mod` (a ranged weapon's to-hit modifier at this distance),
`contests` and `kept_down_by` (getting up in a clinch), `healed` and `stamina_gained`.

#### Scenario: Locked submission

- **WHEN** a choke's second hit lands
- **THEN** the record has `submission_progress` 2 and the flag `<name>:submission_locked`

### Requirement: Beat for debugging

The system SHALL give each resolved action a `beat`: one factual sentence with the numbers ("A tries: jab on B;
it works; 3 damage."), listing every flag (the known ones in words, the rest as they are) except
`knockdown`.

#### Scenario: Beat keeps numbers

- **WHEN** an action deals 3 damage
- **THEN** its beat contains "3 damage" while its summary does not

### Requirement: The move is told

When a turn moved the actor, the summary SHALL open with one sentence about it, before the action: "<actor> closes in
on <target>." when the move ended next to the target and started farther away, "<actor> backs away from <target>."
when it ended farther from the target than it started, otherwise "<actor> moves.". It SHALL contain no coordinates
and no digits. The outcome SHALL report `moved` with the start and end cells.

#### Scenario: Closing in

- **WHEN** A moves from 3 cells away to the cell next to B and jabs
- **THEN** the summary starts with "Marco closes in on Dario."

#### Scenario: Standing still

- **WHEN** A doesn't move
- **THEN** the summary has no movement sentence

