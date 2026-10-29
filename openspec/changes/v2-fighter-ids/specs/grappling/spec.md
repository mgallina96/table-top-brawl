## MODIFIED Requirements

### Requirement: Pinning

An action that inflicts `pinned` on a hit SHALL record the actor's id as the defender's `pinned_by`. A pinned
character SHALL get −3 defense and SHALL only use actions with `allow_pinned`. The common `pin` action SHALL need a
prone defender who isn't already pinned, at clinch distance. A submission hold SHALL likewise record its holder's id
(`submission_by`, `submission_hold.by`).

#### Scenario: Pin a downed opponent

- **WHEN** A, clinched with a prone B, lands `pin`
- **THEN** B is pinned and B's `pinned_by` is A's id

#### Scenario: A choke records the holder's id

- **WHEN** "Aida Grassi" (`aida_grassi.json`) lands a choke on Zoie
- **THEN** Zoie's `submission_by` and `submission_hold.by` are `aida_grassi`
