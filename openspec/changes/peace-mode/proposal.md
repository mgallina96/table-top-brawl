## Why

In `world-and-chronicle`, entering a place plays its scenario as a fight at once. A TTRPG's places are mostly not
fights: a bar where people drink, a camp, a shop. The party should walk into a place, look around and talk, and a
fight should start only when someone starts it, on the same map, with everyone where they stood. `ai-stances`
(merged) already gives the NPCs the attitudes this needs: passive bystanders, defensive owners who only answer an
attack.

## What Changes

- A place can open in **peace mode**: its scenario's map and fighters, no initiative, no turns. The player moves each
  party fighter freely; NPCs stand where the scenario puts them (later: simple idle movement).
- **Talking**: a party fighter next to an NPC can talk to them. Until `npcs-and-shops` brings dialogue, an NPC has a
  short greeting and, optionally, a choice that starts a fight or ends the visit.
- **Triggers into a fight**, on the same state: a party fighter attacks someone (any opponent action), a dialogue
  choice says so, or a party fighter enters a zone marked as a trigger. Initiative is rolled for everyone present,
  sides as the scenario sets them, attitudes deciding who joins and who runs.
- **Back to peace**: when the fight reaches its outcome, the place returns to peace mode with the fight's results kept
  (the dead stay, the fled are gone), or the party leaves.
- **Leaving**: an exit cell takes the party back to the overworld map; the place's facts (who is dead, who fled, what
  lies on the ground) go into the chronicle, so the place is as the party left it next time.
- **Narration**: arriving, talking, a fight breaking out and calming down, in the narrator's words (no digits, never
  "turn").

## Capabilities

### New Capabilities

- `peace-mode`: free movement in a place, talking, triggers, the switch to a fight and back, the place's facts in the
  chronicle.

### Modified Capabilities

- `chronicles` (from `world-and-chronicle`): place state (the dead, the fled, objects on the ground) kept per place.
- `scenarios`: an NPC's greeting, trigger zones, whether a scenario opens in peace.
- `fight-screen`: the peace-mode screen (or the fight screen in a peace state).

## Dependencies

`world-and-chronicle` (places, the chronicle, the world screen); `ai-stances` (merged). Comes before
`money-and-loot` and `npcs-and-shops`, which build on it.

## Open questions

- A separate screen, or the fight screen with turns off? The fight screen already has the map, the roster and the
  log, so likely the latter.
- Is walking in peace mode logged in the chronicle (undo, replay), or only the facts at the end? The plan so far: only
  a fight opens a `Session`; peace-mode moves are chronicle entries.
- Does an NPC who saw a fight remember it (stays hostile, leaves the place for good)?
