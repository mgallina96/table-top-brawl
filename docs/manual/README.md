# The Brawl manual

Brawl resolves fights for fiction with dice: one action at a time, on a grid map, between characters kept as JSON
sheets. You can play a fight on the fight screen (`fight.py`), a knockout tournament of them or a campaign that takes
one crew through a string of them, let the AI play some fighters or all of them, and turn each turn's narrator line into
prose. You can also make your own characters, moves, creatures, maps, scenarios, tournaments and campaigns.

New here? Start with [Getting started](getting-started.md).

## I want to play

1. [Getting started](getting-started.md): install, the start menu, your first scenario, your first free fight.
2. [Playing a fight](playing.md): the start menu, the scenario picker, slots, placement, the map picker, taking a turn, how a fight
   ends, saving and resuming, your saves on another machine.
3. [The fight screen](fight-screen.md): the roster, the map pane, the turn panel, the details, the log.
4. [The map in play](map.md): moving, previews, overlays, the overview, the big map, motion.
5. [The AI](ai.md): suggestions, fighters the AI plays, sides, lethality, speed, pausing.
6. [Tournaments](tournaments.md): knockout tournaments, the bracket screen, matches, resuming.
7. [Campaigns](campaigns.md): a party through a string of scenarios, what it carries from one to the next, resuming.
8. [Worlds](worlds.md): a party walking a world's maps, the clock, places to fight in, the DM view, chronicles.
9. [Running a world as its DM](dm.md): the DM menu, hidden notes, the danger overlay, editing during play, the DM's
   second seat, `fights-world`.
10. [How the rules work](rules.md): rolls, damage, conditions, stances, grappling, compulsion, down and dead.
11. [Keys](keys.md): every key of the fight screen and the editor.

## I want to make things

1. [Characters](characters.md): sheets, stats and tiers, the `brawl-character` skill, the strength rating.
2. [Actions](actions.md): categories, costs, rolls, requirements, effects; every field.
3. [Objects](objects.md): weapons and junk, the ground.
4. [Creatures](creatures.md): creature templates, spawning, traps that fight.
5. [Maps](maps.md): map files, terrain, traps, lights, tiles and tilesets.
6. [Scenarios](scenarios.md): presets, slots, zones, objectives, waves.
7. [Tournaments](tournaments.md#writing-one): tournament files and which scenarios can be a round.
8. [Campaigns](campaigns.md#making-one): campaign files, flags and branching, the checks.
9. [Worlds](worlds.md#making-one): world files, overworld maps, entries, exits and places, the checks.
10. [The editor](editor.md): editing all of the above, with checks and balance figures.
11. [Settings](settings.md): libraries of content that build on each other (Base, Modern City), and choosing one.
12. [The command line](command-line.md): `python -m fights.engine.resolve`, for narrators who drive fights themselves.

[How the rules work](rules.md) and [Keys](keys.md) are for both: players want to know why a blow missed, and
creators need the rules to write actions.

The screenshots in this manual are taken in the browser by `docs/manual/screenshots.py`; the key and field references are generated
by `docs/manual/generate.py`. Both are described in `docs/dev/testing.md`.
