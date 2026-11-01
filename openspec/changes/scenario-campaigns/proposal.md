## Why

A scenario is one fight, and a tournament is a bracket of strangers. Nothing tells a story across fights: the same
crew going from the alley to the warehouse to the rooftop, hurt from the last brawl, carrying what they picked up,
short of whoever didn't make it, and taking a different road depending on whether they won and what they did (let the
boss go, or not). Campaigns are that: a sequence of scenarios that branches on outcomes and on what happened.

## What Changes

- **Campaign files** in a new `data/campaigns/` folder (`<uuid4>.json`, found by name like tournaments): a `name`, a
  `briefing`, a `party` (how many fighters the player brings, and optionally a roster to choose from), the `start`
  step, `steps` (each a scenario by name or path, a briefing, the flags it sets, who joins, and an ordered `next`
  list), and `endings` (each a text and a result, win or lose).
- **A party, chosen at the start**: the player picks the starting party for the campaign's party slots (from the
  roster, else the fighters folder and common creatures); a step can add a fighter to the party when won (an ally who
  joins). Before each scenario the player picks, from the living party, who fills the scenario's slots on the party's
  side (party order is the default).
- **Carry over between steps**: every party fighter's status goes on: half max HP back and one wound healed (the
  tournament's partial recovery), stamina full, conditions gone, but **held objects and packs kept** (loot included,
  consumables with the uses they have left). A fighter who dies is gone for the rest of the campaign; a party with
  nobody left alive loses the campaign.
- **Flags**: a step sets named flags at its end, on its outcome (`win` / `lose`) or on what became of one of its
  presets (`alive`, `dead`, `fled`, by preset id). Flags only accumulate.
- **Branching**: a step's `next` is an ordered list of options, each with an optional `result` (win / lose) and
  optional `flags` (all set) and `not_flags` (none set); the first that matches goes to its step or ending. The lint
  requires every step to have a way on for a win and for a loss.
- **Playing a campaign**: `uv run fight --campaign NAME` (and the start menu's "New campaign") opens the campaign
  screen: the story so far, the party (HP, wounds, what they hold and carry), the next step's briefing; Enter plays it
  as a scenario fight ending at its outcome. The campaign's state is `campaign.json` in its folder beside a fight
  folder per step; `--resume` on the folder (and the start menu's Resume list) goes on.
- **The editor** gets a Campaigns section and form.

## Capabilities

### New Capabilities

- `campaigns`: campaign files and their lint, the party, carry over, flags and branching, the campaign state and resume,
  the campaign screen and the command line.

### Modified Capabilities

- `fight-screen`: the start menu's "New campaign" and campaigns in the Resume list; back to the menu after a campaign.
- `editor`: a Campaigns section and form.
- `user-docs`: the creators' and players' pages cover campaigns (`docs/manual/campaigns.md`).

## Impact

- Engine: a new `src/fights/engine/campaign.py` (load, lint through `balance.campaign_errors()`, `CampaignState`,
  `carry()` built on `tournament.recover()`, flags and `next_step()`), `schema.py` (`Campaign`, `Step`, `NextOption`,
  `FlagRule`, `Ending`), `paths.py` (`CAMPAIGNS`), `balance.py` (the lint), `objectives.py` (preset fates read from
  `ScenarioState`: `refs`, `fled`).
- UI: a new `src/fights/ui/fight/campaign.py` (the campaign screen, the party picker, a step's match on the fight
  screen), `src/fights/ui/fight/start.py` (New campaign, the resume entry), `fight.py` (`--campaign`, `--campaigns`,
  `--resume` on a campaign folder), `src/fights/ui/editor/campaigns.py` and the editor's tree.
- Data: one shipped campaign of three steps over shipped scenarios, `tests/fixtures/data/campaigns/`.
- Docs: `docs/manual/campaigns.md` (new), `README.md` of the manual, `playing.md`, `editor.md`, `command-line.md`;
  generated field reference; `docs/dev/scenarios.md` (a Campaigns section). Depends on `character-inventory` (packs).
