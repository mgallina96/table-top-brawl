# grappling Specification

## Purpose

Close-quarters rules: the clinch, pins, submission holds (locks, their effects at the end of each turn, passing out),
interrupting someone else's hold, and getting up off the ground while clinched.
## Requirements
### Requirement: Clinch

Two characters SHALL be clinched with each other when a clinch relation joins them in the fight state, and SHALL
stand on adjacent cells. A character SHALL count as clinched when they are in a clinch with anyone. A clinched
character SHALL not move (no free move, dash or disengage) until the clinch ends, unless everyone they are clinched
with can't act (down or unconscious): then they SHALL move as if unclinched, and moving away SHALL end those clinches.
Leaving the clinch with someone (any change from clinch to another distance, including being pushed apart or walking
away) SHALL release a pin or end a submission between the two.

#### Scenario: Backing out of a clinch releases the pin

- **WHEN** B is pinned by A and their distance is set to striking
- **THEN** B is no longer pinned and has no submission progress from A

#### Scenario: Clinched fighters stay put

- **WHEN** A, clinched with B, asks to move one cell
- **THEN** it is refused ("can't move: clinched with Dario")

#### Scenario: Pushed out of the clinch

- **WHEN** A, clinched with B and pinning them, is shoved one cell away by C
- **THEN** A and B are apart and B is no longer pinned

#### Scenario: Walking away from a downed opponent

- **WHEN** A has clinched and pinned B, who is down, and A moves two cells away
- **THEN** the move is allowed, A and B are apart, and B is no longer pinned

#### Scenario: Held by someone who came round

- **WHEN** A is clinched with B, who was down and can act again
- **THEN** A asking to move one cell is refused ("can't move: clinched with B")

### Requirement: Pinning

An action that inflicts `pinned` on a hit SHALL add a pin relation with the actor as holder and the defender as
held (and the clinch between them when they are adjacent and not yet clinched). A pinned character SHALL get −3
defense and SHALL only use actions with `allow_pinned`. The common `pin` action SHALL need a prone defender who
isn't already pinned, at clinch distance. A submission hold SHALL likewise record its holder's id (the hold
relation's `holder`).

#### Scenario: Pin a downed opponent

- **WHEN** A, clinched with a prone B, lands `pin`
- **THEN** B is pinned and the pin's holder is A

#### Scenario: A choke records the holder's id

- **WHEN** "Aida Grassi" (`aida_grassi.json`) lands a choke on Zoie
- **THEN** the hold relation on Zoie has `holder` `aida_grassi`

### Requirement: Releasing a pin

Releasing a pin SHALL remove the pin relation on that character, so they are no longer `pinned`, and SHALL also end
any submission hold on them. An action that removes `pinned` from its actor (such as `break_free`) SHALL release the
actor's pin on a hit.

#### Scenario: Break free

- **WHEN** a pinned B lands `break_free` against A
- **THEN** B is no longer pinned and the distance becomes striking

### Requirement: Submission progress

An action with a `submission` step (a bare `{"step": "submission"}` meaning `lock_at` 2) SHALL add 1 to the defender's submission progress on each
hit and record who applied it. Progress started by someone else SHALL be reset before counting. No progress SHALL be
added to a defender the hit itself put down or out cold. A defender who already couldn't act (down or unconscious,
pinned after being clinched again) SHALL gain progress and be locked as usual, but SHALL get no pass-out check and no
yield check (nothing is rolled for them).

#### Scenario: Someone else's progress

- **WHEN** B has 1 point of progress from C and A lands a choke on B
- **THEN** B has 1 point of progress, from A

#### Scenario: Choking someone already down

- **WHEN** B is down, pinned by A, and A lands a choke three times
- **THEN** B is locked in A's hold with 3 points of progress, and no pass-out check or yield check was rolled

#### Scenario: The blow that drops them

- **WHEN** a submission move that deals damage puts B down
- **THEN** B has no submission progress

### Requirement: Locking a submission

When progress reaches `lock_at`, the system SHALL lock the hold: the hold relation's `lock` SHALL get the action, its
name, `escape_penalty` and `hold` effects, copied from the action because the victim's own turns can't see it, and
`<name>:submission_locked` SHALL be raised.

#### Scenario: Bear hug locks at once

- **WHEN** `bear_hug` (lock_at 1) hits
- **THEN** the defender's hold relation has a `lock` naming bear hug

### Requirement: Escaping a locked hold is harder

While a character is locked in a submission and pinned, any action they use that removes `pinned` SHALL get the hold's
`escape_penalty` subtracted from its attack roll, and the penalty SHALL be reported in the outcome.

#### Scenario: Escape penalty

- **WHEN** a character in a choke (escape_penalty 3) tries `break_free`
- **THEN** their attack total is 3 lower

### Requirement: Hold effects

The system SHALL apply the hold at the end of each of the locked character's own turns (skipped ones included), while
they are alive and above 0 HP: lose its `stamina` (not below 0), get its `conditions`, then take its `damage` dice,
which can down them.

#### Scenario: Bear hug squeeze

- **WHEN** a character locked in a bear hug (stamina 2, winded, 1d6) ends their turn
- **THEN** they lose 2 stamina, become winded and take 1d6 damage

### Requirement: Passing out

For a submission with `pass_out`, each hit that brings progress to `pass_out.at` or more SHALL force a check: d10 + the
`check` stat (default END) against `dc` (default 10) + (progress − at). A failure SHALL make the defender unconscious
for `turns` (default 3) and end the hold, while the pin stays.

#### Scenario: Choked out

- **WHEN** a choke (pass_out at 3, END vs 10) reaches progress 3 and the defender rolls d10 + END = 9
- **THEN** the defender is unconscious and no longer in the hold, and still pinned

#### Scenario: Harder each step

- **WHEN** the same choke reaches progress 4
- **THEN** the check needs 11

### Requirement: Yield check when the lock closes

A submission with `yield_check` SHALL give the defender one nerve check when the lock closes (progress equals
`lock_at`): d10 + NRV (−2 if rattled) against 8. It SHALL be skipped if they passed out on that hit. A failure SHALL
make them want to yield, unless `willing_to_yield` is false.

#### Scenario: Panics in the lock

- **WHEN** the lock closes and the defender rolls d10 + NRV = 7
- **THEN** they want to yield

### Requirement: What ends a hold

A submission hold and its progress SHALL end when the pin is released, when the holder leaves the clinch with the
victim, when the victim goes down, dies or passes out, and when a different character's submission starts on them.

#### Scenario: Knocked down while held

- **WHEN** a locked character goes down
- **THEN** they have no submission hold and 0 progress

### Requirement: Interrupting a hold

An action with a `break_holds` step SHALL only be usable on a defender who holds someone (pins them or has them in a submission),
and it needs the other characters in the scene to know that. On a hit with at least the step's `min_margin`, every character the
defender holds SHALL be released, their distance to the defender SHALL be set to the step's `range` (default
striking), and `<victim>:released` SHALL be raised. The action's own `clinch` or `unclinch` step SHALL still set the actor–defender
distance. The common `pull_off` SHALL use range striking and leave the actor clinched with the holder.

#### Scenario: Pulling someone off an ally

- **WHEN** C pins B, and A lands `pull_off` on C
- **THEN** B is released and at striking distance from C, and A is clinched with C

#### Scenario: Nobody held

- **WHEN** `pull_off` is tried on someone who holds nobody
- **THEN** it is refused ("defender is not holding anyone down")

### Requirement: Getting up

`get_up` SHALL let a prone character stand automatically (cost 2) only when they are not in a clinch. In a clinch the
way up SHALL be `scramble_up`. It SHALL run one full contest (AGI|STR plus the actor's modifiers against STR|TEC plus
the opponent's) against every clincher who can act, in scene order. It SHALL work only if every contest is won;
otherwise the result is a miss, the cost is paid, `kept_down_by` lists who held them, and nothing else of the action
happens.

#### Scenario: Kept down

- **WHEN** a prone character clinched with two opponents scrambles up, beats one and loses to the other
- **THEN** they stay prone and the outcome names the one who kept them down

#### Scenario: Down holders don't count

- **WHEN** the only clincher is down
- **THEN** scramble_up has nobody to beat and works

### Requirement: A clinch ends when one of the pair goes down

A clinch SHALL end, leaving the pair at striking distance, when the scene is cleaned up and one of the pair can't act
(down or unconscious), unless that fighter's id is in the clinch's `while_out`. A pin or a submission hold between the
two SHALL end with it, whoever held whom. This SHALL happen once: a clinch an opponent starts with them while they
can't act records them in its `while_out` (judged before the action that makes it) and SHALL stay. When they can act
again, cleanup SHALL remove them from every `while_out`, so going down again ends their clinches again.

#### Scenario: The survivor can walk away

- **WHEN** A and B are clinched and A goes out cold
- **THEN** after cleanup they are at striking distance and B can move

#### Scenario: A downed victim is let go

- **WHEN** A pins B and B goes down
- **THEN** after cleanup B is no longer pinned, and A and B are at striking distance

#### Scenario: Re-clinching a downed opponent

- **WHEN** B is down and already let go, and A lands `grab` on B
- **THEN** after cleanup A and B are still clinched, and the clinch's `while_out` is [B]

#### Scenario: A tackle that drops them

- **WHEN** A's tackle clinches B and its damage puts B down
- **THEN** the clinch's `while_out` is empty, and after cleanup A and B are at striking distance

#### Scenario: Pinning and choking a downed opponent

- **WHEN** A has re-clinched B, who is down, and lands `pin`, then `choke`
- **THEN** B is pinned by A, and B has submission progress from A

#### Scenario: The finishing moves are reachable

- **WHEN** A has re-clinched B, who is unconscious, and A has TEC 7
- **THEN** `neck_snap` on B is legal

#### Scenario: Going down a second time

- **WHEN** B came round, was clinched by A again, and goes down again
- **THEN** after cleanup A and B are at striking distance

### Requirement: Grapples are relations in the fight state

The system SHALL record every clinch, pin and submission hold as a relation in the fight state's `grapples` list,
each `{"kind": "clinch" | "pin" | "hold", "holder": id, "held": id}` plus its own fields: a clinch's `while_out` (the
ids of the pair who couldn't act before the action that made it), a hold's `progress` and `lock` (null until
locked). There SHALL be at most one clinch per pair, at most one pin and one hold per held fighter, and a pin or a hold
SHALL only exist alongside a clinch between its pair. No fighter's status SHALL store `range`, `pinned_by`,
`submission_by`, `submission_progress`, `submission_hold` or `let_go`, and the `pinned` condition SHALL be derived from
the pin relation, never stored in `conditions`. Every rule SHALL treat a clinch as symmetric.

#### Scenario: A grab

- **WHEN** A lands `grab` on B at striking distance
- **THEN** the state's `grapples` holds one clinch with holder A and held B, and neither status has a `range` key

#### Scenario: A pin is a relation and a condition

- **WHEN** A, clinched with a prone B, lands `pin`
- **THEN** `grapples` holds a pin with holder A and held B, `has(B, "pinned")` is true and B's stored `conditions`
  have no `pinned`

#### Scenario: Either side of a clinch

- **WHEN** B made the clinch with A
- **THEN** A is clinched with B, A can't move, and A's `scramble_up` contests B, exactly as when A made it

### Requirement: Grapples end when their pair can't keep them

The system SHALL end, after every position change and at every cleanup, a clinch whose pair isn't both alive, placed
and at reach distance 1 on the fight's map, and SHALL end with it every pin and hold between the two. A pin or a hold
SHALL never outlive the clinch between its pair.

#### Scenario: Shoved apart

- **WHEN** A, clinched with B and holding B in a locked choke, is shoved one cell away by C
- **THEN** `grapples` has no relation between A and B

#### Scenario: Not back by walking back

- **WHEN** A and B's clinch ended because A was moved away, and A then walks back next to B
- **THEN** A and B are at striking distance, not clinched

