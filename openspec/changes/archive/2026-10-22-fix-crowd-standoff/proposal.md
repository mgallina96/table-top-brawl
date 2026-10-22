## Why

In a big fight, two packs can stop 6 to 9 cells apart and rest forever. They are inside each other's horizon but out
of reach this turn, and every fighter picks `catch_breath`, `cover up` or `do nothing` each turn. The fight-ai spec
already says a march towards an enemy "SHALL score above waiting" while no blow is possible, but in a pack it doesn't:

- `advance()` gives the march at least `ADVANCE_FLOOR` (1.0);
- `_walker_goal()` then adds the change in exposure to the other enemies, about −0.8 to −1.6 when walking towards a
  pack;
- so the march nets about 0, while `catch_breath` earns a flat +0.3 even at full stamina.

A wolf's ranking at such a moment:

```
 0.300 catch breath (not winded +0.3)
 0.288 snarl on P2
 0.250 do nothing [moves to 25,22, advancing on P2]: advancing +1.0, exposure -0.8
```

It came to light when a data edit removed Britney's keys: she no longer threw them to start the melee, and
`test_twenty_wolves_against_six_people_do_not_stall` failed with 60 of 60 checked turns spent catching breath. The
test had passed by seed luck: with the old sheets, 2 of 8 seeds already stalled.

## What Changes

- **A march nets at least the floor.** In `_walker_goal()`, for a march (no blow possible this turn), the advancing
  part is raised so that it plus the march's risk parts (exposure, terrain) is at least `ADVANCE_FLOOR`:
  `max(worth, ADVANCE_FLOOR - sum(risk))`. The risk parts stay visible in the explanation. Only their net is
  guaranteed, which is what `advance()`'s docstring and the spec already promise. Nothing changes when a blow is
  possible this turn, or for the dash's closing-in value.
- **The crowd test is not one seed.** `test_twenty_wolves_against_six_people_do_not_stall` runs over several seeds
  (1–8) and asserts the idle bound for each. A standoff found by any seed fails it.
- **The AI changes on purpose:** `frozen_ai.json` is refrozen and the roster ratings are rerun and recorded (house
  rules). No strength gate.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-ai`: "Fighters far from everyone advance" spells out that the march's score stays above waiting after its
  exposure to other enemies.

## Impact

- `src/fights/engine/ai.py`: `_walker_goal()` (and the docstrings of `advance()` and `_walker_goal()`).
- `tests/test_ai_crowd.py`: the crowd test over seeds, plus a unit test of the march's net worth in a pack.
  `tests/frozen_ai.json`: refrozen.
- `docs/dev/ai.md`: the march's floor after exposure.
- Depends on `tests-independent-of-data`, since the crowd test reads the fixture sheets. It is implemented after that
  change lands.
