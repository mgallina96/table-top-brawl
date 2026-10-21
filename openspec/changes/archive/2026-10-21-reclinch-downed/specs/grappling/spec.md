## MODIFIED Requirements

### Requirement: Clinch

Two characters at `clinch` distance SHALL be clinched with each other, and SHALL stand on adjacent cells. A
character SHALL count as clinched when they are at clinch distance with anyone. A clinched character SHALL not move
(no free move, dash or disengage) until the clinch ends, unless everyone they are clinched with can't act (down or
unconscious): then they SHALL move as if unclinched, and moving away SHALL end those clinches. Leaving the clinch with
someone (any change from clinch to another distance, including being pushed apart or walking away) SHALL release a
pin or end a submission between the two.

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

### Requirement: A clinch ends when one of the pair goes down

A clinch SHALL end, leaving the pair at striking distance, when the scene is cleaned up and one of the pair has become
unable to act (down or unconscious) since the last cleanup. A pin or a submission hold between the two SHALL
end with it, whoever held whom. This SHALL happen once: the character SHALL be marked as having let go, and while they
stay unable to act, a clinch an opponent starts with them afterwards SHALL stay. The mark SHALL clear when they can act
again, so going down again ends their clinches again.

#### Scenario: The survivor can walk away

- **WHEN** A and B are clinched and A goes out cold
- **THEN** after cleanup they are at striking distance and B can move

#### Scenario: A downed victim is let go

- **WHEN** A pins B and B goes down
- **THEN** after cleanup B is no longer pinned, and A and B are at striking distance

#### Scenario: Re-clinching a downed opponent

- **WHEN** B is down and already let go, and A lands `grab` on B
- **THEN** after cleanup A and B are still clinched

#### Scenario: Pinning and choking a downed opponent

- **WHEN** A has re-clinched B, who is down, and lands `pin`, then `choke`
- **THEN** B is pinned by A, and B has submission progress from A

#### Scenario: The finishing moves are reachable

- **WHEN** A has re-clinched B, who is unconscious, and A has TEC 7
- **THEN** `neck_snap` on B is legal

#### Scenario: Going down a second time

- **WHEN** B came round, was clinched by A again, and goes down again
- **THEN** after cleanup A and B are at striking distance

### Requirement: Submission progress

An action with `submission` (`true` meaning `{lock_at: 2}`) SHALL add 1 to the defender's submission progress on each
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
