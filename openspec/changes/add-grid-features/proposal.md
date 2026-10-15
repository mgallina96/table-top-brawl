## Why

After `add-grid-movement` the room has walls and a door, but the rules still read them as scene-wide tags:
`wall_slam` and `press` work anywhere in a room with `wall`, `flee` anywhere in an `open` one, `bark_rub` anywhere
with a `tree`. Objects on the ground have no place, and nothing rewards teamwork in space. This change makes the map
matter. Plan: `next_features/14_grid_movement.md`.

## What Changes

- **Positional requirements**: `requires.self_near` / `target_near` (feature tags, on or next to a cell with the
  tag). **BREAKING (data)**: `wall_slam` and `press` move from `env_tag: wall` to `target_near: [wall]`, `bark_rub`
  from `env_tag: tree` to `self_near: [tree]`, `flee` from `env_tag: open` to `self_near: [exit]`. `env_tag` stays
  for scene-wide tags (`blinding`), and a map can carry scene `tags` merged with `--env`.
- **Objects on cells**: ground objects get `at: [x, y]`. Picking up needs the object on the actor's cell or next to
  it; a dropped object lands on the dropper's cell; a thrown one lands on the target's cell. Spawned objects need a
  cell (`spawn NAME --at X,Y`, the TUI picks one). Thrown objects reach `THROW_RANGE` (6) cells; a ranged object's
  `range_mod` may also key `far` (distance ≥ 6).
- **Flanking**: an attack gets +1 when an ally of the attacker who can act stands next to the defender, on the far
  side from the attacker (the opposite cell or its two neighbours). Reported `flanked_by`.
- **Drag**: new action field `drag: N` and common action `drag` (clinch, STR vs STR|AGI, cost 2, both creature
  types): on a hit the actor moves up to N cells to the chosen cell and the clinched defender follows into the cell
  behind them, clinch kept.
- **Charge**: new field `charge: true` on `tackle`, `ram`, `lunge`: when this turn's move covered 2+ cells in a
  straight line and ended next to the defender, +1 attack and +1 damage (`charged`).
- **Shove into a wall**: a push stopped by a blocking cell tagged `wall` leaves the defender `cornered` and raises
  `<name>:driven_back` (the feature's name goes to the narrator).
- **Throw landing**: `throw` puts the defender on a free cell next to the thrower (`land=`, else the first free one
  clockwise from behind the thrower), prone as today.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: flanking, drag, charge, pushes into walls, throw landing.
- `action-resolution`: positional requirements in legality; map scene tags.
- `objects`: objects have a cell; pick-up and drop by cell; throw range; `far` range modifier.
- `compulsion`: fleeing needs an exit nearby instead of an `open` scene.
- `data-validation`: the new fields and the migrated data.
- `balance-analysis`: scenarios place features, objects and exits.
- `editor`: the new fields.
- `resolve-cli`: `spawn --at`, objects listed with cells, `act --land`.

## Impact

- `resolve.py` (`near()`, `flank_bonus()`, drag, charge, landing, pool `at`), `schema.py` (requires keys, `drag`,
  `charge`, object `at`, map `tags`), `balance.py` (`scenario()`, `roll_bonuses()` with flanking), `editor.py`,
  `fight.py` (objects drawn on the map, object picker shows reachable ones, spawn asks for a cell).
- Common data migrated (5 actions + new `drag`) and mirrored to the skill's references; sheets using `env_tag`
  checked (none today besides the common pool).
- `objects.json` entries without `at` are placed at the arena centre's nearest free cell on load.
