## Why

The strength rating (`src/fights/engine/rating.py`) answers one question: how hard does one character fight, as a
level against one reference opponent in a duel on the arena. The overworld plan (`world-and-chronicle`,
`rest-and-risk`) needs the questions a DM asks: how dangerous is this scenario for this party, as it is now; how
strong is this party; how strong is this scenario on its own; how many wolves make one person. None of them can be
answered today: ratings never play more than two fighters, never play a scenario (its map, objectives, waves,
presets), and the scenario rules only run inside the fight screen (`fight.py`), which needs Textual and a fight
folder on disk.

Four older changes (`add-pack-rating`, `add-roster-rating`, `tag-aware-rating`, `rate-with-scene-tags`, written
before V2 merged) each wanted a piece of this. They are folded in here, rewritten for V2, and their folders removed.

## What Changes

- **A headless scenario playout** in the engine (`engine/playout.py`): a scenario set up on a state value (no Session,
  no files: preset creatures spawned in memory), the party in the party side's slots (or in `party_zone` when
  `rest-and-risk` has landed), and played to its outcome with the AI on every side: initiative, rounds, waves,
  objectives, traps, lethality, attitudes once `ai-stances` lands, a round limit (a draw). The fight screen's scenario
  setup and wave arrival move their placement rules into the engine, so the screen and the playout agree.
- **Group fights for ratings**: `skirmish()`, two sides of any size on the arena; `duel()` and every single rating
  stay byte for byte as they are.
- **Difficulty of a scenario for a party**: `difficulty()` plays fixed-seed runs in parallel workers and reports the
  party's score (wins, draws as half), win share, expected party deaths, knockdowns, HP left, rounds, a band
  (`trivial`, `easy`, `hard`, `deadly`) with the band range the score's uncertainty allows, and a per-fighter
  breakdown for both sides (down, dead, out cold and fled shares, HP left, knockdowns, damage dealt and taken, the
  actions used). The party is taken fresh or **as it is** (statuses given: a campaign's carried statuses now, a
  chronicle's later). An encounter table rates as the weighted average of its entries (`table_difficulty()`), ready
  for `dm-tools`' danger overlay.
- **One absolute scale, "level for N fighters"**: a party's level (the level of a same-size baseline party it ties
  with on the arena), a scenario's level (the level at which a baseline party filling its party slots wins it half
  the time), a creature's pack figure (how many of it fight like one level-5 person), and a quick comparison of a
  party's level with a scenario's, without simulating.
- **Refinements of the single rating, kept from the old changes**: a roster comparison ("beats 7 of 12"), the report
  of own actions the reference opponent can never be the target of (tags, type, size), an optional tag-matched ladder,
  and rating on a given map and with scene tags (`--map`, `--env`; the arena and no tags stay the default).
- **Progressive results**: every new rating reports after each batch of runs (a rough answer in seconds, then
  sharper), stops on request, and gives the same final result for any number of jobs.
- **Surfaces**: `fights-rating` gets `--party`, `--party-status`, `--scenario`, `--side`, `--size`, `--pack`,
  `--roster`, `--match-tags`, `--map`, `--env` and `--quick`. The editor's scenario form gets a difficulty panel (the
  scenario's level, and its difficulty for a party typed in); the strength panel gets the gated-actions report, the
  roster line for sheets and the pack figure for creatures.

## Capabilities

### New Capabilities

- `encounter-difficulty`: the headless scenario playout, the difficulty of a scenario for a party (fresh or as it
  is), bands, the per-fighter breakdown, encounter tables, progressive results.

### Modified Capabilities

- `strength-rating`: group fights, the party level, the scenario level, the pack figure, the quick comparison, the
  roster comparison, gated actions, the tag-matched ladder, map and scene tags; the command line's new options.
- `editor`: the scenario form's difficulty panel; the strength panel's gated actions, roster line and pack figure.

## Dependencies

- None required. Uses `ai-stances`' attitudes when present (the playout passes them as the fight screen does) and
  `rest-and-risk`'s `party_zone` when present (the whole party placed in it); each is a small follow-up task if this
  lands first. `world-and-chronicle`'s chronicle statuses feed `--party-status` once it exists; until then a campaign
  folder does.
- Supersedes `add-pack-rating`, `add-roster-rating`, `tag-aware-rating` and `rate-with-scene-tags` (removed).

## Impact

- New `src/fights/engine/playout.py` (scenario setup on a state, the playout loop, `skirmish()`) and
  `src/fights/engine/difficulty.py` (runs, bands, breakdown, tables, the scenario and party levels, the pack figure,
  the quick comparison); `src/fights/engine/rating.py` (the ladder walk takes a rung function; roster, gated report,
  matched tags, map and env; the CLI); `src/fights/fight.py` (scenario setup and waves use the engine's placement).
- `src/fights/ui/editor/` (the scenario form's panel, the strength panel's lines).
- Docs: `docs/manual/characters.md` (the rating's new lines and options), `scenarios.md` (difficulty and level),
  `editor.md`, `command-line.md`; `docs/dev/ai.md` (the rating section) and `docs/dev/scenarios.md` (the playout).
- The frozen AI snapshots and every existing rating number stay unchanged.
