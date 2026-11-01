## Why

A fighter carries one thing: what is in their hand. A bandage, a spare knife or a flask means putting the weapon down,
so a sheet can't start with supplies and a weapon, and a scenario can't hand out loot worth keeping. An inventory is
the second step of the item track: consumables (archived as `consumable-objects`) become usable from a belt pouch,
and equipment (the next change) will be items in the pack that work by being carried.

## What Changes

- **A pack**: a fighter's status gains `pack`, a list of whole object records, carried but not in hand. A sheet's
  starting status may fill it; creatures that aren't humanoid carry none.
- **Weight and capacity**: an object gains an optional `weight` (at least 1); without one it weighs 1 if light, 8 if
  heavy, else 1 + its STR requirement, at least 2. The pack holds up to **2 × STR + 2**; the hand doesn't count. The
  limit is hard: stowing or picking up into the pack past it is refused, naming the weights.
- **Bulky things don't go in a pack**: a new tag `bulky` (chair, bar stool, water bucket, big stone, pool cue,
  basketball) can be held but never stowed, whatever it weighs.
- **Draw and stow**, cost 1 each: `draw` takes a pack item into the hand, stowing what was held in the same action
  (refused when that doesn't fit); `stow` puts the held object away. A new action `stash` (cost 1) picks an object up
  straight into the pack, so hands full of a weapon can still grab loot.
- **Consumables from the pack**: `use_packed` (self, cost 2) and `use_packed_on` (adjacent, cost 3) use a consumable
  from the pack, one more than from the hand; the `use_held` step learns `from: "pack"`.
- **Commands name a pack item** by its index in the actor's pack (`item`), as a pick-up names a ground index; the
  CLI gains `--item`. Throwing and shooting stay hand-only: draw first.
- **Down keeps the pack, death drops it**: going down, passing out or going prone drops only the hand, as now; dying
  drops every pack item on the fighter's cell, where anyone can pick it up.
- **New events**: `ItemStowed`, `ItemDrawn` and `PackDropped`, told by the narrator (no digits).
- **The AI** draws a better weapon, stows to free a hand for a grab, stashes loot worth keeping and uses consumables
  from the pack, with a small price on swapping so it doesn't swap back and forth.
- **Screens**: the fight screen shows the pack and its load ("pack: bandage, kitchen knife · 3/10") and lets the
  player pick the item for `draw` and `use_packed`; the editor's sheet form edits the starting pack and the object form
  gets `weight`.
- `fight.state` moves to a new version; older states load with empty packs.

## Capabilities

### New Capabilities

- `inventory`: the pack, weight and capacity, `bulky`, drawing, stowing, stashing, using from the pack, the pack on
  death.

### Modified Capabilities

- `objects`: the object record gains `weight`; the common objects gain the `bulky` tag where it fits; picking up
  learns the pack.
- `fight-state`: the status key `pack`, the new `fight.state` version and its migration; the command's `item`.
- `narration-output`: the words for the three new events.
- `fight-ai`: drawing, stowing, stashing and using from the pack.
- `fight-screen`: the pack on the fighter's line and the item picker.
- `editor`: the sheet form's pack, the object form's `weight`.
- `resolve-cli`: `--item`.

## Impact

- Engine: `schema.py` (`GameObject.weight`, the status's `pack`, params of the new steps and predicates, three
  events), `resolve.py` (`weight()`, `capacity()`, `pack_load()`, death drop in `settle()`, `STATE_VERSION`),
  `state.py` (`Command.item`), `session.py` (the migration), `steps/objects.py` (`draw`, `stow`, `pick_up` into the pack,
  `use_held` from the pack), `steps/requires.py` (`pack_tag`, `pack_not_empty`), `narration.py`, `ai.py`, `balance.py`
  (`scenario()` arranges a pack).
- Data: `data/common/objects/objects.json` (`bulky`), `data/common/actions/actions.json` (`draw`, `stow`, `stash`,
  `use_packed`, `use_packed_on`), the skill's mirrors and `action_schema.md`, `tests/fixtures/data/common/`.
- UI: the fight screen's fighter line, details and item picker; the editor's sheet and object forms.
- Docs: `docs/manual/objects.md` (an Inventory section), `characters.md`, `fight-screen.md`, `command-line.md`,
  `editor.md`; generated references; `docs/dev/engine.md`. AI snapshots refrozen if they move.
