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
| 5    | `money-and-loot`                         | full artifacts                | world-and-chronicle, peace-mode         |
| 6    | `trade`                                  | full artifacts                | money-and-loot, peace-mode              |
| 7    | `npcs-and-shops`                         | proposal only                 | peace-mode, money-and-loot, trade       |
| 8    | `arcs`                                   | proposal only                 | world-and-chronicle, npcs-and-shops     |
| 9    | `dm-tools`                               | proposal only                 | rest-and-risk, party-and-scenario-rating|

A proposal-only change gets its design, specs and tasks (`/opsx:continue <name>`) when its turn comes: its open
questions are answered then.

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
- **Roaming encounters** visible on the world map (a patrol token that moves), instead of only rolled ones.
- **Night that matters** beyond encounter tables: shops closed, harder to see, stealth.
- **Exits between sibling maps** (a road from one city straight into the next): the map tree is strict for now.
- **Painting zones on the map** in the editor (entries, areas, party zones are typed as coordinates for now).
- **Encounter entries as creatures plus a map**, instead of a whole scenario.

## Spec drift to fix in passing

- `openspec/specs/fight-screen/spec.md`, "The start menu": doesn't list "New campaign".
- `openspec/specs/user-docs/spec.md`: still mentions the Obsidian vault.
