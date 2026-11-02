## Why

`world-and-chronicle` lets a party walk a world's overworld maps on a clock, but nothing heals the party and nothing
happens on the road: the world is safe everywhere and HP only goes down. A world needs the two halves of travel in a
TTRPG: resting (a short rest and a long one, like D&D's) and the risk of the road, painted on the map so that where
the party camps and which way it goes are real choices.

## What Changes

- **Wait**: the party stays where it is for one map turn. On a half-day map, the first wait after a full sleep gives
  every living party fighter half their max HP back (the **short rest**); later waits only pass time.
- **Sleep**, pitched anywhere on a half-day overworld map: every living party fighter gets their HP and stamina back
  in full and loses their conditions, except their wounds (knockdowns and `wounded` stay: only actions and consumables
  heal them); the short rest is ready again; the clock goes to the next day's day half, from either half.
- **Long turns** (a map whose turn is longer than half a day, like a region map's week): every turn, a move or a wait,
  rolls for an encounter and includes the nights' full sleep, applied after the turn's encounter, if any. `sleep` is
  not offered there.
- **Risk**: an overworld map gets an optional painted `risk` layer, one digit per cell (`0` safe to `9`, a chance of
  ten times the digit in percent). Sleeping rolls the camp cell's risk; a long turn rolls the average risk of the cells
  the party stood on during it.
- **Encounter tables**: an overworld map gets a default `encounters` table and optional painted `areas`, each with its
  own name and table. An entry is a scenario with a `weight` and an optional `when` (`day` or `night`).
- **Encounters**: the whole living party fights the entry's scenario, each fighter placed at random in the scenario's
  new `party_zone`, awake. A sleep interrupted by an encounter is slept after a win; after a loss the party has a rough
  night: the clock moves on but nothing heals and the short rest isn't recharged.
- **Wounds** (knockdowns and `wounded`) heal only by actions and consumables: a new `mend` step takes knockdowns off
  (with an optional check, the roll `mend_check`) and drops `wounded` at none, at most once per fighter between two
  full sleeps (the status key `mended`, cleared by sleeping). Consumables get `use.mend`; the common pool gets a
  `first aid kit` and a `patch_up` action.
- **Action charges**: an action takes `charges`, spent each time it is played (hit or miss) and recharged by a full
  sleep in a world, at the start of a fight, and between campaign steps and tournament rounds, like D&D's spell
  slots. The lint warns about a heal with no limit (no charges, no consumable, not only for the downed), and Aria
  Calder's two heals get charges.
- **Using things on the map**: `use` lets a party fighter play a recovery action (patching up, a consumable from hand
  or pack, an action with charges; never an unlimited one) on themselves or a companion outside a fight, with no clock and no encounter roll.
- Named rolls `encounter`, `encounter_pick` and `camp_cell`, through the chronicle's seeded `Dice`.
- In a world, a fight gives no HP back afterwards: resting is the only healing (campaigns keep `carry()` unchanged).
- Narration: the chronicle tells waiting, resting, sleeping, an ambush, an encounter on the road and a rough night, in
  words with no digits.
- Editor: a risk layer and an area layer in the map form (digits paint risk; a heat overlay), the area legend with its
  encounter tables, the map's default table, and `party_zone` in the scenario form. The world screen's DM view shows
  the risk as heat.

## Capabilities

### New Capabilities

- `world-rest`: wait, the short rest, sleep, tending the party on the map (`use`), long turns' sleep, no healing between fights in a world.
- `world-encounters`: the risk layer, areas and encounter tables, the rolls, placing the party, interrupted sleep and
  its outcome, the lint, the DM view's heat overlay.

### Modified Capabilities

- `action-resolution`: the `mend` step; action `charges`.
- `data-validation`: the warning about unlimited healing.
- `objects`: `use.mend`, the first aid kit and `patch_up`.
- `scenarios`: a scenario takes a `party_zone`, where a random encounter places the party.
- `editor`: the map form's risk and area layers and encounter tables; the scenario form's `party_zone`.

## Dependencies

Builds on `world-and-chronicle`, which must land first. It needs from it:

- an overworld map's turn length in half-days, the clock as an integer of half-days (`day`/`night` from its parity),
  and the chronicle's command dispatch for a party command on an overworld map (this change adds `wait` and `sleep`);
- the chronicle's seeded `Dice` and its replayable command log;
- starting a fight from the chronicle on a scenario with the living party on one side, ending at its outcome, resuming
  it mid-fight, and the party's status after a fight (dead out for good, no position, conditions cleared except
  `wounded`) without any HP back;
- the chronicle's events and their narration (this change adds event types to them);
- the world screen's DM view (this change adds the risk overlay to it).

## Impact

- New `src/fights/engine/rest.py` (wait, sleep, the short rest, the risk of a cell or a path, picking an entry,
  placing the party); `src/fights/engine/dice.py` (`ROLLS`); `src/fights/engine/schema.py` (`risk`, `areas`,
  `encounters` on an overworld map, `party_zone` on a scenario); `src/fights/engine/balance.py` (lint); the chronicle
  module of `world-and-chronicle` (the commands, the pending rest, the events).
- `src/fights/ui/editor/` (map form layers, scenario form); the world screen (`world-and-chronicle`'s UI module) for
  the overlay and the keys.
- Docs: the manual's world, maps, scenarios and editor pages, the generated field and event references; `docs/dev/`
  (the pending rest, the averaging rule).
