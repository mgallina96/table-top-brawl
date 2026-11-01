## Context

After `character-inventory`, a fighter has `holding` (one object) and `pack` (a list), the load is `R.pack_load()`
against `R.capacity()` (2 × STR + 2), commands name a pack item by `item`, and death spills the pack (`PackDropped`).
The places equipment has to reach already exist and are single sources:
- **Stats**: `R.stat()`, `Roll.stat()`, `stat_name()` and about 16 direct `c["stats"][...]` reads. A fighter in the
  rules is a `Fighter` view (`state.py`) whose `c["stats"]` reads the sheet.
- **Rolls**: the defense roll is built by `_defense_roll()` (die, stat, `mod_parts()`, slippery, cornered, cover,
  darkness, stances, each a named part); the attack roll the same way. The AI's odds (`opposed()`, `BranchDice`) and
  the details pane use the same builders.
- **Damage**: a hit's damage is rolled at slot 9, `_cushion()` takes soft ground off it, then `hurt()` deals it; falls
  and cell damage go through `hurt()` with their own `cause`.
- **Conditions**: every source calls `R.apply()` (docs/dev/engine.md: never write `conditions[...]`), which already
  holds the `CANCELS` rule and returns False when nothing was given.
- Checks are `{stat, dc}` (cell effects, consumables' `use_check`): d10 + the stat against the DC.

## Goals / Non-Goals

**Goals:**
- Gear that changes stats, damage taken, rolls and conditions, through the rules every action and the AI already use,
  so nothing reads equipment on the side.
- Same seed, same outcome for every fight where nobody wears anything.

**Non-Goals:**
- No durability or breaking armour, no repair, no set bonuses, no gear on non-humanoid creatures.
- No damage bonuses (brass knuckles help you land, not hit harder: a damage term is a later change if wanted).
- No lingering gear effects after taking it off; no stealing or stripping gear from someone else.

## Decisions

**1. A `wear` record on the object, the tag `equipment`.** `wear: {slot, stats?, soak?, mods?, immune?, resist?}`:
- `slot`: `head`, `body`, `hands`, `feet`, `accessory`;
- `stats`: `{STAT: n}`, n from −3 to +3, not 0;
- `soak`: `{kind: n}`, kinds `blunt`, `sharp`, `shot`, `fall` (Decision 4), n from 1 to 5;
- `mods`: `{attack?: {key: n}, defense?: {key: n}}`, keys an action category (`vocab.CATEGORIES`), `shot` or `all`, n
  from −3 to +3;
- `immune`: a list of conditions; `resist`: a list of `{cond, check: {stat, dc}}`.
At least one effect. The schema refuses `wear` without the tag, the tag without `wear`, and an object with both `use`
and `wear` (a consumable is not worn). Mirrors `use` and `consumable`. *Alternative:* effects on the sheet's own
fields (an `armour` number). Rejected: gear is found, handed out, swapped and dropped; it has to be an object.

**2. `worn` is a status key, a list beside `pack`.** One entry per slot, two for `accessory`; order is the order put
on. *Alternative:* a `worn: true` flag on pack items. Rejected: commands index the pack (`item`) and a draw or a
stash would shift worn pieces' indexes; a separate list keeps the pack's meaning ("things you could draw") and the
AI's pack moves untouched. Worn pieces still weigh: `pack_load()` sums `pack` and `worn` against the capacity, so
putting a piece on or off never changes the load. A sheet's starting `worn` is linted: not equipment, two pieces in a
slot (three accessories), or a load over capacity.

**3. Stats through the view.** `Fighter["stats"]` (and `.get("stats")`) returns the sheet's stats plus the worn
`stats` bonuses, each within the stat range 0–20, computed only when `worn` is not empty (the common case stays the
sheet's dict, no copy). Every reader (`R.stat()`, `Roll.stat()`, damage stats, checks, `speed()` from AGI, `capacity()`
from STR, `catch_breath`'s END) gets it without change. `R.base_stats(c)` reads the sheet's own for the editor and the
rating's sheet figures. Max HP and max stamina stay what the status holds (they come from the sheet at the fight's
start; gear doesn't grow HP mid-fight). *Alternative:* apply bonuses to the status on wear. Rejected: two copies of
the truth, and taking off would have to undo it exactly.

**4. Soak by kind, after soft ground.** A hit's kind: `shot` when the held object is `ranged` (the common `shoot`);
`sharp` when the damage step uses a held object tagged `sharp` or with `bleeds`, or the action gives `bleeding` on
the hit; else `blunt`. A fall's damage is `fall`. `_soak()` runs after `_cushion()` and in `fall()` before `hurt()`:
the sum of the worn pieces' `soak` for that kind comes off, never below 0, reported once per piece that took some
(`Soaked(who, item, amount)`). Damage over time (bleeding, burning, poisoned ticks), hold damage and cell damage are
not soaked: immunity covers the conditions themselves. *Alternative:* a `fire` kind. Rejected: fire does 1 HP a tick,
so any soak would be immunity; `immune: [burning]` says it.

**5. Mods are named roll parts.** `worn_parts(c, which, a, actor, target, grid)` returns `[item name, n]` for each worn
piece whose `mods[which]` has the action's `category`, `all`, or `shot` when `_shot()` holds; the attack roll adds
the actor's after `mod_parts()`, `_defense_roll()` the target's after the stances. The parts show in the log, the
details pane and the AI's odds as they come from the same builders.

**6. Immunity and resistance in `R.apply()`.** `apply(c, cond, ev, turns=None, *, dice=None)`: an `immune` piece
refuses the condition (`Resisted(who, condition, item, check=None)`, returns False); a `resist` entry rolls d10 + the
stat against the DC with the roll `gear_check` (`Checked(check="gear_check")`), and a pass refuses it (`Resisted` with
the check). Every rule call site passes its dice (steps have `ctx.dice`, holds and cell effects run with dice, the
spread has dice); a call without dice (setup helpers, tests building a scene) gives the condition as today, and a test
sweeps the rule modules for `apply(` calls without `dice=`. `pinned` is a relation, not a condition, and `down`,
`dead`, `wounded` are states: immunity and resistance accept only the conditions an action, an object or a cell can
give (`vocab.CONDITIONS` minus `down`, `wounded`, `pinned`, `compelled`).

**7. `wear` and `take_off`.** Two steps (self, on_hit, slot 14.7 after `draw`): `wear` moves pack item `item` into
`worn` (refused: not equipment "a brick isn't worn"; slot taken "take off the motorcycle helmet first"); `take_off`
moves worn piece `item` into the pack (always fits: the load doesn't change). Common actions `wear` and `take_off`,
humanoid, cost 2, `not_clinched`, not prone. `ItemWorn(who, item)` and `ItemTakenOff(who, item)`. The command's
`item` indexes the pack for `wear` and `worn` for `take_off` (the step says which list it reads, for the screen's pick
list).

**8. Death drops what is worn.** In `settle()`, after the hand and the pack, every worn piece drops on the fighter's
cell, listed in the same `PackDropped`. Down, prone, out cold, disarmed, fled: nothing worn moves.

**9. The AI.** Odds, damage and conditions already come from the rules' builders, so the roll parts, the soaked
damage (expected damage distributions shifted down by the target's soak for the hit's kind, `shifted(dist, -soak,
floor=0)`), and the condition facts (`condition_facts()` and `fail_chance()` scaled by the chance the condition gets
through immunity and resistance) change without new pricing. `wear` is worth `gear_worth(c, piece)`: a static
estimate (soak per point 0.5, a roll mod per point 0.4, a stat bonus per point 0.3, an immunity the condition's harm
times 0.2, a resistance that times its pass chance), offered only with no foe within reach; `take_off` has no worth.
Nobody in the frozen fixtures wears anything, so the snapshots should not move; refreeze if they do.

**10. Common equipment** (weights explicit):

| name | slot | weight | effect |
|---|---|---|---|
| leather jacket | body | 3 | soak blunt 1, sharp 1 |
| kevlar vest | body | 5 | soak shot 3, sharp 1; AGI −1 |
| motorcycle helmet | head | 2 | soak blunt 2; resist dazed (END, dc 8) |
| gas mask | head | 1 | immune poisoned, blinded; WIT −1 |
| work gloves | hands | 1 | attack +1 grapple |
| brass knuckles | hands | 1 | attack +1 strike |
| steel-toe boots | feet | 3 | soak fall 2; resist slowed (STR, dc 7) |
| lucky charm | accessory | 1 | NRV +1 |

All `light` except the vest and the boots. The fixtures get the leather jacket, the motorcycle helmet and the gas
mask.

**11. Fight state.** `STATE_VERSION` moves up one from `character-inventory`'s (6 → 7); the migration adds `worn: []`.

**12. Words and screens.** `Soaked`: "the leather jacket takes some of it"; `Resisted`: "the gas mask keeps Aida from
being poisoned" / with a check "Aida shrugs off the daze"; `ItemWorn` / `ItemTakenOff`: "Aida puts on the motorcycle
helmet" / "takes off". No summary notices, no digits. The fighter's line adds "wearing: motorcycle helmet, leather
jacket"; roll parts name the pieces. The editor's object form gets a "Wear" section (slot, stats, soak, mods, immune,
resist); the sheet form a `worn` list beside `pack`.

## Risks / Trade-offs

- [`Fighter["stats"]` computed on every read slows the AI] → computed only when `worn` is non-empty, cached on the
  view per status identity; `tests/bench_quality.py` on demand.
- [A rule calls `apply()` without dice and resistance silently never rolls] → the sweep test over the rule modules,
  and a scenario in the spec.
- [Same seed, same outcome] → with nothing worn every helper returns today's value; the steps golden snapshot and
  the frozen AI snapshots must not move.
- [Gear makes the strength ratings drift] → expected; no rerating gate.
- [Archive order] → this change's specs reference the pack and `item` of `character-inventory`; archive that one
  first.

## Migration Plan

`fight.state` gains a version with `worn: []`; objects, sheets and scenarios need none (`wear` and `worn` are optional).

## Open Questions

None blocking. Campaigns carry `worn` between scenarios with the pack.

## What changed in practice

- **A status without `worn` wears nothing; `fresh_status()` adds none** (as `character-inventory` did for `pack`):
  every reader goes through `R.worn_of()`, so a fight where nobody wears anything keeps the statuses and the seeded
  results it had. The version-6 → 7 migration (`_with_worn()` in `session.read_state()`) gives everyone in an older
  `fight.state` an empty `worn`, so "A version-6 fight resumed" holds as written; versions 4 to 6 keep their command
  log (the read_state() branch is now `V3 < version < STATE_VERSION`).
- **Immunity needs no dice; only a resistance does.** `R.apply(..., dice=None)` refuses an immune condition whatever
  the caller passes, and rolls `gear_check` only with dice. Every rule call passes its dice (the sweep test), and the
  three callers that report the condition themselves (a fall's prone, a push's cornered, catching breath's off
  balance) now report it only when `apply()` gave it. `wake()` takes the dice too, so the daze of waking up can be
  resisted.
- **`take_off`'s `item` indexes the worn gear, not the pack.** `Q.item_list(a)` says which list an action's `item`
  indexes ("worn" for an action with a `take_off` step), `R.item_entries()` / `R.item_slot()` read it for the
  command's object, the fight screen's object line, the autoplay and `fights-resolve --item` (a name for `take_off`
  is looked up among the worn pieces). Decision 7's "the step says which list it reads" became this query.
- **`Soaked` carries `damage_kind`**, not `kind`: `Outcome.has()` takes the event type as its parameter `kind`, so an
  event field of that name couldn't be asked for.
- **The AI's gear weights are twice Decision 9's figures** (`GEAR_SOAK` 1.0, `GEAR_MOD` 0.8, `GEAR_STAT` 0.6,
  `GEAR_IMMUNE` 0.4). With the first figures a helmet was worth 1.4 less its 0.4 stamina, below the 1.2 a `wait`
  that walks towards a distant enemy scores, so "Gearing up" failed: a self action is scored where the actor stands,
  and a piece is worn for the rest of the fight while the walk is one turn's progress. The frozen snapshots did not
  move (nobody in their fixtures carries gear).
- **The common `wear` requires `pack_tag: equipment`**, so it is offered only with a piece in the pack; both actions
  are `self_not: ["prone"]`, `not_clinched` and humanoid. The fight screen's object line lists only the pack's
  equipment for `wear` (a piece whose slot is taken dimmed) and the worn pieces for `take_off`.
- **The leather jacket is not tagged `light`**: Decision 10's table said all but the vest and the boots, the objects
  spec lists `light` only on the helmet, the mask, the gloves, the knuckles and the charm; the spec won (its weight is
  explicit anyway).
- **The details pane names the pieces on its Attack and Defense lines** (", brass knuckles +1"): the pane writes its
  own summary of the roll rather than calling the roll builders, so it asks `R.worn_parts()` directly; the log and
  the AI's odds get the parts from `_attack_side()` / `_defense_roll()` as planned.
- **The editor's Wear rows**: a new field kind `keyed` (a number box per choice) for `stats`, `soak`,
  `mods.attack` and `mods.defense`; `immune` is a row of ticks; `resist` reuses the consumable's `gives` rows
  (condition, turns left empty, a stat and a dc). Emptying the slot removes the whole `wear` and clears the rows.
  The object summary line says what a piece does (`Q.wear_words()`).
- **Campaigns carry the worn gear with no code of their own**: `tournament.recover()` deep-copies the status and
  resets only listed keys, so `campaign.carry()` keeps `worn` as it keeps `pack`; a test pins it, and the campaign
  page of the manual says it.
- **Two delta specs were added to the change**: the objects capability's Object record as a MODIFIED requirement
  (the `wear` field, the tag rule, no `use` with `wear`, a scenario "Worn and used"), and the inventory capability's
  "Weight and capacity" as a MODIFIED requirement (the load counts the worn gear, the capacity reads STR with the
  gear, a scenario "The jacket weighs too"), since the proposal predates the archived inventory specs.
- **The skill's builder** learned a draft's `starting_worn` (common equipment by name or objects, slots, the load
  with the pack) and the `equipment` tag; `SKILL.md` says how to use it.
- The steps golden snapshot gained the two new actions' entries only; the narrator's golden fights did not change.
