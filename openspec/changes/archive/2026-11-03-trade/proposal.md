## Why

`money-and-loot` gives the party money and stacks, but nothing to do with them: no way to hand a bandage to a
companion, to buy painkillers from the barman or to sell a looted knife. One generic exchange covers all three: two
inventories side by side, things moved from one to the other, free between companions and priced with anyone else.
It is also what shops need (`npcs-and-shops`): a shopkeeper is an NPC with a pack and money.

## What Changes

- **Objects get a `value`** (a whole number in the setting's currency, per unit of a stack; absent: worthless).
  `base`'s common objects get values; `modern-city` uses the same numbers, read as dollars.
- **Trade**: a party fighter trades with another party fighter, or with a non-hostile NPC, in a **trade panel**: the
  two inventories side by side (the held object and the pack; money shown as an amount), each item movable to the
  other side, part of a stack by asking how many.
  - Between party fighters it is free: that is giving. Money moves like any stack.
  - With anyone else, taking an item pays its value to them, and giving one is paid its value by them. An item the
    payer can't afford is greyed out and doesn't move; so is an item that wouldn't fit the receiving pack. Money
    itself only moves as payment.
  - The panel settles when it closes (Enter); Escape puts everything back.
- **Where**: in peace, with someone up at striking or clinch distance (both humanoid); on the world map, between
  living party fighters wherever they stand. Never in a fight, and the AI never trades.
- **Non-hostile**: up, not one of the place's `hostile` presets, and with an attitude other than aggressive.
- **Presets can carry their own stock**: a scenario preset takes a `pack` that replaces its sheet's or creature's
  starting pack, so the barman can stand behind the bar with drinks and money.
- **The place remembers what its people carry**: peace-mode's place facts keep each remaining preset's held object and
  pack, so a bought bottle is gone from the barman's shelf next visit and the money paid is in his pocket.
- **The chronicle** gets one `trade` entry per closed panel (the net exchange), told by the narrator in words with no
  digits ("Aida Grassi buys painkillers from the barman."); undo takes the whole trade back.
- **Content**: values on base's common objects; The Lantern's barman sells drinks and painkillers and has money.

## Capabilities

### New Capabilities

- `trade`: values, who can trade with whom, the trade panel, prices and what can't move, the settlement.

### Modified Capabilities

- `objects`: an object's `value`.
- `scenarios`: a preset's `pack`.
- `peace-mode`: trading in peace; the place remembers its presets' packs.
- `chronicles`: the `trade` entry, its words and its undo; trading on the world map.

## Dependencies

`money-and-loot` (money, stacks, the currency) must land first; builds on `peace-mode`, `world-and-chronicle` and
`ai-stances` (merged). Comes before `npcs-and-shops`, whose shops trade through it.

## Impact

- New `src/fights/engine/trade.py` (pure: who can trade, prices, what can move, applying an exchange to two statuses);
  `src/fights/engine/schema.py` (`value` on objects, `pack` on presets); `balance.py` (lint); `session.py` (a `trade`
  op in the fight log, replayed and undone); `src/fights/engine/peace.py` (offered trade partners, presets' packs in
  the facts and the setup); `src/fights/engine/world.py` (the `trade` entry, its words, undo, the world-map trade).
- New `src/fights/ui/fight/trade.py` (the trade panel, a Textual screen used by the peaceful place and the world
  screen); `src/fights/ui/fight/peace.py` and the world screen (the key); the editor (the `value` field, a preset's
  pack).
- Data: values in `data/settings/base/common/objects/` (mirrored into the skill's `references/common_objects/`);
  The Lantern's barman preset in `data/settings/modern-city/`.
- Docs: the manual's objects, worlds and fight-screen pages and generated references; `docs/dev/scenarios.md`.
