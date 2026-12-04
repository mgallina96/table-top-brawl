## MODIFIED Requirements

### Requirement: Big suggestions play out on persistent workers

The system SHALL play a pruned `FIGHT` suggestion's playouts on a persistent pool of worker processes when one is
given: each played-out move's runs (the race stage, the rest for the leaders, a promoted move) as one task, the
values returned in the in-process order. The pool SHALL be created once per program, on first use, with
`FIGHTS_AI_JOBS` workers (default `min(4, cpu_count - 1)`); with 1 or fewer, or when the pool can't start or breaks,
suggestions SHALL run in-process. A suggestion with a pool SHALL be identical to the same suggestion without one. The
fight screen's suggestions SHALL use the pool of the pick process when they run there (ai-pick-process), and the
shared pool of the screen's own process only when they fall back to running in-process; duels, ratings, skirmishes,
the CLI and the tests that don't ask for one SHALL run in-process, and a scene with at most `SMALL` fighters near
SHALL never use the pool.

#### Scenario: The pool changes nothing

- **WHEN** a pruned `FIGHT` suggestion in a 30-fighter fixture scene is asked with a pool of 2 workers and without
  one
- **THEN** both give the same moves in the same order with the same scores

#### Scenario: One job means in-process

- **WHEN** `FIGHTS_AI_JOBS` is `1`
- **THEN** no pool is created and the suggestion is played out in-process

#### Scenario: A broken pool falls back

- **WHEN** the pool's workers have died before a suggestion
- **THEN** the suggestion is played out in-process and equals the one without a pool, and later suggestions don't
  use the broken pool

#### Scenario: Small scenes stay in-process

- **WHEN** a `FIGHT` suggestion in a 6-fighter scene is asked with a pool
- **THEN** no task is sent to the pool
