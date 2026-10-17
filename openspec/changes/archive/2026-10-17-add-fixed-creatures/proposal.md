## Why

Some traps act on their own: a swinging blade, a crossbow turret, a snapping plant, a guardian statue. They take a
turn, use their own move, can be smashed, and never walk anywhere. A creature template is almost the right tool
already: it has its own actions, takes turns, has HP. But today a creature:

- **gets the 18 common actions with no type restriction** (`close_in`, `back_off`, `flee`, `tackle`, `grab`, `fear`,
  `wait`, …);
- **moves and is moved:** `speed` must be at least 1, and pushes, drags and throws move it;
- **acts like a fighter:** it holds a zone of control, flanks, makes the low-HP nerve check and can "want to yield"
  and flee, and can be clinched, pinned and compelled;
- **keeps a fight going:** the fight screen counts it as a living fighter.

## What Changes

- **A `fixed: true` flag** on creature templates, copied to spawned instances. A fixed creature:
  - **has only its own actions:** no common pool at all;
  - **never moves:** no free move, no movement action, and pushes, drags and throw landings leave it where it is
    (`push_blocked` covers the whole push, and a drag or a throw on it is refused with "<name> can't be moved");
  - **can't be grappled or compelled:** clinch, pin, hold, submission and compel actions on it are refused with "<name>
    can't be grappled" / "<name> can't be compelled";
  - **has no zone of control and doesn't flank;**
  - **has no nerve:** no low-HP check (no die drawn), never wants to yield;
  - **doesn't keep a fight going:** the fight screen's end check (fewer than two alive, or nobody standing) ignores it,
    and it is never offered for leaving or fleeing;
  - **isn't rated:** `rate()` returns a reason instead of a level ("fixed creatures aren't rated: they don't duel"),
    shown by the CLI and the editor.
- **A new creature type, `construct`:** `requires.target_type` gates already work for it, so `arm_bar` (humanoid
  target) is refused on a turret.
- **Two shipped templates in `common_creatures/`:**
  - `blade_trap`: one `swing` action at striking distance, high HP, side `traps`;
  - `crossbow_turret`: one `bolt` action at any distance, which needs line of sight (`add-grid-terrain`), side
    `traps`.
- **The AI** plays a fixed creature through the usual `suggest()` (its only moves are its own actions, plus standing
  still).
  - Others treat it as an enemy when its side says so. Smashing it is worth what its HP and damage make it worth, with
    no special case.
  - Because a fixed creature never moves, `exposure()` counts its threat only for cells in its reach.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `creatures`: fixed creatures (new requirement); the `construct` type.
- `data-validation`: creature templates (the `fixed` field).
- `fight-screen`: fixed creatures don't keep a fight going and can't leave.
- `strength-rating`: fixed creatures aren't rated.

## Impact

- **`resolve.py`:** `all_actions()`, `move_block()`, `push()`, `drag_paths()` / drag legality, throw landing,
  `enemies_adjacent()`, `flank_ally()`, `nerve_check`, `why_not()` (grapple / compel refusals), `creature_sheet()`.
- **`vocab.py`:** `construct`. **`schema.py`:** `CreatureTemplate.fixed`, `LoadSheet` / `Sheet` `fixed`.
  **`balance.lint_creature()`:** a fixed creature with no own actions is an error; `speed` on one is a warning.
- **`fight.py`:** the end checks, the roster (no leave), placement unchanged. **`ai.py`:** exposure for fixed
  threats. **`rating.py`:** the refusal.
- **Data:** `common_creatures/traps.json` (two templates), mirrored in the skill if creatures are mirrored.
- **Tests:** `tests/test_creatures.py`, `test_fight.py`, `test_rating.py`, `test_ai_grid.py`; the simulation spawns a
  blade trap in one brawl.
- **Order:** after `add-grid-terrain` (the turret needs line of sight; cell effects and fixed creatures should land in
  a stable order for the AI and the bar map).
