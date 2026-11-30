## ADDED Requirements

### Requirement: Potentials are cached on the fighter's surroundings

The AI SHALL cache a fighter's `potential()` under a key made of everything that potential can read: the fighter's
own status, cell, held object and pack; the id, cell, status and held object of every fighter of the scene within
the fighter's radius (its farthest reach plus its speed plus the footprints); the grapples, ground objects and
terrain state within that radius; and the scene-wide facts the computation reads (sides, lethality, attitudes, goals,
env, the map, and whether someone in the scene fights back). A cached potential SHALL equal the value a fresh
`potential()` call returns for the same scene. A cache hit SHALL charge the work units the computation cost when it
was stored, so the work limit cuts a suggestion in the same places whether the cache is warm or cold. With
`FIGHTS_AI_CHECK_CACHE=1` every hit SHALL be recomputed and a difference SHALL raise an error naming the fighter.

#### Scenario: A far change keeps the potential

- **WHEN** a rifleman's potential is cached, and then a fighter 40 cells away, beyond the rifleman's sight and
  radius, loses 5 HP
- **THEN** the rifleman's potential for the new scene is a cache hit, and equals a fresh `potential()` call

#### Scenario: A foe walking into reach changes it

- **WHEN** a brawler's potential is cached with no foe within its radius, and then a foe moves next to it
- **THEN** the brawler's potential for the new scene is a cache miss, and is above 0

#### Scenario: A grapple or a dropped object nearby changes it

- **WHEN** a fighter's potential is cached, and then the fighter is clinched, or a knife is dropped on the cell next
  to it
- **THEN** the potential for the new scene is a cache miss, and equals a fresh `potential()` call

#### Scenario: The check mode catches a stale entry

- **WHEN** `FIGHTS_AI_CHECK_CACHE=1` is set and a cache entry is altered by hand to a wrong value under its key
- **THEN** the next hit on that key raises an error naming the fighter

### Requirement: The potential cache lasts the fight

The fight screen SHALL keep one potential cache per fight, passed to every suggestion it asks for (an auto turn and
`i`), so the potentials of fighters a turn didn't touch are reused by later suggestions. The cache SHALL be bounded
(`POTENTIAL_CACHE_SIZE` entries, the least recently used dropped first) and SHALL be new for a new fight, a reset or a
resume. A suggestion with a lasting cache SHALL be identical to the same suggestion with a fresh one: the same moves
in the same order with the same scores and the same `budget cut` marks. Callers that pass no cache (duels, ratings,
the CLI) SHALL get a fresh one per suggestion, as before.

#### Scenario: A warm cache changes nothing

- **WHEN** in a 30-fighter fixture scene the `FIGHT` suggestions of three other fighters are asked with one lasting
  cache, and then the suggestion of a fourth
- **THEN** the fourth suggestion equals the one asked with no cache, move for move and score for score

#### Scenario: The cache is bounded

- **WHEN** more than `POTENTIAL_CACHE_SIZE` distinct potentials are stored
- **THEN** the cache holds `POTENTIAL_CACHE_SIZE` entries, the least recently used ones dropped

### Requirement: Big suggestions play out on persistent workers

The system SHALL play a pruned `FIGHT` suggestion's playouts on a persistent pool of worker processes when one is
given: each played-out move's runs (the race stage, the rest for the leaders, a promoted move) as one task, the
values returned in the in-process order. The pool SHALL be created once per program, on first use, with
`FIGHTS_AI_JOBS` workers (default `min(4, cpu_count - 1)`); with 1 or fewer, or when the pool can't start or breaks,
suggestions SHALL run in-process. A suggestion with a pool SHALL be identical to the same suggestion without one. The
fight screen SHALL pass the shared pool; duels, ratings, skirmishes, the CLI and the tests that don't ask for one
SHALL run in-process, and a scene with at most `SMALL` fighters near SHALL never use the pool.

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

### Requirement: The work count is per suggestion

The AI SHALL keep a suggestion's work count (`_WORK`) per execution context, so suggestions running at the same time
in different threads or processes neither share nor reset each other's count.

#### Scenario: Two threads at once

- **WHEN** two `FIGHT` suggestions for two fighters of a pruned scene run at the same time in two threads
- **THEN** both finish without an error, and each equals the same suggestion run alone
