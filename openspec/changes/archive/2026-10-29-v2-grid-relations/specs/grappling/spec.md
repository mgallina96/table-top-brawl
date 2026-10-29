## ADDED Requirements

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

## MODIFIED Requirements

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

### Requirement: Locking a submission

When progress reaches `lock_at`, the system SHALL lock the hold: the hold relation's `lock` SHALL get the action, its
name, `escape_penalty` and `hold` effects, copied from the action because the victim's own turns can't see it, and
`<name>:submission_locked` SHALL be raised.

#### Scenario: Bear hug locks at once

- **WHEN** `bear_hug` (lock_at 1) hits
- **THEN** the defender's hold relation has a `lock` naming bear hug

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
