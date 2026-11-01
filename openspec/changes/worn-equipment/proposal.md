## Why

Nothing a fighter carries works by being carried: a helmet, a leather jacket or a gas mask can only be swung or
thrown. Characters with armour, a lucky charm or brass knuckles have to fake it with stats, and a scenario can't hand
out gear that changes a fight. Equipment is the third step of the item track: consumables are used up, the pack
(`character-inventory`) carries things, and equipment is carried things that work while worn.

## What Changes

- **Equipment pieces**: an object tagged `equipment` has a `wear` record: its `slot` (`head`, `body`, `hands`, `feet`
  or `accessory`) and any of `stats` (bonuses or penalties, `{"AGI": -1}`), `soak` (damage taken off a hit by kind:
  `blunt`, `sharp`, `shot`, `fall`), `mods` (to-hit and defense terms by action category or `shot`), `immune`
  (conditions it stops) and `resist` (conditions it lets you resist with a check `{stat, dc}`). The schema keeps the
  tag and `wear` together.
- **Worn gear**: a fighter's status gains `worn`, a list of the pieces worn: one per slot, two accessories. A sheet's
  starting status may fill it. Worn pieces count toward the pack's load (`character-inventory`'s capacity).
- **The effects are rules, not bonuses on the side**:
  - stats: the rules read a fighter's stats with the worn bonuses (rolls, damage stats, checks, speed, capacity);
  - soak: a hit's damage of a kind is lowered after soft ground, never below 0 (`Soaked`); falls too;
  - mods: named parts of the attack and defense rolls ("leather jacket +1"), like cover and the stances;
  - immune and resist: every condition goes through `R.apply()`, which refuses an immune one (`Resisted`) and rolls
    a resist check (roll `gear_check`, `Checked`).
- **Putting it on and off**: common actions `wear` (a pack item into its slot) and `take_off` (a worn piece into the
  pack), cost 2, not in a clinch; refused while the slot is taken.
- **Lost only on death**: going down, prone, out cold or disarmed keeps what is worn; dying drops it with the pack.
- **Common equipment**: leather jacket, kevlar vest, motorcycle helmet, gas mask, work gloves, brass knuckles,
  steel-toe boots, lucky charm.
- **The AI** sees equipment through the same rolls, damage and conditions it already asks the rules about; it wears
  a better piece from the pack when no foe is near and never takes one off.
- **Screens**: the fight screen shows what is worn and names the pieces in the roll parts; the editor's object form
  edits `wear` and the sheet form the starting `worn`.
- `fight.state` moves up one version (`worn: []` for older states).

## Capabilities

### New Capabilities

- `equipment`: the `wear` record and its slots, worn gear in the status, stats, soak, roll mods, immunity and
  resistance, wearing and taking off, the load, death.

### Modified Capabilities

- `objects`: the common equipment pieces.
- `fight-state`: the status key `worn` and the new version.
- `narration-output`: the words for `Soaked`, `Resisted` and the two actions.
- `fight-ai`: equipment in the AI's odds and its choice to wear a piece.
- `fight-screen`: worn gear on the fighter's line and in the roll parts.
- `editor`: the object form's `wear`, the sheet form's `worn`.

## Impact

- Engine: `schema.py` (`Wear`, `GameObject.wear`, the status's `worn`, events), `state.py` (`Fighter["stats"]` with the
  worn bonuses), `resolve.py` (`worn_parts()` in `_defense_roll()` and the attack roll, `_soak()` after `_cushion()`
  and in falls, `apply()` with immunity and the resist check, `pack_load()` counting `worn`, death drop, `STATE_VERSION`),
  `session.py` (migration), `steps/objects.py` (`wear`, `take_off`), `dice.ROLLS` (`gear_check`), `narration.py`,
  `ai.py` / `expect.py` (condition chances, soak in damage distributions, the wear move), `balance.py` (sheet lint,
  `scenario()`).
- Data: `data/common/objects/objects.json`, `data/common/actions/actions.json`, the skill's mirrors and
  `action_schema.md`, `tests/fixtures/data/common/`.
- UI: the fight screen's fighter line and roll parts; the editor's object and sheet forms.
- Docs: `docs/manual/objects.md` (an Equipment section), `characters.md`, `rules.md`, `fight-screen.md`, `editor.md`;
  generated references; `docs/dev/engine.md`. AI snapshots refrozen if they move; ratings may change (no gate).
- Depends on `character-inventory` (the pack, `item`, the load) being merged.
