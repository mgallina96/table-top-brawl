## Why

Every opponent action has exactly one defender. A sweep that clears the people around you, a firebomb that splashes
everyone near where it bursts, a shotgun blast down a corridor or a creature's breath can't be written, so a crowd is
never a risk to itself and big creatures (fighter-size) can't fight like big creatures. Area actions are the last item
of the plan: one attack that catches everyone in a shape on the map, friends included.

## What Changes

- **A third action target, `area`**, with an action-level `area`: `{shape, size, aim_range?}`.
  - `burst`: every cell within `size` of an aimed cell, which must be within `aim_range` cells of the actor and in
    their sight;
  - `around`: every cell within `size` of the actor (no aim);
  - `line`: `size` cells in a straight line from the actor toward an aimed cell;
  - `cone`: the cells within `size` of the actor in a quarter turn centred on the aimed cell's direction.
- **Line of effect**: walls stop an area. A cell is in the area only when the area's origin (the burst's aimed cell,
  else the actor) sees it; a line stops at the first blocking cell. Fighters don't stop it.
- **Everyone in the area is a target**, allies included, the actor never; a big fighter (fighter-size) is caught
  once when any of its cells is in the area. An area with nobody in it is refused ("nobody in the area").
- **One attack, a defense each**: the actor rolls one attack (with the actor's own modifiers once); each target rolls
  its own defense against it (the roll `defense` per target, so a test scripts `{"attack": 7, "defense:B": 3,
  "defense:C": 9}`) with its own modifiers, cover and stance from the area's origin. Each target's margin decides
  hit, crit and `min_margin` tiers for that target. Damage is rolled once, on the first target hit, and dealt to each
  target hit (soft ground per target).
- **Steps per target hit**: `damage`, `condition` and `remove` on the target, `push` (away from the origin) and
  `heal` apply to each target hit, in the targets' order (nearest the origin first); steps on the actor apply once.
  Steps that need one partner — `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`,
  `compel`, `disarm`, `flee`, `close_in`, `dash`, `use_held` — are refused in an area action; so are `target_*`
  requirements and `range`. `throw_held` and `break_held` work for a burst (the object lands on the aimed cell).
- **Commands carry the aimed cell** (`aim`), the CLI takes `--aim X,Y`; nothing lingers on the cells.
- **New events**: `AreaStruck(actor, shape, origin, cells, caught)` before the per-target `Attacked`s; the narrator
  tells the area in one line ("Aida's sweep catches Bruno and Zoie; Marco ducks under it"), no digits.
- **The AI** values an area action as the sum, over everyone caught, of what that one-target attack would be worth
  (allies negative, foes positive), each computed exactly as today from the one attack and that target's defense.
- **Common content**: `sweep` (a common action: around 1, STR vs AGI), `lob_firebomb` (a burst of 1 thrown with a
  held molotov, beside `throw_firebomb`, which is unchanged), and a new large creature, the `drake`, with a
  `fire_breath` cone of 3.
- **Screens**: the fight screen aims an area action with the map cursor and shades the area, marking who would be
  caught (allies in a warning colour); the editor's action form gets `target: area` and the `area` fields.

## Capabilities

### New Capabilities

- `area-actions`: the `area` target and shapes, line of effect, who is caught, the one attack and the per-target
  defenses, the steps per target, what an area action refuses.

### Modified Capabilities

- `narration-output`: the area's line.
- `fight-ai`: the value of an area action.
- `fight-screen`: aiming and the area preview.
- `editor`: the action form's area fields.
- `resolve-cli`: `--aim`.
- `creatures`: the drake.

## Impact

- Engine: `schema.py` (`target: area`, `Area`, the validation of steps and requires in an area action), `resolve.py`
  (`area_cells()`, `caught()`, an `_resolve_area()` beside `_resolve_hit()` running the per-target slots, cover and
  darkness from the origin), `state.py` (`Command.aim`), `steps/` (each step's `in_area` allowed or refused,
  `StepCtx` per target), `events.py`, `narration.py`, `dice.py` (nothing new: one `attack`, `defense` per target),
  `ai.py` / `expect.py` (per-target expectations summed), `balance.py` (`scenario()` arranges an area: the defender
  in it, the aim; `analyze()` against that defender).
- Data: `data/common/actions/actions.json` (`sweep`, `lob_firebomb`), `data/common/creatures/` (`drake`), the skill's
  mirrors and `action_schema.md`, `tests/fixtures/data/`.
- UI: the fight screen's aiming and preview, the action details; the editor's action form.
- Docs: `docs/manual/actions.md` (an Area actions section, generated keys), `fight-screen.md`, `command-line.md`,
  `creatures.md`; `docs/dev/engine.md` and `docs/dev/ai.md`.
- Depends on `fighter-size` (footprints, `cells_of()`).
