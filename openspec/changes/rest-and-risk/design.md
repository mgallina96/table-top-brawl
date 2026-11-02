## Context

`world-and-chronicle` gives a world: a tree of overworld maps, each with a turn length in half-days (a city's half
day, a region's week), a chronicle (a command log plus a state, played with one seeded `Dice`) and a clock counted in
half-days (`n // 2 + 1` is the day, an odd `n` is night). The party walks an overworld map as one token, at the
average speed of its living fighters, and entering a location plays its scenario.

What exists to build on:

- **Recovery between fights**: `tournament.recover()` (half max HP back, one knockdown healed, full stamina, no
  conditions but `wounded`) and `campaign.carry()` on top of it (the held object kept). Campaigns heal between steps;
  a world must not, or resting means nothing.
- **Named rolls** (`dice.ROLLS`): every roll has a purpose, a seeded `Dice` replays, and tests script by name.
- **Map rows and zones**: maps are rows of glyphs with a legend; scenarios have zones `[x1, y1, x2, y2(, z)]` for
  slots. A layer of rows of the map's size is a known shape (`levels`).
- **Campaign steps' result**: `campaign.step_result()` (the party's side wins, or another side loses a `protect`, is a
  win; anything else a loss).

## Goals / Non-Goals

**Goals:**

- A short rest (wait) and a long rest (sleep) with the rules the user set, the clock moving as they say.
- Risk painted per cell, encounter tables painted per area, so the camp spot and the road are tactical choices.
- Encounters that are ordinary scenario fights from the chronicle, deterministic under the chronicle's seed.
- The DM sees the risk.

**Non-Goals:**

- Encounters built from creatures and a map without a scenario (an entry is a scenario; a creature-list entry can come
  later, it needs foe placement rules).
- Roaming encounter tokens visible on the map, a watch or guard rota, sleeping fighters as a fight condition (the party
  wakes and fights awake, as decided).
- Night doing anything else (light, shops): night only filters encounter entries here.
- Loot after an encounter (`money-and-loot`), avoiding or fleeing an encounter before it starts.
- Rest inside a location (peace mode has no clock).

## Decisions

**Short and long maps by turn length, no flag.** A map whose turn is one half-day is a *short-turn* map; a turn
longer than that is a *long turn*. A long turn spans at least one night, so it must include the sleep, or a party
crossing a region would never heal; a short turn spans none, so sleeping is the player's choice. *Alternative:* a
`travel: true` flag on the map. Rejected: the turn length already says it, and a flag could contradict it (a two-day
turn without sleep).

| | short-turn map (half a day) | long-turn map (more) |
|---|---|---|
| move | +1 half, no roll | + the turn, roll (average risk of the cells stood on), then the nights' sleep |
| wait | +1 half, short rest if ready, no roll | + the turn, roll (risk of the cell), then the nights' sleep |
| sleep | roll (camp cell's risk), then sleep, clock to the next day half | not offered ("a long turn sleeps already") |

**The short rest is one flag on the party**, `short_rest` in the chronicle state: true at the start and after every
full sleep, cleared by the wait that uses it. A wait while it's false passes time only. Half max HP is rounded down,
never above the max, given to every living party fighter (a fighter at 0 or below comes back up by that much too: the
fight already floored them at what the chronicle keeps).

**Sleep's effects** are `tournament.recover()`'s shape with everything in full and no wound healed: HP to max, stamina
to max, no conditions but `wounded`, knockdowns as they are, the transient keys (`RESET_KEYS`) gone. A function
`rest.slept(status)` beside `recover()`, so the wound rule has one home (`KEPT_WOUND`). The clock goes to
`2 * (n // 2 + 1)`: the next day's day half from either half.

**Risk: one digit per cell.** `risk` is rows of the map's size, `0`-`9` or `.` (= `0`); the chance is ten times the
digit in percent. A digit per cell paints with the existing painter (a glyph per cell) and reads at a glance in the
file. *Alternative:* zones with a percentage. Rejected: overlapping zones need a rule, and the user wants to paint.
Ten steps are coarse at the low end (no 5%); a finer scale can come with a legend later without breaking files.

**A long turn rolls the average of the cells stood on**, rounded half up to a whole percent: for a move, each cell
entered (not the cell it started from, which the previous turn counted); for a wait, the cell. A turn is a fixed span
of time, so the average is the share of that time spent on each kind of ground. *Alternatives:* the highest risk on
the path (one bad cell would decide a week; a road past the swamp would be as bad as through it), or one roll per cell
(a faster party crosses more cells in the same week and would meet more trouble, the opposite of what speed is for).

**One roll, then one pick.** `encounter` is `1d100`; at or under the chance, an encounter. `encounter_pick` is
`1d<total weight>` over the table's entries left by the time filter, in file order. A filter that leaves nothing means
no encounter, but the `encounter` roll is still drawn, so the dice don't shift with the table (the lint warns about
the empty case). The table is the painted area's at the cell (for a sleep, the camp cell; for a long move, the cell the
party ends on), else the map's default.

**Time of an encounter**: a sleep's encounter is at night whatever the half the party lay down in; a long turn's is at
the half the clock shows when the turn starts (a week turn ends on the half it started on).

**`party_zone` on the scenario, everyone placed by a roll.** An encounter is a scenario like any other, with a new
optional `party_zone` `[x1, y1, x2, y2(, z)]`: the whole living party joins on the side of the scenario's first slot,
and, in party order, each fighter takes a free standable cell of the zone picked by `camp_cell` (`1d<free cells>`,
cells in row order: y, then x). Its slots are only there to name the side; the slot screen isn't shown. Used for both
an ambushed camp and an encounter on the road: "awake but placed randomly". *Alternative:* the slots' own zones in
party order. Rejected: the party size isn't the scenario's slot count, and random placement is what makes an ambush.

**The pending rest.** Between the encounter roll and the end of its fight, the chronicle keeps `pending`
`{"kind": "sleep" | "turn", "encounter": {...}}`: a resume mid-fight still owes the sleep. At the fight's outcome:

| result | sleep (short-turn map) | long turn |
|---|---|---|
| win | slept, short rest ready, clock to the next day half | the nights' sleep applies, the turn's time already counted |
| loss (fled, down, or the other side won) | rough night: clock to the next day half, no heal, short rest as it was | no sleep this turn |
| nobody alive | the chronicle's party lost | the same |

A loss is any non-win as `campaign.step_result()` reads it, fleeing included: the party survived the night but didn't
rest. The party stays on the cell it camped on (or reached). *Alternative:* sleep after any outcome. Rejected: the
risk would cost nothing but the fight.

**Order inside a long move**: move to the destination, advance the clock by the turn, roll, fight if any, then the
sleep (on a win or no encounter). A long wait: the same without the move.

**Where the code goes.** `src/fights/engine/rest.py`, pure functions over plain dicts: `slept()`, `short_rest()`,
`cell_risk()`, `path_risk()`, `table_at()`, `pick()`, `camp_cells()`. The chronicle (from `world-and-chronicle`)
dispatches the `wait` and `sleep` commands to it and holds `short_rest` and `pending`. The editor and the world screen
only draw the layers.

**Events.** The chronicle's events get `Waited`, `ShortRest`, `Slept`, `Ambushed` (an encounter while sleeping),
`Encountered` (on a long turn), `RoughNight`, following the chronicle's event recipe. Their words have no digit and
never say "turn": "The party waits.", "The party catches its breath.", "The party makes camp and sleeps till
morning.", "Shapes close in on the camp in the dark: the party is up and fighting.", "Trouble finds the party on the
way (<area name>).", "Nobody gets any sleep that night."

**Wounds: a `mend` step, once per sleep.** Sleep never heals knockdowns (the user's rule: only actions and
consumables do), and nothing in the rules could: `remove` of `wounded` drops a marker with no penalty of its own,
while the real cost is the `knockdowns` count (-1 attack and defense each, `resolve.mods()`), which only
`tournament.recover()` and `campaign.carry()` lower, outside the rules. So a new step, `mend` (`wounds`, an optional
`check` rolled as `mend_check`), takes knockdowns off and drops `wounded` at zero, the same rule `KEPT_WOUND`
encodes. Consumables get `use.mend`, applied by `use_held`. The limit is a status key `mended`: one successful mending
per fighter between two full sleeps, whatever the source, cleared by a sleep (`rest.slept()` drops it). *Alternatives:*
a clock cost per use on the map (rejected: time is nearly free today, so it would be no limit), or a limit only on the
free action (rejected: two rules where one does). Mending is legal in a fight too (cost 2, a hand at reach): it is
expensive there, and the key keeps it from undoing a fight's knockdowns more than once. It follows the new-step,
new-event and new-status-key recipes of `docs/dev/engine.md`, and `balance.scenario()` learns to give the target a
knockdown.

**Action charges close the healing loopholes.** Two holes: an unlimited heal (Aria Calder's `field_dressing` and
`full_patch_up`) played on the map heals the party to full for free, and inside a won fight the party can stall,
healing while the last foe is down but the outcome hasn't come. `charges` (spent on play, hit or miss, like a spell
slot) caps both, and is general: a once-per-rest signature move uses the same field. The count is a status key
(`charges_used`), so it travels with every save the way HP does. They come back wherever the mode already rests:
`rest.slept()`, `campaign.carry()`, `tournament.recover()`, and a fresh status at a fight's start. The map's `use`
offers only *limited* actions (charges, a consumable, or `target_has: down` like `help`), so an old sheet can't break a
world before its author adds charges; the lint warns until they do. `mended` stays beside charges: charges limit the
healer, `mended` the patient, and `patch_up` is common, so charges alone would let a party of four mend four wounds a
night. *Alternative:* limits only outside fights (rejected: the stall in a won fight stays open).

**Using things on the map.** `use` is a chronicle command: a living party fighter plays a `recovery` action (a free
one like `patch_up`, or `use_item`/`use_item_on` with a consumable from hand or pack) on themselves or another living
party fighter. It runs through `R.resolve()` on a throwaway state of the party alone (no map, everyone adjacent, cost
and stamina not spent), with the chronicle's `Dice`; the statuses and packs that come out are written back as facts.
No clock, no encounter roll. Only `recovery` actions are offered: the category already says "this helps".

## Risks / Trade-offs

- [Mending in a fight could trivialise knockdowns] → once per sleep per fighter, cost 2, a WIT check for the free
  action; a fight's AI scores it from the step's `expected()` like any heal.

- [The world-and-chronicle interfaces aren't written yet] → the dependencies are listed in the proposal; the
  implementer reads that change's final design and renames this change's hooks to match before starting.
- [Ten risk steps are coarse] → good enough to paint safe/unsafe; a legend for finer values can be added later.
- [A party of six needs six free cells in the zone] → the lint refuses a `party_zone` with fewer than six free
  standable cells (no preset on them) in a scenario used as an encounter.
- [A long turn without an encounter table but with risk would roll into nothing] → the lint refuses risk on a cell
  with no table.

## What changed in practice

- **The hooks, renamed to the code that landed (task 0.1).** The chronicle is `engine/world.py`'s `Chronicle`; its
  commands are entries `{seq, op, by, ..., rolls}` dispatched by `why_not()` and `apply()`, the clock is the state's
  integer `clock`, a place's fight is `StepRun`'s `PlaceStep` built by `fight_app()` / `resumed_app()` in
  `ui/fight/campaign.py`, and the DM view is the world screen's `D`. A map's turn length is the world file's `turn`;
  `world.settle()` already gave no HP back after a fight, so "no healing between fights" needed only a test.
- **There are no chronicle events.** The chronicle has no event registry (its log is its entries), so `Waited`,
  `ShortRest`, `Slept`, `Ambushed`, `Encountered` and `RoughNight` became the words of `world.told()` / `narration()`
  (`world.TOLD`), read from the entries: the world screen's log prints them under each entry.
- **A rolled command writes its facts.** "The chronicle's seeded `Dice`" didn't exist yet: `Chronicle.next_dice()` is
  the seed's `Dice` for each entry's number (a test sets `chron.dice`), and `Chronicle.plan()` resolves a `wait`,
  `sleep`, `use` or long-turn `move` before it is written, so the entry carries the statuses after it and the
  encounter met (scenario, area, time, side, each fighter's cell), with the rolls. `apply()` copies those facts and
  never rerolls: a replay against an edited table or a deleted scenario tells the same story.
- **An encounter is the place in progress.** `current` gets `kind: encounter` (no place id, its own folder
  `encounter<N>`, the scenario and the rolled cells) and the owed rest is `pending`; the encounter's outcome is the
  ordinary `place_result`. The load check leaves an encounter alone, undo refuses an entry that met one, and the
  world screen's loop opens the encounter (`encounter_app()`, the scenario's slots replaced by one per fighter at its
  cell) or resumes it before anything else. Undo now covers `wait`, `sleep` and `use` too.
- **Long-turn moves now roll**, so the chronicles spec's "A move is logged" line on the region carries its roll and
  the nights' sleep: the change adds a chronicles delta (MODIFIED "Commands and the log", "Replay and undo", "The
  clock"). Moves logged before this change (no `encounter` key) replay as they were, with no sleep.
- **A `mend` is limited by itself.** The lint warns about an unlimited `heal` only (no charges, no `use_held`, not
  `target_has: down`), and the map's `use` offers a mend-only action like `patch_up`: its limit is the patient's
  `mended`, as the design's "charges limit the healer, `mended` the patient" says. Without this the common `patch_up`
  would be warned about and never usable on the map, against the "Tomorrow, then" scenario.
- **A rest also clears `mended`** in `tournament.recover()` (and so `campaign.carry()`), beside the charges: otherwise
  a campaign fighter mended once could never be mended again (campaigns have no sleep).
- **Party zones in playouts** (the follow-up `party-and-scenario-rating` left): `playout.setup()` places the party in
  a scenario's `party_zone` with `camp_cell` from the run's dice (`difficulty.run_task()` rolls the placement first),
  added as an encounter-difficulty requirement. The shipped Dogs in the Alley and Wolves in the Park got party zones
  (their slots' zones), and Harbor County's maps a risk layer and tables (the city's back streets and park side as
  areas, the wolves only at night; the county riskier in the woods and hills).
- **The editor's tables are a line of text** ("Dogs in the Alley x2 night; Road Ambush", `ui/editor/layers.py`), saved
  by scenario file; an encounter entry's scenario is found by name, stem or file name (`rest.find_scenario()`).
  A new area takes the first letter of its name's last word as its glyph. The scenario placer's `y` marks the party
  zone and `Y` clears it (`p` is a panel key).
- **The world screen's keys** are `w` (wait), `s` (sleep) and `t` (tend: a screen of what the highlighted fighter can
  do, `TendScreen`); the info pane says when the short rest is ready.
- **The AI doesn't value a mend** (its `Mended` fact has no worth in `ai.trouble_of()`), so the frozen snapshots
  didn't move; a fight's AI never patches anyone up.
- **A fixed bug**: the campaign and world screens' party line weighed a pack against a stub with no stats (a crash as
  soon as a world fighter carried something); it now reads the fighter's sheet.
