## Why

Spawned creatures are named "Wolf", "Wolf 2", "Wolf 3". When "Wolf 3" acts, the narrator knows which wolf it is. When
the first one acts, the bare "Wolf" reads like any wolf, or the pack, and the narrator sometimes loses track of who did
what.

## What Changes

- **Every spawned instance gets a number, from 1:** "Wolf 1", "Wolf 2", "Wolf 3", in `wolf_1.json`, `wolf_2.json`,
  and so on. A lone wolf is "Wolf 1" too, so a wolf arriving later in a wave never makes the first one ambiguous. The
  same goes for every creature, fixtures included ("Blade trap 1").
- **Old fights keep working.** In a fight that already has a bare "Wolf" (one started before this change), new wolves
  continue from 2, so there is never both a "Wolf" and a "Wolf 1".
- **Nothing else changes:** rating duels, the editor's figures and balance scenes, which build creature sheets
  without spawning, keep the template's name. So do scenarios, which refer to creatures by id.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `creatures`: "Unique instance names" numbers every instance from 1.

## Impact

- `src/fights/engine/resolve.py`: `spawn_creature()` and its docstring.
- Tests that expect "Wolf" / "Wolf 2" for spawned creatures: update the expected names (the spec changed). If
  `frozen_ai.json` holds spawned names, refreeze it.
- Docs: `docs/dev/engine.md` (creatures), and the manual where it shows spawned names (`docs/manual/`). Rerun the
  screenshots that show a spawned creature's name.
