## Why

A living world needs people who persist: the barman is there every time the party comes in, until the night they kill
him, and then he is never anywhere again. They need to say things that matter (a rumour, a job, a threat), and the
ones who sell things need their shelves to fill up again and prices of their own. NPC dialogue should also be
drivable by small LLMs later; that is only safe if what a line of dialogue *does* is a typed effect the rules check,
not prose.

Buying and selling itself is `trade`'s: a shopkeeper is an NPC with a pack and money, traded with in the trade panel.
This change adds the people, what they say, and what a shop needs on top of the panel.

## What Changes

- **NPCs are a world record**: a world gets `npcs`, each with a stable `id`, a `name`, a `sheet` or `creature`, a
  `home` (a place and either the scenario preset it stands in for, or a cell and a side), an optional `attitude`, an
  optional `dialogue` and an optional `shop`. When the party enters an NPC's home place, the NPC is there, in place of
  the preset it names (so the scenario still plays on its own with its plain preset).
- **World-wide fates**: what happens to an NPC (dead, gone, hostile to the party, joined the party) and what it
  carries are chronicle facts by NPC id (`npcs`), not per place. They supersede `peace-mode`'s per-place facts and
  `trade`'s per-place packs for NPCs; plain presets keep those.
- **World flags** in the chronicle (`flags`), set by dialogue; `arcs` later adds namespaces as a prefix on the same
  set.
- **Dialogue**: an NPC's `dialogue` is a tree that grows `peace-mode`'s greeting: nodes with the NPC's line and the
  player's choices. A choice can need flags (else hidden), items or money (else greyed out with the reason) and has
  typed **effects**: `set_flag`, `give` and `take` (items, money), `trade` (opens the trade panel with the NPC),
  `join` (the NPC joins the party), `start_fight`, `reveal_place` (lifts the fog over a place's entry), then goes to a
  node or ends the talk. The narrator tells what happened; the NPC's line is the NPC's own voice.
- **The dialogue provider** is an interface: `authored` (the tree) now; later an LLM that, given the NPC, the
  situation and the allowed effects, writes the line and picks among the same typed effects. The rules validate every
  reply before it is shown, and a talk entry records the outcome, so a chronicle replays without asking a provider
  again. The LLM provider itself is out of scope.
- **Shops**: an NPC's `shop` has a `markup` (sells at value times it, rounded up), a `discount` (buys at value times
  it, rounded down), base `money`, and a `stock` list whose entries are `daily` (refilled to their count at each new
  day, never above) or finite (sold is gone for good); the shop's money is back to its base each new day.
- **Prices settle on the net**: the trade panel shows a shop's prices, but the payment is computed once, on the net
  exchange, when the panel is confirmed: moving an item back and forth in one session costs nothing.
- **Haggling**: once per visit per shop, a WIT check (the named roll `haggle`) in the trade panel halves the gap
  between the shop's prices and the value for that visit; a miss leaves the prices as they are.
- **Editor**: NPCs in the world form (fields, home, shop with a one-line stock), dialogues in the JSON tab with a
  node outline and live lint.
- **Content**: Harbor County's barman and bouncer become NPCs; the barman has a short dialogue that sets a flag and
  reveals the back alley, and a shop with a daily drink and finite painkillers.

## Capabilities

### New Capabilities

- `npcs`: NPC records, their home, their world-wide fates and what they carry, joining the party.
- `dialogue`: trees, conditions, typed effects, the provider interface and its validation.
- `shops`: markup and discount, stock and restocking, haggling.

### Modified Capabilities

- `worlds`: the world's `npcs` and their checks; flag checks.
- `chronicles`: `flags`, `npcs` facts, the `talk` entry with its effects, the `haggle` entry, undo.
- `peace-mode`: talking to an NPC opens its dialogue; NPCs placed at their home.
- `trade`: shop prices, settlement on the net exchange, haggling in the panel.
- `editor`: the NPC section of the world form and the dialogue outline.

## Dependencies

`peace-mode` (merged), `money-and-loot` and `trade` (not merged yet: both must land first). Comes before `arcs`
(dialogue as quest hooks; `start_arc` is added there).

## Impact

- New `src/fights/engine/npcs.py` (records, home placement, fates, restock), `src/fights/engine/dialogue.py` (trees,
  conditions, effects, the provider interface, validation); `engine/world.py` (state `flags` and `npcs`, the `talk`
  and `haggle` entries, the load check), `engine/peace.py` (NPCs in the place, talking), `engine/trade.py` (shop
  prices, net settlement), `engine/schema.py`, `engine/balance.py` (lint), `engine/dice.py` (`haggle`).
- `src/fights/ui/fight/` (the talk screen grows into dialogue, the trade panel's prices and haggle key), the world
  screen (flags in the DM view), `src/fights/ui/editor/` (NPC section, dialogue outline).
- `data/settings/modern-city/` (Harbor County's NPCs).
- Docs: the manual's worlds, peace and trade pages, generated references; `docs/dev/scenarios.md`.
