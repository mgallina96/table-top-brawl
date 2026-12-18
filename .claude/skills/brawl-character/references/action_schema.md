# Action schema and rules (mirrors src/fights/engine/resolve.py)

## Fields
An action is action-level fields, an optional `roll`, `requires`, and up to five lists of effect steps.

| field | type | meaning |
|---|---|---|
| id | snake_case | unique within the character |
| name | str | short label, used in beats ("tries: rugby tackle") |
| description | str | how this character does it, for the narrator (required for peculiar actions) |
| narration | str | optional: what the turn summary says about the move instead of `description`, when the in-game text and the narrator's should differ (the summary prints it in parentheses after the action's name). No numbers, no game terms like "turn"; it is shown on a miss too, so it says what is tried, never the result |
| narration_hit | str | optional: a clause the turn summary adds when the move lands, after how hard it hit ("the claws tearing out sideways"); the place to say the result. No numbers |
| narration_crit | str | optional: the same on a crit, in place of `narration_hit` |
| finishers | list of {text, chance} | optional: ideas for the prose narrator when this action kills (`chance`: percent, 25 when absent); the narrator varies them, never copies. No numbers in the text. `{id, chance}` names one of the setting's common finishers instead of a text, whatever its tags |
| hit_spot | bool | optional: the player may say where on the body it is aimed ("the jaw") when they take it, for the narrator's words only. `true` for a blow that doesn't say where it goes (a punch, a kick, a stab); leave it out when the name or the description already does |
| category | strike, grapple, movement, defense, dirty, improvised, recovery | stances react to it (see below) |
| target | "opponent" (default) or "self" | self actions never roll, except against clinchers (`roll.against`) |
| range | list of apart, striking, clinch | where an opponent action is usable |
| cost | int 0–6 | stamina |
| charges | int ≥ 1, optional | how many times it can be played between two recharges, hit or miss (a spell slot): back at a fight's start, between campaign steps and tournament rounds, and after a full sleep in a world. **Give every heal charges** (`field_dressing`: 2, a big patch-up: 1), else the lint warns "heals without limit"; a heal only for the downed (`target_has: ["down"]`) or through a consumable needs none |
| roll | object `{"attack", "defense", "to_hit", "charge", "against"}` | the contest. `attack` / `defense`: a stat or "A\|B" (better of the two); `to_hit`: int −3..3; `charge`: +1 attack and +1 damage after a straight run of 2+ cells ending next to the defender (common `tackle`, creature `lunge`, `ram`); `against`: "target" (default) or "clinchers" (a self action rolling against every opponent clinched with the actor, who can still act; it works only if it beats them all; needs `requires.clinched`; common `scramble_up`). **No `roll`: the action just works** (no roll, never a crit) |
| requires | object | see below |
| allow_prone / allow_pinned | bool | usable while on the ground / pinned |
| before | list of steps | before the roll, whatever happens (`dash`, `close_in`) |
| always | list of steps | after the roll, hit or miss (`throw_held`) |
| on_hit | list of steps | when it works: a hit, a crit, an action with no roll, a won contest against clinchers |
| on_crit | list of steps | also, on a crit (margin ≥ 5) |
| on_miss | list of steps | on a miss: the price of a wild swing |

A step is `{"step": TYPE, ...params}`. Every step in `on_hit` or `on_crit` may carry `min_margin` (default 0): it applies only when the roll's margin is at least that (any step gets tiers: `{"step": "push", "cells": 2, "min_margin": 4}`); with no roll it always applies. The engine plays the steps in one fixed order whatever the list order, so write them in the order they play: damage, `break_held`, the moves (`clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `disengage`, `push`), conditions on the defender, `disarm`, `remove` on the defender, `break_holds`, conditions on the actor, `remove` on the actor, `self_damage`, `catch_breath`, `pick_up`, `heal`, `mend`, `use_held`, `kill`, `submission`, `compel`, `flee`. An action written the old way (`attack`, `damage`, `on_hit: ["prone"]`, `set_range`...) is converted when the builder reads it.

<!-- generated: action-steps -->

### `damage`

Damage to the defender: the action's dice, or the held object's, plus a stat bonus (+2 on a crit).

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `dice` | dice (NdS) | Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a crit. With held: the dice used when nothing is held. |
| `stat` | a stat: STR, AGI, END, TEC, WIT, NRV | Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, -1 at 2-3. A single stat. |
| `held` | yes / no | Damage comes from the held object (its own damage, else its requirements, else light 1d6 / heavy 1d10). Heavy and margin 3 dazes, sharp makes them bleed. Needs requires.holding_tag. |
| `type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: piercing for a ranged object, slashing for a sharp one or a hit that makes them bleed, else blunt). A held object's own type replaces it. |
| `also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. A held object's own extra parts replace these. |

### `kill`

The defender dies outright, with no wound: no dice, no damage type, nothing resists it, no blood on the map.  The prose narrator tells it as the action's description has it, the body left whole.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `heal`

Hit points back for the targeted character (an ally), up to their maximum.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `dice` | dice (NdS) | Restores HP on a hit. Capped at max HP; a downed target pushed above 0 gets up but stays wounded. Keep it small (common help: 1d4). |

### `mend`

Wounds (knockdowns) taken off the targeted character, `wounded` dropped at none; once between two sleeps.

Goes in `on_hit`, `on_crit`; any action; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `wounds` | number | Knockdowns taken off (never below 0); `wounded` goes when none is left. Refused on someone with no knockdown, or mended since their last full sleep (the status key `mended`). |
| `check.stat` | a stat: STR, AGI, END, TEC, WIT, NRV | The actor's stat (d10 + stat, the roll 'mend_check'). |
| `check.dc` | number | Meeting it mends; below it nothing is mended. |

### `self_damage`

The actor loses hit points (never below 1).

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `hp` | number | The HP the actor loses (never below 1). |

### `catch_breath`

A self action: regain stamina.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `stamina` | number | Regain this + END // 4 stamina. Leaves them off balance if an opponent is in reach. |

### `condition`

A condition on the defender, or on the actor.

Goes in `on_hit`, `on_crit`, `on_miss`; any action.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cond` | one of the conditions | The condition (dazed, prone, pinned, bleeding, ...). |
| `on` | one of: target, self | Who gets it: the defender (target), or the actor (self: the price of a miss, a stance). |
| `turns` | number | Overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |

### `remove`

Conditions taken off the defender or the actor.

Goes in `on_hit`, `on_crit`; any action.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `conds` | any of the conditions | The conditions taken off. unconscious wakes the defender (dazed); compelled ends a compulsion; pinned on the actor releases the pin. |
| `on` | one of: target, self | From whom: the defender (target) or the actor (self). |

### `clinch`

The pair ends up in a clinch.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `unclinch`

Every grapple between the pair ends: they stand at striking range.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `slip_away`

The actor steps one cell out of reach (or stays put, out of the grip, when there is no room).

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `throw`

A throw: the grapple ends and the defender lands next to the thrower.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `close_in`

From 2 cells away the actor steps next to the defender before the roll.

Goes in `before`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `dash`

The action is the turn's movement: up to twice the speed, zone of control applies.

Goes in `before`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `disengage`

On a hit the actor gets away: up to the speed, free of the enemies next to them.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `push`

The defender is pushed straight away from the actor, stopping before a wall or someone else.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cells` | number | How many cells the defender is pushed (shove: 1). |

### `drag`

A clinch action: the actor moves ahead and the defender follows into the cell behind, still clinched.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cells` | number | How many cells the actor moves, to the chosen cell (drag: 2). |

### `flee`

On a hit the actor gets away and leaves the fight.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `jump`

A self action: the actor jumps to the aimed cell (the command's `aim`), spending the turn's movement.  On their level, within the speed left and agility's reach; two AGI checks (distance against 4 x length + 1, precision against 2 + 2 x length) say where they come down. The cells flown over apply nothing; open air under the landing falls. Aimed at open air it is a drop: no checks, a fall from there.

Goes in `before`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `disarm`

The defender drops what they hold (pair with requires.target_holding).

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `pick_up`

A self action: the actor picks up an object from the ground pool (or a new scene object).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `into` | one of: hand, pack | hand: the hands must be free (the default). pack: it goes into the pack whatever they hold, if it fits (not bulky, within 2 x STR + 2). |

### `stow`

A self action: what the actor holds goes into their pack, if it fits.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `draw`

A self action: the pack item the command names goes into the hand; what was held goes into the pack first.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `wear`

A self action: the pack item the command names, a piece of equipment, is put on (its slot must be free).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `take_off`

A self action: the worn piece the command names goes into the pack.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `unlock`

A self action: the actor tries the lock of the container the command names (lock_check against its dc).  Met: the lock is gone for good. Missed: the actor can't open that lock (each fighter gets one try).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `loot`

A self action: the content the command names goes from an open container into the pack (as much as fits).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `put_in`

A self action: what the actor holds goes into the open container the command names (no capacity).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `throw_held`

What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell.

Goes in `always`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `break_held`

What the actor holds breaks on a hit when it is breakable.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `use_held`

The held consumable is used (its `use`): on the actor in a self action, on the defender otherwise.

Goes in `on_hit`, `on_crit`; opponent and self actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `from` | one of: hand, pack | hand: the held object (the default). pack: the pack item the command names (`item`), the hand untouched. |

### `submission`

A hold: each hit adds 1 to the defender's progress; at lock_at they are locked.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `lock_at` | number | Hits needed to lock it (default 2). |
| `escape_penalty` | number | To-hit penalty (0-6) on the defender's escape moves (any action that removes pinned) while locked. |
| `hold.stamina` | number | Stamina the locked defender loses at the end of each of their turns. |
| `hold.damage` | dice (NdS) | Damage the locked defender takes at the end of each of their turns (can down them). |
| `hold.damage_type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: blunt). |
| `hold.damage_also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. |
| `hold.conditions` | condition rows | Conditions the locked defender gets at the end of each of their turns. One entry per condition. 'min_margin' asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |
| `pass_out.at` | number | From this hit on (at least lock_at), each hit forces a check: d10 + the check stat against dc + (progress - at). A fail knocks them unconscious. |
| `pass_out.turns` | number | How many of their own turns they stay unconscious (default 3). |
| `pass_out.check` | a stat: STR, AGI, END, TEC, WIT, NRV | Stat for the pass-out check (default END). |
| `pass_out.dc` | number | Difficulty of the pass-out check (default 10). |
| `yield_check` | yes / no | One nerve check (d10 + NRV against 8) the moment the lock closes; a fail makes them want to yield. |

### `break_holds`

The defender is holding someone down: everyone they hold is released.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `range` | one of: apart, striking, clinch | Distance between the holder and each released character (clinch breaks the hold but keeps the grapple). |

### `compel`

A mind game: the defender may only use the given kind of action on their next turns.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `category` | any of: strike, grapple, movement, defense, dirty, improvised, recovery | Categories the defender may use. |
| `actions` | comma-separated words | Action ids the defender may use (close_in, back_off). |
| `target` | one of: free, actor, choose | free: any target. actor: must go after the compeller (provoking). choose: the compeller names who, when acting (never the defender). |
| `turns` | number | How many of the defender's turns it lasts (1-5). The first is always obeyed, so N turns give N-1 resist checks. |
| `fallback` | one of: free, skip | When nothing they are compelled to do is legal: free = act normally that turn, skip = lose it. |
| `resist.stat` | a stat, or `A\\|B` for the better of two | End of each compelled turn but the last: d10 + this stat against dc shakes it off (default NRV). |
| `resist.dc` | number | Difficulty to shake it off (default 8). A low dc makes a long duration fair. |
| `broken_by_damage` | number | A hit of this much damage snaps them out of it (empty = never). |

### `spill`

A spill (spills): every floor cell of the area coated, hit or miss, hurting whoever enters it for a while.

Goes in `always`; any action; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `kind` | one of: acid | What is spilled: acid (eats at whoever steps in it). |
| `turns` | number | How many of the actor's own turns it lasts (1-20); once they are gone or dead, it dries a turn at the end of everyone's turn. Dried acid leaves an etch on the floor. |
| `check.stat` | a stat: STR, AGI, END, TEC, WIT, NRV | The actor's stat (d10 + stat, the roll 'mend_check'). |
| `check.dc` | number | Meeting it mends; below it nothing is mended. |
| `damage` | dice (NdS) | The damage of a failed check, 'NdS', through immunity and resistance. |
| `damage_type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: acid). |
| `damage_also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. |

<!-- end generated -->

Characters that are **down** (HP ≤ 0) can still be targeted, so an action can aim at them: `requires.target_has: ["down"]` (heals, first aid, finishers, checking a pulse) or `target_not: ["down"]` (moves that need a standing foe). Dead characters are never valid targets.

`requires` keys: `self_tags` / `target_tags` (lists: the attacker / defender must carry every one of these character tags, the sheet's or creature's `tags`), `self_tags_any` / `target_tags_any` (they need at least one entry; an entry is a tag or a list of tags that must all be there: `[["undead", "armored"], "boss"]` = undead and armored, or a boss; sizes are not tags), `self_size` / `target_size` (`{"min": "large"}`, `{"max": "medium"}`: the attacker's / defender's size, small < medium < large < huge, both ends included), `target_vs_self` (`smaller`, `not_larger`, `same`, `not_smaller`, `larger`: the defender's size against the attacker's; throws, drags, pushes, pins and holds are refused against anyone bigger anyway), `self_tags_not` / `target_tags_not` (lists: the attacker / defender must carry none of these tags, e.g. poison that does nothing to the `undead`), `min_stat` (e.g. `{"TEC": 5}`), `self_has`, `self_not`, `target_has`, `target_not` (condition lists), `target_pinned_by_self` (bool), `env_tag` (scene tag passed with `--env`, or listed in the map's `tags`; standard: `blinding`), `self_near` / `target_near` (lists of map feature tags such as `wall`, `exit`, `tree`: the attacker / defender stands on or next to a cell with every one of them), `holding_tag` (light, heavy, swingable, throwable, breakable, sharp, consumable), `not_holding`, `pack_tag` (something in the actor's pack has this tag; the command names which item), `pack_not_empty`, `not_clinched`, `clinched` (the attacker is in a clinch with someone), `target_holding` (defender must be holding something), `target_pins_someone` (the defender is holding someone down; needs the other sheets in the scene), `not_in_reach` (nobody is within striking range or in a clinch with the actor), `self_type` / `target_type` (lists of creature types, `humanoid` or `beast`: the attacker / defender must be one of them; a sheet without `creature_type` is humanoid).

## Objects (held or lying on the ground)
An object is `{"name", "tags", ...}` with optional fields:
- `requires`: `{"STR": 5, "TEC": 4}`: stats needed to pick it up. Every entry must be met (hard gate, any stat).
- `damage`: `"1d10"`: its own swung damage dice. Thrown is one die step lower. If omitted, damage comes from the highest `requires` value (≤1 → 1d4, ≤3 → 1d6, ≤5 → 1d8, more → 1d10; thrown 1d4 / 1d6 / 1d8), and if there is no `requires` from the tags (`heavy` 1d10 swung / 1d8 thrown, otherwise 1d6).
- `range_mod`: see `ranged` below.
- `bleeds`: true → a hit with this object makes the target bleed (`sharp` objects always do; use `bleeds` for things that aren't sharp tools: a bullet, an arrow; a sling doesn't). Each hit adds a bleeding stack.
- `damage_stat`: stat that adds (stat − 4) // 2 to the damage, or `"STR|TEC"` for the better of two. Defaults to the action's (STR).
- `inflicts`: a list of conditions a hit with this object gives, each a name or `{"cond", "min_margin", "turns"}` (a torch: `[{"cond": "burning", "min_margin": 2}]`; a water bucket: `["wet"]`; a poisoned dagger: `[{"cond": "poisoned", "min_margin": 2}]`). A molotov is tagged `molotov` and thrown with the common `throw_firebomb`.
- tags: light, heavy, swingable, throwable, breakable, sharp, ranged, consumable (it has a `use`), bulky (held, never packed). A `ranged` object (bow, pistol, sling) is used with the common `shoot` action (TEC vs AGI, cost 1, any range); ammunition is not tracked. `range_mod` is a to-hit modifier per distance for the weapon, `{"striking": -2, "clinch": -5}`: a pistol needs none (works in a clinch), a bow or rifle should be bad up close (clinch −4 to −6), a sniper rifle could add `"apart": 1`. Always give it an explicit `damage`; it can't be swung or thrown unless it also has `swingable`/`throwable`, and it never dazes. `damage_stat` is empty by default for shooting, so a gun's damage doesn't depend on STR. `heavy` or `requires.STR` ≥ 5 → dazed on margin ≥ 3 when swung; `sharp` → bleeding. A light object that needs skill is a `requires` on TEC plus an explicit `damage` (katana: `{"TEC": 6}`, `1d10`, `damage_stat` `TEC`; greatsword: `{"STR": 7, "TEC": 5}`, `1d12`, `STR|TEC`).
- `weight`: what it weighs in a pack (at least 1); absent, 1 if light, 8 if heavy, else 1 + its STR requirement, at least 2. A pack holds 2 × STR + 2; `bulky` objects (a chair, a pool cue) never go in one.
Use these on `starting_holding` and in `starting_pack`. `starting_holding` can also be just the name of an object from `common_objects/` (e.g. `"baseball bat"`, `"pistol"`, `"kitchen knife"`), which the builder expands; prefer that when one fits, and write a full object only for something personal (a mother's hardback library book). Dropped objects keep all their fields.

## Conditions (fixed vocabulary)
Actions may inflict (`condition` steps in `on_hit`, `on_crit` or `on_miss`) only the conditions in the first table. `down` and `wounded` are set by the engine from HP; use them only in `requires` (`target_has`, `target_not`, `self_has`, `self_not`).

| condition | attack | defense | lasts (owner's turns) |
|---|---|---|---|
| dazed | −2 | −2 | 1 |
| winded | −1 | 0 | 2; −2 stamina on apply; no stamina regen |
| off_balance | 0 | −2 | 1 |
| blinded | −3 | −2 | 2 |
| rattled | −1 | 0 | 2; −2 on nerve checks |
| cornered | 0 | −2 vs AGI defense | until removed |
| prone | −1 | −2 | until removed; drops held object; only allow_prone actions |
| bleeding | — | — | 3 per instance; −1 HP per owner's turn for each active instance. Instances stack: each keeps its own 3 turns, overlapping ones add up |
| burning | 0 | 0 | 4 per instance; −1 HP per owner's turn for each instance, stacking like bleeding. Put out by the common `put_out` (stop, drop and roll: costs 2 stamina, leaves them prone, not while clinched) or `smother` (a neighbour beats it out); spreads in a clinch (the partner rolls d10 + AGI against 9 at the end of the burning fighter's turn); `wet` and `burning` cancel each other |
| poisoned | 0 | 0 | 5 per instance; −1 HP per owner's turn for each instance, stacking like bleeding; nothing else |
| wet | 0 | 0 | 3; soaked: puts out `burning` (and a burning hit on a wet fighter only dries them), slippery (−1 to defend against a trip or a shove, +1 against a grab, −1 on AGI checks of cells and falls) |
| pinned | 0 | −3 | until break_free / clinch ends; only allow_pinned actions |
| guarding | +3 defense vs strike, improvised, dirty | | until absorbed or owner's next turn |
| bracing | +3 defense vs grapple, movement | | until absorbed or owner's next turn |
| bolstered | +2 | +1 | 2; egged on by allies. Give it to someone else with an opponent action (`auto`, category recovery; e.g. a rat's `swarm_bolstering`, `requires.target_type: ["beast"]`). Doesn't stack: applying it again restarts the timer |
| bloodlust | +3 | +1 | 3; a stronger bolstered, usually from a sheet's trait (a kill nearby). Doesn't stack: applying it again restarts the timer |
| demoralized | −2 | 0 | 3; lost heart, usually from a sheet's trait (the leader fell). Doesn't stack |
| slowed | 0 | 0 | 2; speed ×0.5 (rounded half up, at least 1), e.g. the common `leg_kick` |
| rooted | 0 | 0 | 1; speed ×0: no movement of their own (no free move, dash, disengage, closing in, slipping away, move after the action or flee), but they can still act where they stand and still be shoved, dragged or thrown. E.g. the common `stamp_foot` on a margin of 2 |
| hastened | 0 | 0 | 2; speed ×1.5 (rounded half up), e.g. the common `sprint` (a self condition) |
| unconscious | 0 | −10 | 3 (`turns` sets it); knocked out cold: by an action (a knockout blow: `on_crit: [{"step": "condition", "cond": "unconscious", "turns": 2}]`, or `on_hit` with a high `min_margin`) or by a submission's `pass_out`, both the same way (`<name>:unconscious`, drops what they hold, any hold on them ends). Can't act and counts as prone, but HP stays above 0 and there is no knockdown or wounded stack. Their pin outlasts it (the holder can follow up). The timer runs on their own skipped turns; when it ends, or a later hit of 4+ damage or a `remove_target_conditions: ["unconscious"]` action reaches them, they come to (`<name>:woke_up`) dazed. The blow's own damage doesn't wake them; going down or dying ends it. Strong: keep it behind a crit or a big margin and a high cost |

### Engine-managed states (requires only; `compelled` can also be removed with a `remove` step)
| condition | attack | defense | meaning |
|---|---|---|---|
| down | 0 | −10 | HP ≤ 0. Can't act; counts as prone; attacks against them land almost automatically; still targetable |
| compelled | 0 | 0 | set by a `compel` action (see above), timer = its `turns`. Can be removed with `{"step": "remove", "conds": ["compelled"]}` (an ally snapping them out of it) |
| wounded | | | permanent mark left by a knockdown. Each knockdown adds a stack: −1 attack and −1 defense per stack, kept even after being helped up |

## Core rules
- HP = 18 + 2×END, stamina = 10 + END. +1 stamina at the start of each own turn (not while winded). Stamina 0 → −2 attack and defense.
- Contest: d10 + attack stat + to_hit + mods vs d10 + defense stat + mods (+3 stance). Ties to the defender. Margin ≥ 5 = crit: +2 damage and on_crit.
- When damage takes the defender to ≤ 30% HP: nerve check d10 + NRV vs 7 (first time) / 9 (after). A fail flags `wants_to_yield` unless `willing_to_yield` is false, and compels them for 3 turns to only `break_free`, `back_off` or `flee` (whichever works; if none does they act freely), with an NRV check vs 9 at the end of each of those turns to steady themselves (`<name>:steadied`, also raised when the 3 turns run out). A successful `flee` takes them out of the fight. The script never ends the fight.
- HP can go negative. At HP ≤ 0 the character is **down** (flag `<name>:down`, +1 knockdown/wounded stack). Further hits on a down character keep lowering HP. A heal that brings them above 0 HP gets them up (`<name>:back_up`, weakened).
- Below −(max_hp/2) the character is **dead** (flag `<name>:dead`): can't act, be targeted or be healed in any way. The encounter ends when all but one character are dead.

A holder who can't act (down, unconscious) lets go: whoever they pinned is released (the clinch stays); the dead let go of everybody (distance `apart`).

## Balance guide for unique actions
Score = (average damage + 1.5 × number of on_hit `condition` steps on the defender + roll.to_hit) / cost. Common strikes score 1.3–3.5; the builder warns above 4.5. Ways to pay for a strong effect: higher cost, negative to_hit, a `min_margin` on the condition, a requirement (range, holding, condition on the target), `on_miss_self`, or `self_damage`. Grapples without damage are balanced by what they set up (prone, pinned, clinch), so keep them at cost 2–4.

## Common pool
`common_actions/` (every `.json` file in it and its subfolders, each with an `actions` list) is the pool every character can always use, minus the actions whose `requires.self_type` excludes their creature type (hand, object and speech moves are humanoid only; a beast keeps movement, `break_free`, `guard`, `brace`, `catch_breath`, `get_up`, `scramble_up`, `wait`, `tackle`, `pin`, `press`, `fear`) (copy of the repo's `data/common/actions/`; includes `help`, which heals a downed target for 1d4). The resolver checks legality: range, stamina, conditions, scene tags and `min_stat` gates (tackle STR 5, kick AGI 4, throw TEC 5, choke TEC 5, arm_bar TEC 5, compel_duel WIT 7). The pool also has `compel_duel` (from apart, WIT vs NRV: on a hit the defender's next turn must be `close_in` towards the caller), `get_up` (automatic, only when nobody is clinched with them) and `scramble_up` (getting up in a clinch: must beat every clinching opponent, so a takedown in a clinch gives the holder a chance to `pin`), `pull_off` (interrupt a hold), `shake_awake` (wake someone unconscious), `use_item` / `use_item_on` (use the held consumable on yourself, or on someone next to you, downed or out cold included: a bandage, painkillers, smelling salts...) and the two submissions `choke` (locks after 2 hits, can knock out) and `arm_bar` (hurts every turn, no knockout). Peculiar actions must not reuse a common id.
