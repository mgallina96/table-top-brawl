## Why

A living world needs people who persist: the barman is there every time the party comes in, until the night they kill
him, and then he never is again. They need to say things that matter (a rumour, a job, a threat), and some of them
sell things. NPC dialogue should also be drivable by small LLMs later; that is only safe if what a line of dialogue
*does* is a typed effect the rules check, not prose.

## What Changes

- **NPCs**: a world's people, each a sheet or creature with a stable id, a home place (where peace mode puts them), an
  attitude, an optional shop and an optional dialogue. Their fates (dead, fled, moved, hostile to the party) are
  chronicle facts by id; a place's scenario can name its NPCs instead of plain presets.
- **Dialogue**: an authored tree per NPC: nodes with the NPC's line and the player's choices. A choice can need flags,
  items or money, and has typed **effects**: `set_flag`, `give` / `take` (items, coins), `trade` (open the shop),
  `join` (into the party), `start_fight`, `reveal_place` (lift the fog over a place), `end`. The narrator reports what
  happened; the NPC's line is the NPC's own voice.
- **The dialogue provider** is an interface: the authored tree now; later an LLM that, given the NPC, the situation
  and the allowed effects, writes the line and picks among the same typed effects (out of scope here, but the
  interface is designed for it).
- **Shops**: an NPC's or a place's price list (buy and sell prices, stock with counts, a restock rule); buying and
  selling move coins and items between the party's packs and the stock; stock is a chronicle fact.
- **Editor**: NPCs in the world form, a dialogue tree editor, a shop form.

## Capabilities

### New Capabilities

- `npcs`: a world's persistent people and their fates.
- `dialogue`: trees, conditions, typed effects, the provider interface.
- `shops`: price lists, stock, trading.

### Modified Capabilities

- `worlds`, `chronicles`: NPCs and their facts; flags written by dialogue.
- `peace-mode`: talking opens the NPC's dialogue.
- `editor`: NPC, dialogue and shop forms.

## Dependencies

`peace-mode`, `money-and-loot`. Comes before `arcs` (dialogue as quest hooks).

## Open questions

- Flags: world-level flags now, or wait for `arcs`' namespaces? (Probably world flags here, arc namespaces later as a
  prefix.)
- Restock: per day on the clock, per visit, never?
- Haggling as a check (WIT), or fixed prices?
