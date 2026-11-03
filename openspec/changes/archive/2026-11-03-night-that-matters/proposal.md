## Why

The world's clock alternates day and night (`world-and-chronicle`), but today night only filters encounter tables
(`rest-and-risk`). Night should change how the party plays: it sees less on the road, shops shut, people in a place
are asleep or gone home, and a party that moves at night has an edge over those who sleep.

## What Changes

- **Less sight at night**: an overworld map gets an optional `night_sight` (default half its `sight`, rounded down,
  at least 1). On a half-day map, a move made at night and an arrival at night see only that far. Long-turn maps
  (a week a turn) have no night of their own and keep `sight`.
- **Shops shut at night**: a shop gets `hours` (`day`, the default; `night`; `always`). A closed shop's trade panel
  refuses with a line ("Vince has shut up shop for the night."); talking still works, and a dialogue's `trade` effect
  is greyed out with the same reason.
- **People at night**: a scenario preset (and an NPC record of `npcs-and-shops`) gets `night`: `present` (the
  default), `absent` (not in the place at night: gone home, nothing remembered against them) or `asleep` (there,
  prone, and can't be talked to or traded with until woken). Talking to a sleeper wakes them; any fight starting in
  the place wakes every sleeper, who starts it prone and dazed for a turn: the stealth edge of a party that comes at
  night.
- **Fights in the dark**: a fight that starts at night (a place entered at night, a peaceful place's brawl at night,
  an encounter during sleep) gets the scene tag `dark`. No combat rule reads it yet; actions can ask for it with
  `requires.env_tag: "dark"`, and the scenario lint knows it.
- **Narration**: "Night falls." and "Day breaks." when a move or a wait crosses into the night or the day; a closed
  shop's line; a sleeper waking. No digits, never "turn".
- **Roaming groups** (`roaming-encounters`, pending in parallel): if it is merged first, a group notices the party at
  night only within half its range (an optional task).

## Capabilities

### New Capabilities

- `night`: night sight, people at night (absent, asleep, waking), dark fights, the narrator's nightfall and daybreak.

### Modified Capabilities

- `shops` (from `npcs-and-shops`): opening hours.
- `worlds`: an overworld map's `night_sight` and its check.
- `scenarios`: a preset's `night` and its check; `dark` among the known scene tags.

## Dependencies

`world-and-chronicle`, `rest-and-risk`, `peace-mode` (merged); `npcs-and-shops` (pending: shops and NPC records).
Optional: `roaming-encounters` (pending).

## Impact

- `src/fights/engine/world.py` (sight by the clock, nightfall and daybreak words, the clock passed to a place's
  setup), `src/fights/engine/peace.py` (absent and asleep presets, waking), `src/fights/engine/schema.py`
  (`night_sight`, preset `night`, shop `hours`), `src/fights/engine/vocab.py` or the scene tag list (`dark`),
  `src/fights/engine/balance.py` (lint), the shops module of `npcs-and-shops` (hours).
- `src/fights/fight.py` / `src/fights/ui/fight/` (the `dark` tag on fights started at night, the sleeper's look on the
  map, the closed shop's refusal), the world screen (sight at night).
- `src/fights/ui/editor/` (the fields).
- Data: Harbor County's city map `night_sight`; The Lantern's regular `absent` at night, the barman `asleep` behind the
  bar; Vince's shop `day`.
- Docs: the manual's worlds, scenarios, shops and fight-screen pages, generated field references; `docs/dev/`.
