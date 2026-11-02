## Why

In `world-and-chronicle`, entering a place plays its scenario as a fight at once. A TTRPG's places are mostly not
fights: a bar where people drink, a camp, a shop. The party should walk into a place, look around and talk, and a
fight should start only when someone starts it, on the same map, with everyone where they stood. `ai-stances`
(merged) already gives the NPCs the attitudes this needs: passive bystanders, defensive owners who only answer an
attack, and `provoked_by`, who attacked whom.

## What Changes

- A world's place can be **peaceful** (`peace: true` on the place, not the scenario, so the same scenario still plays
  as a straight fight in a campaign, an encounter or on its own). A peaceful place opens on the fight screen in a
  **peace state**: the scenario's map and fighters, no initiative and no turn order.
- **In peace** the player picks any party fighter and moves them freely, as often as they like (a free placement, no
  turn, no roll), and only peaceful actions are offered: move, talk, pick up, and the limited recovery actions the
  world map's `use` offers. NPCs stand where the scenario put them and don't act.
- **Talking**: a scenario preset can have a `greeting` (its line and up to a few choices, each ending the talk,
  leaving the place, or starting a fight). A party fighter next to that preset can talk to them.
- **Triggers into a fight**, on the same state and the same screen: a party fighter plays an opponent action on
  someone (the `F` key opens the full action list: picking a fight is a deliberate choice), a greeting's choice says
  so, or a party fighter steps into one of the scenario's `triggers` zones. Initiative is rolled for everyone present;
  an attack is played first as the opening blow; attitudes decide who joins and who runs.
- **Back to peace**: the fight calms down when nobody still standing on the map wants to fight the party (no
  aggressive or defensive fighter of another side is up and present); the party loses it when nobody of the party is
  up. Calm brings the place back to peace with everything as it ended; a loss ends the visit as a place's loss does
  today.
- **Leaving**: when a party fighter stands on an exit cell and no fight is on, `L` takes the whole party back to the
  overworld map. A peaceful place is never done: it can be visited again and again.
- **The chronicle keeps only what matters**: arriving, talking, picking something up, a fight starting, its end and
  leaving are entries; free walking is not (it is the place's fight folder's business, so a resume puts everyone
  back). The narrator tells those entries, in words with no digits and never "turn".
- **Light memory, per place**: the chronicle keeps each peaceful place's facts: the dead (never there again), the gone
  (who fled: gone from the place for good), the hostile (who the party attacked and who survived: aggressive on the
  next visit, and a place with a hostile NPC present opens straight into a fight), and the objects on the ground.
  Richer reactions are left to `npcs-and-shops`.
- Encounters (`rest-and-risk`) stay straight fights.
- Content: a peaceful place in Harbor County, a bar with a passive barman and a defensive bouncer.

## Capabilities

### New Capabilities

- `peace-mode`: the peace state, free movement, talking, triggers, the fight and the calm, leaving, the place's facts
  and their use on the next visit.

### Modified Capabilities

- `worlds`: a place's `peace` field and its checks.
- `chronicles`: the peaceful place's entries, their undo, the place facts, the load check of those facts.
- `scenarios`: a preset's `greeting`, the scenario's `triggers`, and their checks.
- `fight-screen`: the peace state of the fight screen.

## Dependencies

`world-and-chronicle`, `rest-and-risk` and `ai-stances` (all merged). Comes before `money-and-loot` and
`npcs-and-shops`, which build on it.

## Impact

- `src/fights/engine/world.py` (the new ops, place facts, `told()` words, the load check), a new
  `src/fights/engine/peace.py` (the peace rules: what is offered, triggers, calm, the facts of a visit),
  `src/fights/engine/schema.py` (place `peace`, preset `greeting`, scenario `triggers`), `balance.py` (lint).
- `src/fights/fight.py` and `src/fights/ui/fight/` (the peace state of the fight screen, `F`, `L`, talking),
  `src/fights/ui/fight/campaign.py` (a peaceful place's app), the world screen.
- `src/fights/ui/editor/` (the place's `peace`, the preset's greeting, trigger zones in the placer).
- `data/settings/modern-city/` (the bar, its scenario and its map entry).
- Docs: the manual's worlds, scenarios, fight screen and editor pages, generated references; `docs/dev/scenarios.md`.
