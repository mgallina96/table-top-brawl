# ai-pick-process Specification

## Purpose
The fight screen's AI picks run whole in a persistent pick process (`pickproc.py`), so the screen's interpreter never
computes them: how a pick is sent there and comes back, identical to the in-process pick, cancelling, and the
fallbacks to in-process.

## Requirements
### Requirement: Fight-screen picks run in a pick process

The fight screen's AI suggestions SHALL run in a persistent pick process when one is up (the three callers of
`Inputs.suggest()`: the auto turn's pick, the suggest key and the AI turn stream's picks): `ai.suggest()` with the inputs' values on a copy of the
scene, in one spawned worker process per program (`pickproc.shared()`), started on first use or in the background when
a fight opens (`pickproc.warm_up()`, where the playout pool is warmed up today). The calling thread SHALL only wait for
the result. The pick process SHALL keep the fight's definitions by name (pickled once, kept between tasks) and a
lasting potential cache per caller's cache token (`PotentialCache.token`). The suggest key SHALL use the pick process
only when it is already up (`pickproc.ready()`) and SHALL never wait for it to start.

#### Scenario: A pick leaves the screen's process

- **WHEN** a pick process is up and an auto turn's pick is computed for Wolf 1 in a fixture scene
- **THEN** the pick process received one task for it, and `ai.suggest()` was not called in the calling process

#### Scenario: The suggest key never waits for start-up

- **WHEN** the pick process is still starting and the user presses the suggest key
- **THEN** the suggestion is computed in-process at once

### Requirement: A pick from the process equals the pick in-process

A ranking computed in the pick process SHALL equal the ranking `ai.suggest()` gives in-process for the same inputs and
scene: the same moves in the same order with the same scores, the same notes and the same tie marks. Its fighters
(`target`, `compel_target`, `targets` and those of `_move`) SHALL be the caller's own scene objects, and its actions the
caller's own definitions' action dicts when they come from the fight's sheets or library.

#### Scenario: Same ranking

- **WHEN** a pruned `FIGHT` suggestion for one fighter of a 30-fighter fixture scene is asked through a pick process
  and in-process
- **THEN** both rankings have the same actions, targets (by id), destinations, scores and order

#### Scenario: The caller's own objects

- **WHEN** a pick for Wolf 1 against Luz comes back from the pick process
- **THEN** its best entry's `target` is Luz's fighter object in the scene the caller passed, and its `action` is the
  same dict object as in Wolf 1's definitions

#### Scenario: A seeded fight is unchanged

- **WHEN** a seeded fight of four AI-played fighters is played for 20 turns in the presenter harness with the pick
  process and without it
- **THEN** the two fights' `fight.commands` files are equal

### Requirement: The playout pool lives in the pick process

When the pick process is up, the suggestions it runs SHALL play their playouts on a playout pool of the pick process's
own (`playpool.shared()` there: `FIGHTS_AI_JOBS` workers, as before), and the screen's process SHALL NOT start a
playout pool of its own unless it falls back to computing in-process.

#### Scenario: No pool in the screen's process

- **WHEN** a pick process is up and a big fight's auto turn is picked through it
- **THEN** no playout pool was created in the screen's process

### Requirement: A cancelled pick stops in the process

A pick sent to the pick process with a cancel flag SHALL stop when the flag is set: the waiting call SHALL raise
`Cancelled` as the in-process call would, and the pick process SHALL stop computing that pick and be ready for the next
task.

#### Scenario: Cancelled while computing

- **WHEN** a pick is computing in the pick process and its cancel flag is set
- **THEN** the call raises `Cancelled`, and the next pick sent to the process returns its ranking

### Requirement: The pick process falls back in-process

With `FIGHTS_AI_PROCESS` set to `0`, `false` or `off`, no pick process SHALL be started and suggestions SHALL run
in-process as before. A pick process that can't start or breaks SHALL be dropped for the rest of the program and the
call SHALL run in-process; a task that fails otherwise SHALL make that one call run in-process. A fight SHALL never
stop or pause because of the pick process.

#### Scenario: Switched off

- **WHEN** `FIGHTS_AI_PROCESS` is `0` and an auto turn's pick is computed
- **THEN** no pick process is started and the pick is computed in-process

#### Scenario: A broken process falls back

- **WHEN** the pick process's worker has died before a pick
- **THEN** the pick is computed in-process and equals the in-process ranking, and later picks don't use the broken
  process

