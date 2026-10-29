## ADDED Requirements

### Requirement: One command, one new state

The engine SHALL take one action as a `Command` (actor, action, target, others, object, compel target, `to`, `then`,
`away`, `land`, scene tags; fighters by id, the action by id in the actor's pool or inline, the object as an index
into the ground or a new object) and SHALL resolve it as `resolve(state, command, dice)`, returning the new state and
the outcome record, without changing the state it was given. `why_not(state, command)` SHALL give the reason the
command isn't legal (None when it is) from the same arguments, and `upkeep(state, actor, dice)` and
`cleanup(state)` SHALL likewise return new states. The sides and the map SHALL come from the state; scene tags from
the command when it gives them, else from the state. `others` absent SHALL mean every present fighter besides the
actor and the target.

#### Scenario: The input is untouched

- **WHEN** a state where A holds a beer bottle and B has hp 20 is resolved with A's `swing_object` on B, which breaks
  the bottle and deals 5
- **THEN** the returned state gives B hp 15 and A empty hands, and the given state still gives B hp 20 and A the
  bottle

#### Scenario: The same command twice

- **WHEN** one state is resolved twice with the same command and two `ScriptedRNG`s scripted 9, 2, 3
- **THEN** both outcomes and both returned states are equal

#### Scenario: A pick-up from the ground by index

- **WHEN** two stones lie at 4,4 and A picks up the command's object 1
- **THEN** the returned ground has the stone of index 0, A holds a stone, and the given state's ground still has
  two

#### Scenario: Scene tags from the command

- **WHEN** the state's scene tags are empty and a command with env `wall` uses an action that `requires` `env_tag`
  `wall`
- **THEN** `why_not()` allows it, and the same command without env is refused

## REMOVED Requirements

### Requirement: Copies for simulation

**Reason**: `fork(chars)` existed because `resolve()` mutated the sheets' `current_status`. `resolve()` now returns a
new state and never changes its input, so there is nothing to copy before a simulation.

**Migration**: play on the state value: `R.resolve(state, command, dice)` as many times as needed on the same
`state` (see "One command, one new state").
