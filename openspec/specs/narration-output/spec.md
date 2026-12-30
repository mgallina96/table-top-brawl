# narration-output Specification

## Purpose

Every resolved action and every skipped turn produces one outcome record. It carries a plain-language `summary`
for a narrator who knows nothing about the engine, the engine's facts (rolls, damage, conditions, flags,
states) for tools, and a factual one-line `beat` for debugging. The fight screen logs the summary, and the CLI
prints the whole record as JSON.
## Requirements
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

### Requirement: States in bands

The system SHALL describe each side's state with raw numbers (hp, max_hp, stamina, max_stamina, knockdowns,
bleeding stacks, conditions, holding, range, pinned_by, dead) and with bands a narrator can use: `hp_band` is
`dead`, `down` (HP 0 or less), `fresh` (above 75% of max), `hurt` (above 45%), `badly hurt` (above 20%) or
`barely standing`; `stamina_band` is `fresh` (above 60%), `tiring` (above 25%) or `exhausted`. `range` and
`pinned_by` SHALL be derived from the fight state when the record is made: `range` maps each other fighter within
reach to `striking` or `clinch` (a fighter left out is apart), `pinned_by` is the holder of the pin on them or null,
and `conditions` includes `pinned` while a pin holds them.

#### Scenario: Badly hurt

- **WHEN** a fighter has 6 of 20 HP
- **THEN** their `hp_band` is `badly hurt`

#### Scenario: Locked together

- **WHEN** A lands `grab` on B, and C stands four cells from both
- **THEN** the target state's `range` has A as clinch and no entry for C, and the summary says "they are locked
  together"

### Requirement: Where a blow is aimed

An opponent action with `hit_spot` SHALL take a `spot` with its command: where on the body it is aimed, in words. The
summary SHALL say it after the action and its object (" aimed at the jaw"), on a hit and on a miss, once for an action of
several hits. It SHALL be kept in the log and change no roll, damage or condition; the rip a hit leaves is on the part it names (torn-clothes, Where a hit tears). A `spot` SHALL be refused for an action
without `hit_spot`, and when it is over 80 characters or has a digit, a full stop or the words "turn" or "round".
`hit_spot` on any other action SHALL be refused by validation. The AI SHALL never give one.

#### Scenario: Aimed at the jaw

- **WHEN** A jabs B with `spot` "the jaw", landing, then missing
- **THEN** the summaries have "jab aimed at the jaw against B: " and "jab aimed at the jaw against B, but it misses", with
  the same dice, events and states as without it but for the place of the rip, and a replay of the log says the same

#### Scenario: Several blows

- **WHEN** a flurry is thrown with `spot` "the ribs"
- **THEN** the summary says "aimed at the ribs" once

#### Scenario: A spot refused

- **WHEN** a `spot` is given to an action without `hit_spot`, or has a digit, a full stop, "turn" or over 80 characters
- **THEN** the command isn't legal and the reason says why

### Requirement: Summary for a narrator

The system SHALL build the summary as a few plain sentences, each starting with a capital and ending the whole
with a period: who used what on whom (the action name, followed by its `narration`, else its `description`, in
parentheses, and the object if one was used), whether it worked, how hard it landed, and what changed. The
preposition SHALL be "facing" for movement, "on" for recovery and "against" otherwise. A self action that just
happens (`auto`, no target) SHALL be said through its effects only. When an action that lands has `narration_hit`
(or, on a crit, `narration_crit`), the head sentence SHALL follow how hard it landed with ", " and those words; a crit
said with `narration_hit` only SHALL keep ", perfectly placed" before them, and a landing without damage SHALL say
the words in place of "it works" ("it works perfectly, " and the words on a crit with `narration_hit` only). A miss
SHALL never say them.

#### Scenario: A narrated strike

- **WHEN** Cyclops lands `squeeze` (narration "squeezes her") on Luz for 9 of her 32 HP
- **THEN** the summary starts "Cyclops: squeeze (squeezes her) against Luz Avalos: a heavy hit"

#### Scenario: The words for a landing

- **WHEN** an action with narration "drives its claws at the gut", `narration_hit` "the claws tearing out sideways"
  and `narration_crit` "the claws opening the belly wide" lands a solid hit, then a heavy crit, then misses
- **THEN** the head sentences are "...against B: a solid hit, the claws tearing out sideways", "...against B: a heavy
  hit, the claws opening the belly wide" and "...against B, but it misses"

#### Scenario: A crit without its own words

- **WHEN** an action with only `narration_hit` lands a heavy crit
- **THEN** the head sentence ends ": a heavy hit, perfectly placed, the claws tearing out sideways"

#### Scenario: The words for a landing without damage

- **WHEN** an action without damage and with `narration_hit` "and B looks away first" hits, then crits
- **THEN** the head sentence ends ": and B looks away first", then ": it works perfectly, and B looks away first"

#### Scenario: A miss

- **WHEN** an action that deals damage (its own `damage` step or the held object's, like `shoot`) misses
- **THEN** the head sentence ends with ", but it misses", so a narrator never has the blow land without effect

#### Scenario: A miss with no damage

- **WHEN** an action with no damage misses
- **THEN** the head sentence ends with ", but it fails"

### Requirement: No numbers and no turns

The summary SHALL NOT contain digits or the word "turn" once the fighters' names, the action's name, its
description and its words for a landing, and the map's feature names are removed. Damage SHALL be a severity word by share of the target's max
HP: under 10% "a glancing blow", under 20% "a solid hit", under 35% "a heavy hit", otherwise "a brutal hit", with ",
perfectly placed" on a crit. A hit without damage SHALL say "it works" (or "it works perfectly" on a crit).

#### Scenario: Severity

- **WHEN** a hit deals 3 damage to a target with 32 max HP
- **THEN** the summary says "a glancing blow"

#### Scenario: Checked on every simulated turn

- **WHEN** the random-fight simulation plays any turn
- **THEN** its summary passes the no-digits, no-"turn" check

#### Scenario: Feature names removed before the check

- **WHEN** a test map names a feature "the turnstile" and a summary says "Marco makes for the turnstile."
- **THEN** the check passes, since the feature's name is removed first

### Requirement: Flags in words

The system SHALL turn `<name>:<tag>` flags into sentences: down ("goes down"), dead ("is dead"), back_up ("is back
on their feet, weakened"), wants_to_yield ("loses their nerve and wants out"), unconscious ("passes out"),
woke_up ("comes to, groggy"), released ("is pulled free of the hold"), submission_locked ("is locked in a hold
they can't escape"), shook_off ("shakes off the compulsion"), steadied ("steadies themselves and stays in the
fight"), fled ("gets away and leaves the fight"), caught_fire ("catches fire"), doused ("is doused and the flames go
out"), dried ("is dried off by the fire") and compelled ("is compelled to use <what> against <target>").
The bleeding, burning, poison and hold-damage flags SHALL be reworded without numbers ("keeps bleeding", "keeps
burning", "suffers from the poison", "is hurt by the hold"),
any other flag containing a number SHALL be left out, and `knockdown` SHALL be left out (being on the ground is
already said). A sentence SHALL NOT be repeated. The flags SHALL be derived from the events (`narration.flags()`:
each event's legacy flag, in event order, names resolved through `names`), and each sentence SHALL come from its
event's notice template (`Down`, `Died`, `BackUp`, `WantsToYield`, `PassedOut`, `WokeUp`, `Released`, `Locked`,
`ShookOff`, `Steadied`, `Fled`, `Compelled`, `Damaged` with cause `bleeding`, `burning`, `poisoned` or `hold`,
`ConditionApplied` with cause `spread`, `ConditionRemoved` with cause `cancel`, and the plain notices of
`Dropped`, `NowhereToGo`, `CaughtBreath`, `StanceAbsorbed`, `ObjectThrown`, `ObjectBroke`, `Disarmed`,
`HoldSqueezed`, `CompulsionEnded`, `KeptDown`), not from the flag's text.

#### Scenario: Bleeding

- **WHEN** the flags include "B loses 2 HP to bleeding"
- **THEN** the summary says "B keeps bleeding"

#### Scenario: Burning and poison

- **WHEN** the flags include "B loses 1 HP to the flames" and "B loses 1 HP to poison"
- **THEN** the summary says "B keeps burning" and "B suffers from the poison"

#### Scenario: Out cold said once

- **WHEN** a blow knocks B unconscious
- **THEN** the summary says B is out cold once, not also "B passes out"

#### Scenario: The same strings as before

- **WHEN** a seeded fight's flags are compared with the golden snapshot recorded before this change
- **THEN** every turn's `flags` list is identical, in the same order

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

### Requirement: The move is told

When a turn moved the actor before the action, the summary SHALL tell it in one sentence placed before the action's
sentence (the slot for the move before the action), chosen by the first row that applies, as recorded in
`moved.how`: `exit` "<actor> makes for <exit>." (ends on or next to a cell tagged `exit`, nobody able to act next to
the end cell; the exit is found by its tag, never by its name); `charge` "<actor> charges at <target>." (the action
charged); `flank` "<actor> comes at <target> from the other side, opposite <ally>." (ends next to the target with an
ally able to act on the far side, and wasn't flanking at the start); `cut_off` "<actor> cuts <target> off from
<exit>." (ends next to the target, who can act, the target within `R.THROW_RANGE` of an exit, the end cell closer to
that exit than the target, unless the actor started next to the target already closer to it); `close` "<actor> closes in on <target>." (ends next to the target, started farther); `circle` "<actor>
circles around <target>." (next to the target before and after, the direction from the target turned by two or more
of the eight steps); `object` "<actor> goes for the <object>." (ends on or next to a ground object it didn't start
next to, or the one the action picks up); `back_off` "<actor> backs off toward <feature>." (ends farther from the
target, with a feature within 3 cells of the end cell that the move got closer to) or "<actor> backs away from
<target>." (without one); `over` "<actor> moves over by <feature>." / "moves over near <feature>." / "moves into the
middle of the room." / "<actor> moves." (the end cell's place: by, near, middle, otherwise). Rows that need a target
SHALL be skipped when the action has none. A drag SHALL replace the row (`how` "drag"): "<actor> hauls <target>
toward <feature>" when the actor ends by or near a feature, else "<actor> drags <target> along". It SHALL contain no
coordinates and no digits. The outcome SHALL report `moved` with the start and end cells.

#### Scenario: Closing in

- **WHEN** on the arena Marco moves from 1,1 to 3,3, next to Dario on 4,4, and jabs
- **THEN** the summary starts with "Marco closes in on Dario."

#### Scenario: Making for the loading door

- **WHEN** on the warehouse Marco moves from 24,4 to 24,1 with nobody next to 24,1
- **THEN** the summary starts with "Marco makes for the loading door." and `moved.how` is "exit"

#### Scenario: Charging

- **WHEN** on the arena Marco on 1,4 moves to 3,4 and tackles Dario on 5,4, stepping in to 4,4, and it hits
- **THEN** the summary starts with "Marco charges at Dario."

#### Scenario: Coming round to flank

- **WHEN** on the arena Lucia (Marco's ally) stands on 5,4, Dario on 4,4, and Marco moves from 1,4 to 3,4 and jabs
- **THEN** the summary starts with "Marco comes at Dario from the other side, opposite Lucia."

#### Scenario: Cutting someone off from the door

- **WHEN** on the warehouse Dario stands on 24,4 and Marco moves from 28,2 to 25,3 and jabs
- **THEN** the summary starts with "Marco cuts Dario off from the loading door."

#### Scenario: Circling a fallen fighter

- **WHEN** on the arena Dario is down on 4,4 and Marco moves from 3,4 to 5,5 and acts on him
- **THEN** the summary starts with "Marco circles around Dario."

#### Scenario: Going for an object

- **WHEN** on the arena a beer bottle lies on 7,2 and Marco moves from 3,2 to 6,2 with no target
- **THEN** the summary starts with "Marco goes for the beer bottle."

#### Scenario: Backing off toward a pillar

- **WHEN** on the warehouse Marco on 16,18, next to Dario on 16,19, backs off to 16,16
- **THEN** the summary starts with "Marco backs off toward a pillar."

#### Scenario: Backing away in the open

- **WHEN** on the warehouse Marco on 40,24, next to Dario on 40,23, backs off to 40,26 (no feature within 3 cells)
- **THEN** the summary starts with "Marco backs away from Dario."

#### Scenario: Moving over by a pillar

- **WHEN** on the warehouse Marco moves from 13,15 to 16,14 with no target
- **THEN** the summary starts with "Marco moves over by a pillar."

#### Scenario: Into the middle of the arena

- **WHEN** on the arena Marco moves from 2,4 to 4,4 with no target
- **THEN** the summary starts with "Marco moves into the middle of the room."

#### Scenario: Hauled toward the loading door

- **WHEN** on the warehouse Marco on 24,4, clinched with Dario on 24,5, drags him and goes to 24,2
- **THEN** the summary starts with "Marco hauls Dario toward the loading door."

#### Scenario: Standing still

- **WHEN** A doesn't move
- **THEN** the summary has no movement sentence and the record has no `moved`

### Requirement: Places in words

The system SHALL describe a cell's place (`place_of(cell, grid)`) as `open` on every cell when the map has no
feature, else by the first that applies, considering only the feature instances the cell can see (an instance is seen
when one of its cells is the cell itself, a neighbour of it, or in line of sight of it): `by` the nearest feature
at distance 0 or 1; `near` the nearest feature within 3; `middle` when no feature is within 3 and the cell is within
`max(1, min(w, h) // 10)` of a centre cell (x in `{(w-1)//2, w//2}`, y likewise); `across` the room from the nearest
seen feature not tagged `wall`, else the nearest seen feature; `open` when the cell sees no feature. A feature SHALL be
a cell whose legend name is not the floor's (the `.` entry, "the floor" by default); an instance SHALL be the
8-connected cells of one name. Distance SHALL be `cell_dist`; ties SHALL go to a feature not tagged `wall`, then
legend order, then reading order. The words SHALL be "by X", "near X", "in the middle of the room", "across the room
from X" and "in the open".

#### Scenario: The arena

- **WHEN** places on `data/maps/arena.json` are asked for 1,1, 2,2, 4,8 and 4,4
- **THEN** they are "by the wall", "near the wall", "by the door" and "in the middle of the room"

#### Scenario: Not through the wall

- **WHEN** a cell's nearest feature by distance is a crate on the other side of a wall, and a pillar in the same room
  is farther
- **THEN** the place names the pillar (or the wall), never the crate

### Requirement: Feature names in sentences

Feature names SHALL be used as written in the legend, except that within one summary a name starting with "a " or
"an " SHALL be said as "the <rest>" from its second mention on. In the positions line a second instance of an "a" or
"an" name SHALL be said as "another <rest>". Other names SHALL never change.

#### Scenario: A pillar, then the pillar

- **WHEN** a record has `moved.how` "back_off" with `feature` "a pillar" and a push stopped `against` "a pillar"
- **THEN** the summary says "backs off toward a pillar" and later "against the pillar"

#### Scenario: The wall stays the wall

- **WHEN** a record backs off toward "the wall" and is pushed against "the wall"
- **THEN** both sentences say "the wall"

### Requirement: Pushes, drags, throws and flanking in words

The summary SHALL tell, after the action's sentence, a push that moved the defender or was stopped by a wall-tagged
feature as "<actor> drives <target> back", adding " against <against>" when a feature stopped it (the `driven_back`
flag then adds no sentence of its own); a throw's landing as "<target> lands <place words>" from `landed_place`; and
a flanked attack by appending ", with <ally> at <target>'s back" to the action's sentence. A drag SHALL be told by
the move sentence ("The move is told").

#### Scenario: Against a stack of crates

- **WHEN** on the warehouse Ana on 20,18 shoves Dario on 19,18 and the stack of crates on 18,18 stops him
- **THEN** the summary says "Ana drives Dario back against a stack of crates" and doesn't also say "Dario is driven
  back against a stack of crates"

#### Scenario: Landing by a pillar

- **WHEN** on the warehouse Marco on 16,15 throws Dario, who lands on 16,14
- **THEN** the summary says "Dario lands by a pillar"

#### Scenario: Flanked jab

- **WHEN** Marco's jab on Dario has `flanked_by` "Lucia"
- **THEN** the action's sentence includes ", with Lucia at Dario's back"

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

### Requirement: Where everyone is

The system SHALL describe the fighters' places in one line (`positions_prose(chars, grid, actor=None)`): with an
actor, the living placed fighters within `R.THROW_RANGE` cells of the actor (`cell_dist`, the AI's horizon), the actor
included; without one, or when the actor has no cell, every living placed fighter; unplaced fighters SHALL be left
out. Up to 6 listed (`R.PROSE_SMALL`), it SHALL give one clause per fighter in the order given, joined with "; ":
"<name> is <place words>", then ", down" or ", out cold" for those who can't act, then ", locked up with <name>"
(clinch), ", pinned under <name>", ", close to <names>" (others within striking reach). More than 6 listed, it SHALL
group them by place (rel, name and instance), groups in the order of their first member: "<Place words>: <names>",
relations in parentheses after a name and "close to" left out. It SHALL contain no digits.

#### Scenario: Positions line

- **WHEN** on the warehouse Marco stands on 24,1, Dario on 25,1 and Lucia on 17,12, and no actor is given
- **THEN** the line reads "Marco is by the loading door, close to Dario; Dario is by the loading door, close to
  Marco; Lucia is near a pillar."

#### Scenario: The actor's horizon

- **WHEN** the same line is asked with Marco as the actor
- **THEN** Lucia (eleven cells away) is left out

#### Scenario: A crowd grouped by place

- **WHEN** on the warehouse Marco (24,1) is clinched with Dario (25,1), Lucia stands on 23,1, Ana on 17,12, Bo on
  30,12, Cy on 31,12 and Ed on 40,24, and no actor is given
- **THEN** the line reads "By the loading door: Marco (locked up with Dario), Dario (locked up with Marco) and Lucia;
  near a pillar: Ana; near another pillar: Bo and Cy; across the room from a doorway: Ed."

### Requirement: Terrain effects in words

The system SHALL say each terrain effect that applied in a turn where it happened: an `enter` effect of the move
before the action (or of a dash or a closing action's step-in) right after the move's sentence, one of a slip-away, a
disengage or a drag after the action's sentences, one of the move after the action right after the "Then ..."
sentence, and the `shoved` and `stay` effects after all of those. Each SHALL read "<name> <text>." when the effect has
a `text`, else the conditions' sentences as for a hit and, for damage, "<name> is hurt by <feature>" with the severity
word used for any damage. A move that crossed a crossable cell SHALL be told as "climbs over <feature>" when no earlier
row of the movement table applies. Avoided effects (a check met) SHALL say nothing.

#### Scenario: A trip

- **WHEN** A moved through the chairs to jab B and failed the chair's check (text "trips over a chair")
- **THEN** the summary has "Aida trips over a chair." followed by "The jab never comes." and no jab sentence

#### Scenario: Over the bar

- **WHEN** A's free move crossed the bar to reach the far side, with nobody to close in on
- **THEN** the summary opens with "Aida climbs over the bar."

#### Scenario: Glass on the way in

- **WHEN** A moved over broken glass to a floor cell and jabbed B
- **THEN** the bleeding from the glass is told after the move's sentence and before the jab's

### Requirement: Setting off a trap in words

The system SHALL say "<name> sets off <feature>." before the effect's own sentence when a turn revealed a hidden cell
or triggered a `once` effect, and "<name> sets off <feature> but <avoid>." when the check was met, `<avoid>` being the
effect's `avoid_text` or "gets clear"; unrevealed hidden cells SHALL be the floor in every place and positions sentence.

#### Scenario: The plate

- **WHEN** A triggers the bar's pressure plate and fails the check
- **THEN** the summary says "Aida sets off a pressure plate." followed by "Aida is thrown off balance by a hidden
  plate."

#### Scenario: Jumping clear

- **WHEN** A triggers it and meets the check
- **THEN** the summary says "Aida sets off a pressure plate but jumps clear."

### Requirement: Paths and lines in the outcome

The outcome record SHALL include, when the turn has them, the cells a mover walked (`moved.path` before the action
and `moved_after.path` after it, start excluded), a pushed defender's `pushed_from` / `pushed_to`, a thrown
defender's `landed_from`, and the cells of a throw's or ranged action's line (`line`); the narrator's summary SHALL
NOT read them and SHALL be unchanged by them.

#### Scenario: The summary doesn't change

- **WHEN** a turn's outcome with and without those keys is summarised
- **THEN** both summaries are identical

#### Scenario: Two paths

- **WHEN** on the arena Aida Grassi moves from 2,4 to 3,4, jabs Zoie Ross on 4,4 and then moves to 3,5
- **THEN** `moved.path` is [[3, 4]] and `moved_after.path` is [[3, 5]]

### Requirement: Every roll carries its parts

The system SHALL record, next to every d10 total in an outcome record, the terms that made it, as a list of `[label, value]` pairs whose values sum to the total: the die first (`["d10", N]`), then the stat that counted (for `STR|AGI`, the higher, by name), then each other term by name (`to hit`, each condition with its own modifier, `knocked down xN`, `out of stamina` (the −2 at 0 stamina; the `winded` condition keeps its own name), `range`, `charge`, `flanked by NAME`, `escape penalty`, `cornered`, a stance by name, `rattled`), leaving out terms of 0. An action's record SHALL carry `attack_parts` and `defense_parts` beside `attack_roll` and `defense_roll`; each `contests` entry SHALL carry its own `attack_parts` and `defense_parts`; each check (`nerve_check`, `yield_check`, `pass_out_check`, `resist_check`, a terrain record's `check`) SHALL carry `parts` beside its `roll`. Recording the parts SHALL NOT change which dice are drawn, in what order, or any total, and the `summary` SHALL stay free of numbers.

#### Scenario: A rattled jab

- **WHEN** A (AGI 5, rattled) jabs B (AGI 5) with `roll` `attack: AGI`, `defense: AGI`, and the dice come up 5 and 2
- **THEN** `attack_roll` is 9 with `attack_parts` `[["d10", 5], ["AGI", 5], ["rattled", -1]]`, `defense_roll` is 7 with `defense_parts` `[["d10", 2], ["AGI", 5]]`, and `margin` is 2

#### Scenario: The higher stat counts

- **WHEN** an action with `roll.attack` `"STR|AGI"` is used by someone with STR 4 and AGI 6
- **THEN** `attack_parts` has `["AGI", 6]` and no STR term

#### Scenario: A stance absorbs

- **WHEN** a strike hits a guarding defender
- **THEN** `defense_parts` ends with `["guarding", 3]`

#### Scenario: A nerve check

- **WHEN** a rattled fighter with NRV 5 makes a nerve check and the die comes up 3
- **THEN** `nerve_check` is `{"roll": 6, "needed": 7, "passed": false, "parts": [["d10", 3], ["NRV", 5], ["rattled", -2]]}`

#### Scenario: Parts always add up

- **WHEN** many seeded fights are simulated
- **THEN** in every record each `parts` list sums to its total, and the outcomes are the same as without the parts

### Requirement: The move after the action is told

When a turn moved the actor after the action, the outcome SHALL report it as `moved_after` (`from`, `to`, `how`,
`place`, the row's `feature` / `ally` / `object`, `toward` / `away`, `path`), worked out like `moved` from the cell the
actor stood on when the action ended, the target's cell after the action and the ground after the action (no `charge`
and no `drag` row), and `moved` SHALL then cover only the move before the action (no `moved` when there was none).
The summary SHALL tell it in one sentence, "Then " followed by the move's row sentence ("Then Aida Grassi makes for
the door."), right after the action's own sentences and before the terrain sentences, with the same feature naming
("a pillar", then "the pillar") as the rest of the summary; it SHALL contain no coordinates, no digits and no "turn".
A second move dropped after the roll SHALL leave no `moved_after` and no sentence; the outcome SHALL report
`then_blocked` and the beat SHALL end with "(no move after: <reason>)". The beat SHALL say a played second move as
"then <actor> moves X,Y -> X,Y".

#### Scenario: Making for the door after a pick-up

- **WHEN** on the arena Aida Grassi on 4,6 picks up a beer bottle there with `then` 4,8, Zoie Ross on 8,1
- **THEN** the summary has "Then Aida Grassi makes for the door." after the pick-up's sentence, `moved_after.how` is
  "exit", `moved_after.path` is [[4, 7], [4, 8]] and the outcome has no `moved`

#### Scenario: Circling after a jab

- **WHEN** on the arena Aida Grassi on 3,2 jabs Zoie Ross on 4,2 with `then` 4,1 and Zoie Ross can still act
- **THEN** the summary has "Then Aida Grassi circles around Zoie Ross." after the jab's sentence and the beat has
  "then Aida Grassi moves 3,2 -> 4,1"

#### Scenario: Both moves

- **WHEN** a turn moves before the action and after it
- **THEN** the summary starts with the first move's sentence, then the action's, then the "Then ..." sentence, and
  the outcome has both `moved` and `moved_after`

#### Scenario: Dropped

- **WHEN** Aida Grassi on 3,4 shoves Zoie Ross on 4,4 with `then` 4,4 and misses
- **THEN** the summary has no "Then" sentence and the beat ends with "(no move after: can't reach 4,4 after the action:
  taken by Zoie Ross)"

#### Scenario: Still no digits

- **WHEN** the simulation plays fights whose moves have a `then`
- **THEN** no summary contains a digit or the word "turn"

### Requirement: An action cut short by the terrain is told

When a cell effect stopped the actor on the move before the action (`result` "interrupted"), the outcome SHALL keep
the action's fields (`action`, `action_name`, `category`, `target`, `description`, `narration`), with
`attack_roll`, `defense_roll` and `margin` null, `damage` 0, no `target_conditions`, the actor's and target's states,
`interrupted` `{at, feature, text, during: "move"}` and `moved` up to the cell they stopped on. The summary SHALL be
the move's sentence, then the effect's sentences (as in "Terrain effects in words"), then "The <action name> never
comes." (no head sentence for the action, no digits, no "turn"), then the usual closing sentences (flags, states).
The beat SHALL say "<actor> stopped on X,Y by <feature>; <action name> not taken". A stop on a dash, a disengage, a
slip-away or a drag (`during` "action") or on the move after the action (`during` "then") SHALL leave the action's
own sentences as they are, the beat adding "stopped on X,Y by <feature>".

#### Scenario: Pete never gets the jab off

- **WHEN** on the bar map Pete Rammer on 4,8 moves to 5,9 to jab Zoie Ross on 6,8 and trips over the chair
- **THEN** the summary starts "Pete Rammer closes in on Zoie Ross. Pete Rammer trips over a chair. The jab never
  comes." and has no "Pete Rammer: jab" sentence, and the beat has "Pete Rammer stopped on 5,9 by the chairs; jab not
  taken"

#### Scenario: Stopped after the action

- **WHEN** on the bar map Pete Rammer picks up a beer bottle on 20,2 and, going for the back door, trips the pressure
  plate on 20,1
- **THEN** the summary has the pick-up's sentence, then the "Then ..." sentence of the move up to 20,1, then the
  plate's sentences, and no digits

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

### Requirement: Elemental conditions in words

The system SHALL tell the new conditions without numbers: a hit or a cell that gives them says "<name> is on fire"
(`burning`), "<name> is soaked" (`wet`) and "<name> is poisoned" (`poisoned`); a `put_out` or `smother` says "<name> is no
longer on fire"; a spread says "<name> catches fire from <other>"; a `ConditionRemoved` with cause "cancel" says "<name>
is doused and the flames go out" for burning and "the fire dries <name> off instead of catching" for wet, and SHALL NOT
also be told as "no longer on fire". Someone who went down SHALL still be told as burning or poisoned (`DOWN_KEEPS`).
The record SHALL name the spread roll `spread_check`.

#### Scenario: A molotov

- **WHEN** A's thrown `molotov` hits B
- **THEN** the summary says "B is on fire" and no digit appears

#### Scenario: Catching fire from a friend in the clinch

- **WHEN** A burns, clinched with B, and B fails the spread check
- **THEN** the summary says "B catches fire from A"

#### Scenario: A bucket on a burning fighter

- **WHEN** a thrown bucket hits the burning B
- **THEN** the summary says "B is soaked" and "B is doused and the flames go out"

#### Scenario: A burning brazier on a wet fighter

- **WHEN** the wet B is shoved into the Pit's brazier
- **THEN** the summary says "the fire dries B off instead of catching" and not "B is on fire"

### Requirement: Stacking conditions in the bands

The system SHALL report in each side's state `burning_stacks` and `poisoned_stacks` beside `bleeding_stacks`, the
number of instances of each, and the condition names SHALL include `burning`, `wet` and `poisoned` while they hold.

#### Scenario: Two burns

- **WHEN** B has `burning: [3, 1]`
- **THEN** B's state has `burning_stacks` 2 and `conditions` includes "burning"

### Requirement: Using an object in words

The system SHALL tell an `ItemUsed` event in the beat as "<actor> uses the <item>" when the actor used it on
themselves and "<actor> uses the <item> on <person>" otherwise, adding ", the last of it" when no use is left. It SHALL
add no summary notice of its own; the healing, the getting up, the conditions it ends or gives and the HP it costs SHALL
be told by their own events. A passed `use_check` SHALL be told as "<person> shrugs off the <item>"; a failed one is
told by the condition or the damage it lets through. The words SHALL contain no digits.

#### Scenario: The last painkillers

- **WHEN** Aida uses her last painkillers on herself
- **THEN** the beat says "Aida uses the painkillers, the last of it" and has no digit

#### Scenario: Shrugging it off

- **WHEN** Bruno drinks moonshine and passes its END check
- **THEN** the beat says "Bruno uses the moonshine" and "Bruno shrugs off the moonshine", and nothing says Bruno is poisoned

#### Scenario: Bandaging a friend

- **WHEN** Aida uses a bandage with 2 uses on Bruno, who is bleeding
- **THEN** the beat says "Aida uses the bandage on Bruno" and tells that Bruno stops bleeding

### Requirement: The pack in words

The system SHALL tell `ItemDrawn` in the beat as "<actor> draws the <item>", adding ", putting the <other> away" when
something was stowed in the same step; `ItemStowed` as "<actor> puts the <item> away" from the hand and "<actor> grabs
the <item> and stashes it" from the ground; and `PackDropped` as "<actor>'s things spill on the floor". None of them
SHALL add a summary notice, and the words SHALL contain no digits.

#### Scenario: A swap in words

- **WHEN** Aida draws the kitchen knife while holding a baseball bat
- **THEN** the beat says "Aida draws the kitchen knife, putting the baseball bat away"

#### Scenario: Loot in words

- **WHEN** Aida stashes a bandage from the floor
- **THEN** the beat says "Aida grabs the bandage and stashes it" and the summary says nothing of it

### Requirement: Gear in words

The system SHALL tell `Resisted` in the beat as "the <item> keeps <name>
from being <condition>" for an immunity and "<name> shrugs off the <condition>" for a passed check; `ItemWorn` as
"<name> puts on the <item>" and `ItemTakenOff` as "<name> takes off the <item>". None SHALL add a summary notice, and
the words SHALL contain no digits.

#### Scenario: The mask in words

- **WHEN** Bruno's gas mask stops a poisoning
- **THEN** the beat says "the gas mask keeps Bruno from being poisoned"

### Requirement: An area in words

The system SHALL tell an area action in one beat line naming who it catches and who gets clear ("Aida's sweep
catches Bruno and Zoie; Marco gets clear"), with ", and the molotov bursts" for a thrown object, followed by each
fighter's damage and conditions in the catch order; an area that hits nobody SHALL be told as "<actor>'s <action>
hits nobody". An `AreaStruck` event SHALL report the shape, the origin, the cells and the caught. The summary SHALL
name who was hit and contain no digits.

#### Scenario: The sweep in words

- **WHEN** Aida's sweep hits Bruno and Zoie and misses Marco
- **THEN** the beat says "Aida's sweep catches Bruno and Zoie; Marco gets clear" and the summary has no digit

#### Scenario: All clear

- **WHEN** Aida's sweep misses everyone it caught
- **THEN** the beat says "Aida's sweep hits nobody"

