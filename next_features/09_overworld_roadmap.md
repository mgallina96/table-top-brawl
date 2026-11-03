# The overworld roadmap

The plan for turning the brawl resolver into a TTRPG-like game: settings, worlds of nested maps walked on a clock,
peaceful places, money, NPCs, arcs and DM tools. Every step is an OpenSpec change in `openspec/changes/`; this note
keeps the order, the decisions behind it, and the ideas that aren't changes yet.

## The order

| Wave | Change                                   | State                         | Needs                                   |
|------|------------------------------------------|-------------------------------|-----------------------------------------|
| 1    | `settings`, `bounded-path-fields`        | done (2026-11-02)             | -                                       |
| 2    | `world-and-chronicle`                    | done (2026-11-02)             | settings                                |
| 2    | `party-and-scenario-rating`              | done (2026-11-02)             | - (uses ai-stances)                     |
| 3    | `rest-and-risk`                          | done (2026-11-02)             | world-and-chronicle                     |
| 4    | `peace-mode`                             | done (2026-11-02)             | world-and-chronicle                     |
| 5    | `money-and-loot`                         | done (2026-11-03)             | world-and-chronicle, peace-mode         |
| 5    | `sibling-exits-and-zone-painting`        | done (2026-11-03)             | world-and-chronicle                     |
| 6    | `trade`                                  | done (2026-11-03)             | money-and-loot, peace-mode              |
| 6    | `roaming-encounters`                     | done (2026-11-03)             | rest-and-risk                           |
| 7    | `npcs-and-shops`                         | done (2026-11-03)             | peace-mode, money-and-loot, trade       |
| 8    | `arcs`                                   | done (2026-11-03)             | npcs-and-shops                          |
| 8    | `night-that-matters`                     | done (2026-11-03)             | npcs-and-shops (roaming optional)       |
| 9    | `dm-tools`                               | done (2026-11-03)             | all the above                           |
| 10   | `save-games`                             | done (2026-11-03)             | world-and-chronicle (after dm-tools)    |

Every change in the plan is built, merged and archived (2026-11-03): PRs #93 to #107. What each implementer
decided on its own is in its archived design.md, "What changed in practice".

## Decisions taken (2026-11-02)

- It is mainly a game to play; the narration still follows everything that happens.
- The overworld is a walkable grid, not a node map. Maps nest at different scales (a region where a turn is a week, a
  city where a turn is half a day, a location at fight scale with no clock); the scale only changes how fast time
  passes.
- Settings are whole libraries with inheritance (`extends`, `hide`); `data/` splits into `base` and `modern-city`.
  Several worlds per setting; a chronicle is a save of one world. The world is always read fresh, the chronicle keeps
  facts by id, so the DM can extend a world after play started.
- The party moves at the average speed of its members. Half-day maps alternate day and night; `sleep` (anywhere) heals
  fully, `wait` heals half once per sleep; wounds heal only by actions and consumables (`mend`, once per patient per
  sleep); action `charges` recharge with a sleep. Risk is painted on the map; on half-day maps only sleeping rolls for
  an encounter, on long-turn maps every turn does; an ambushed camp fights first, awake but placed at random, then
  sleeps.
- Money exists and is lootable.
- DMing: solo first (a DM key, a CLI), then a separate DM app for table play on the same chronicle.

## Ideas parked (not changes yet)

- **LLM-driven NPC dialogue**: on top of `npcs-and-shops`' typed effects; the LLM writes the line and picks among the
  allowed effects.
- **Encounter entries as creatures plus a map**, instead of a whole scenario.

## The autonomous run (decided 2026-11-02)

Every remaining change is written in full before the run, so it can execute without questions:

- An implementer that hits a design question picks the option closest to the design, records it in the change's
  design.md ("What changed in practice"), and keeps going; the final report lists every such decision.
- Changes run one after another, two at a time where they share no dependency and few files.
- Added to the plan from the parked ideas: `roaming-encounters`, `night-that-matters`,
  `sibling-exits-and-zone-painting`. LLM dialogue stays parked.

## Spec drift (fixed 2026-11-02)

- `openspec/specs/fight-screen/spec.md`, "The start menu": now lists "New campaign".
- `openspec/specs/user-docs/spec.md`: no longer mentions the Obsidian vault.
