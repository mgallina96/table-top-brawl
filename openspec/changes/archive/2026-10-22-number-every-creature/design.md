## Context

`R.spawn_creature(cid, out_dir, taken, count)` names instance `n` as `tpl["name"]` when `n == 1`, and otherwise as
`f"{tpl['name']} {n}"`. It skips names in `taken` (the names in the fight) and in the sheets already in `out_dir`, and
files that exist (`file_slug(name)`). The fight screen's `--creature`, the mid-fight roster spawn and scenario slots and
waves all go through it. Rating duels, the editor and `balance` build creature sheets with `R.creature_sheet(tpl, name)`
directly, so they don't spawn.

## Goals / Non-Goals

**Goals:** a spawned creature's name always carries its number.

**Non-Goals:**

- Renaming creatures in existing fight folders.
- Changing the names of non-spawned creature sheets (ratings, editor, balance).
- Changing the narrator's wording.

## Decisions

1. **In `spawn_creature()`:** `name = f"{tpl['name']} {n}"` for every `n`, starting at 1.
   - If `tpl["name"]` itself is in `names` (an old fight), start `n` at 2.
   - The loop that skips taken names and existing files stays as it is.
   - The docstring says "Wolf 1", "Wolf 2".
2. **No migration.** Old fight folders keep their bare "Wolf". New spawns in them follow the old-fight rule.
3. **Tests.** Update every expected spawned name ("Wolf" → "Wolf 1", the file `wolf.json` → `wolf_1.json`) where it comes
   from a spawn; the spec changed, so the tests change with it.
   - Leave names that come from `creature_sheet()` directly as they are.
   - Add tests for the spec's four scenarios.
   - If `tests/frozen_ai.json` contains spawned names, refreeze it in the same commit (house rules), with no other
     check.
4. **Docs.**
   - `docs/dev/engine.md` (creatures).
   - The manual pages that show spawned names.
   - Rerun the screenshots that show one (`docs/manual/screenshots.py --only NAME`); `--list` shows the recipes, and
     the ones with wolves or blade traps are the candidates.

## Risks / Trade-offs

- **A lone creature is "Wolf 1".** That reads slightly heavier, and it's the price of never being ambiguous when more
  arrive.
- **Mixed old and new names** appear in a fight resumed from before the change ("Wolf", then "Wolf 2"). That's the same
  as today, and it fades as old fights are finished.

## Open Questions

None.

## What changed in practice

- **The scenario previews number from 1 too.** Three places predict a spawned creature's name before anything is
  spawned, with the old rule: the fight screen's `scenario_stubs()` (the picker's map and its "In the scene" briefing),
  `balance`'s preset names (the scenario lint's messages, "Guard dog 1: cell 0,0 blocks (the wall)") and the editor's
  `entry_names()` (the scenario placer's list and stand-ins). They now name the first one "Guard dog 1" as well, so
  what a preview shows is what the fight spawns. Their tests changed with them, and `docs/dev/scenarios.md` /
  `docs/dev/editor.md` say so.
- `frozen_ai.json` holds no spawned names; it wasn't refrozen.
