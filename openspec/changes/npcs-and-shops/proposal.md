## Why

A living world needs people who persist: the barman is there every time the party comes in, until the night they kill
him, and then he never is again. They need to say things that matter (a rumour, a job, a threat), and the ones who
sell things need their shelves to fill up again. NPC dialogue should also be drivable by small LLMs later; that is only
safe if what a line of dialogue *does* is a typed effect the rules check, not prose.

Buying and selling itself is `trade`'s: a shopkeeper is an NPC with a pack and money, traded with in the trade panel
at symmetric prices. This change adds what a shop needs on top of that, and the people around it.

## What Changes

- **NPCs**: a world's people, each a sheet or creature with a stable id, a home place (where peace mode puts them), an
  attitude, an optional shop and an optional dialogue. Their fates (dead, fled, moved, hostile to the party) and what
  they carry are chronicle facts by id, across places, not only per place as `peace-mode` and `trade` keep them today;
  a place's scenario can name its NPCs instead of plain presets.
- **Dialogue**: an authored tree per NPC, growing `peace-mode`'s greeting: nodes with the NPC's line and the player's
  choices. A choice can need flags, items or money, and has typed **effects**: `set_flag`, `give` / `take` (items,
  money), `trade` (opens the `trade` panel with that NPC), `join` (into the party), `start_fight`, `reveal_place`
  (lift the fog over a place), `end`. The narrator reports what happened; the NPC's line is the NPC's own voice.
- **The dialogue provider** is an interface: the authored tree now; later an LLM that, given the NPC, the situation
  and the allowed effects, writes the line and picks among the same typed effects (out of scope here, but the
  interface is designed for it).
- **Shops**: an NPC marked as a shopkeeper restocks: a stock list (items, counts) and a restock rule refill their pack
  and money on the clock; prices may differ from `value` (a markup on selling, a discount on buying).
- **Editor**: NPCs in the world form, a dialogue tree editor, a shop's stock form.

## Capabilities

### New Capabilities

- `npcs`: a world's persistent people, their fates and what they carry.
- `dialogue`: trees, conditions, typed effects, the provider interface.
- `shops`: stock, restocking, markups.

### Modified Capabilities

- `worlds`, `chronicles`: NPCs and their facts; flags written by dialogue.
- `peace-mode`: talking opens the NPC's dialogue (the greeting becomes its first node).
- `trade`: a shopkeeper's prices (markup and discount); a dialogue's `trade` effect opens the panel.
- `editor`: NPC, dialogue and shop forms.

## Dependencies

`peace-mode` (merged), `money-and-loot`, `trade`. Comes before `arcs` (dialogue as quest hooks).

## Open questions

- Flags: world-level flags now, or wait for `arcs`' namespaces? (Probably world flags here, arc namespaces later as a
  prefix.)
- Restock: per day on the clock, per visit, never?
- Haggling as a check (WIT) that moves the markup, or fixed prices?
- Are NPCs a new kind of record in the world, or scenario presets with a world-wide id?
