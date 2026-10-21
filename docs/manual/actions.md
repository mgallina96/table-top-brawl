# Actions

An action is one move: a jab, a tackle, a taunt, picking up a bottle. Every fighter can use the **common pool** in
`data/common/actions/` plus the actions in their own sheet; creatures carry theirs in their template. This page explains
how an action is put together; the [field reference](#field-reference) at the end lists every field.

The easiest way to write one is the editor (`uv run editor`): every field has its help, mistakes are flagged
as you type, and the right panel shows how the action does against the common ones of its category. See
[The editor](editor.md).

## Anatomy of an action

The common haymaker:

```json
{
  "id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
  "range": ["striking"], "cost": 3,
  "attack": "STR", "defense": "AGI", "to_hit": -2,
  "damage": "1d8", "damage_stat": "STR",
  "on_hit": [{"cond": "dazed", "min_margin": 3}],
  "on_miss_self": ["off_balance"],
  "requires": {"self_type": ["humanoid"]}
}
```

Read it as: a strike at an opponent next to you, costing 3 stamina; STR + d10 − 2 against their AGI + d10; on a hit
1d8 plus the STR bonus, and dazed if the margin was 3 or more; on a miss the swing leaves you off balance; people only.

### Who, what and when

- `id` (snake_case, unique) and `name` (the short label in the log and the narrator's line). On a sheet, an action
  with a common action's id replaces that common action for that character.
- `category`: strike, grapple, movement, defense, dirty, improvised or recovery. Stances react to it (covering up
  absorbs strikes, improvised and dirty moves; bracing absorbs grapples and movement), and compulsions can ask for one.
- `target`: `opponent` (aimed at someone, rolled unless `auto`) or `self` (no roll, no defender).
- `description`: how this character does it, in the narrator's words; required for a character's own actions.
  `narration` replaces it in the narrator's line only. Neither may contain numbers or game words like "turn".
  The narrator's line shows that text in parentheses after the action's name, so keep it to 100 characters: a longer
  one gets a warning (never an error), and the fix is a short `narration`.

### Cost and roll

- `range`: the distances it works at (`apart`, `striking`, `clinch`; empty means any).
- `cost`: stamina, paid hit or miss. New actions stay within 0-6; everyone gets 1 back each turn.
- `attack`, `defense`: the stats rolled, `"A|B"` for the better of two. `to_hit`: a modifier, −3..3 for new actions;
  each point is about 10% of hit chance between equal fighters.
- `auto`: no roll, always works, never crits.

### What it does

- `damage` (dice: `1d6`, `2d4`...) and `damage_stat` (adds (stat − 4) / 2).
- Conditions: `on_hit` (on the defender), `on_crit` (extra, on a crit), `self_conditions` (on the attacker: on a hit, or
  always for a self action), `on_miss_self` (the price of a miss). Each entry is a condition name or
  `{"cond": "dazed", "min_margin": 3, "turns": 2}`: applied only on a margin of at least `min_margin`, lasting `turns`
  instead of the usual. List `bleeding` twice for two cuts.
- `remove_target_conditions`, `remove_self_conditions`: conditions taken away (waking someone up, getting out of a
  pin).
- Moving people: `set_range` (the distance after a hit: `clinch` grabs, `apart` slips away, a tackle closes in from
  two cells), `move` (`dash` or `disengage`: the action is the turn's movement), `push` (cells straight back),
  `drag` (haul a clinched opponent), `charge` (+1 attack and damage after a straight run).
- `heal`, `stamina_gain`, `self_damage`, `disarm`, `flee`.

### What it needs

`requires` gates when the action is usable. The details pane says it in words ("Needs: defender: prone").

- stats: `min_stat` (`{"TEC": 5}`);
- conditions: `self_has`, `self_not`, `target_has`, `target_not`, `target_has_any`;
- types and tags: `self_type`, `target_type` (`humanoid`, `beast`, `construct`), `self_tags`, `target_tags` (all of
  them), `self_tags_any`, `target_tags_any` (one of them; an entry may be a list that must all be there),
  `self_tags_not`, `target_tags_not` (none of them);
- the place: `env_tag` (a scene tag such as `blinding`), `self_near` / `target_near` (a map feature with that tag on or
  next to their cell: `wall`, `tree`, `exit`);
- the grip: `clinched`, `not_clinched`, `target_pinned_by_self`, `target_pins_someone`, `not_in_reach`;
- objects: `holding_tag`, `not_holding`, `target_holding`.

`allow_prone` and `allow_pinned` let an action be used from the ground or from under a pin.

### Objects

`picks_up` makes it a pick-up; `held_damage` uses the held object's dice instead of the action's; `held_after` says
what happens to the object (`drop`: thrown; `break_if_breakable`: smashed on a hit). See [Objects](objects.md).

### Holds, compulsions and interrupts

Three sections switch on bigger mechanics:

- `submission`: each hit builds a hold that locks after `lock_at` hits; while locked, `hold` drains stamina, deals
  damage or adds conditions every turn, `escape_penalty` makes breaking free harder, `pass_out` can choke them out and
  `yield_check` tests their nerve when it locks. `true` alone means a hold that locks after 2 hits.
- `compel`: a hit makes the defender use only the given `category` or `actions`, against the compeller (`target:
  actor`), someone the compeller names (`choose`) or anyone (`free`), for `turns`; `fallback` says what happens when
  they can't comply, `resist` how they shake it off, `broken_by_damage` how hard a hit breaks it. Gate these behind a
  high WIT (`min_stat`).
- `interrupt`: usable only on someone holding another fighter; a hit frees whoever they hold.

## Common actions and a character's own

`data/common/actions/` holds the pool everyone shares. Organise it as you like: every `.json` file in it or its subfolders
is read, each with an `actions` list (keys starting with `_` are notes). An id may appear only once across the
folder. When you change the pool, the editor also copies the files into the `brawl-character` skill's
`references/common_actions/`, so new sheets don't duplicate the common moves (if you edit by hand, copy them yourself;
the tests check it).

A character's own actions go in their sheet's `actions`; a creature's in its template.

## Is it balanced?

The editor's right panel, for the highlighted action: reach, hit and crit chance, damage per use and per stamina point,
the chance of the conditions it gives, a grid of hit chances at stats 3, 5 and 7, and the common actions of the same
category for comparison. Pick the attacker and defender at its top (every stat at N, or a real sheet).

![The editor on the haymaker, with its figures](images/editor-action.svg)

The same figures for the whole common pool, from the command line:

```bash
uv run fights-balance                                            # every common action, every stat at 5
uv run fights-balance --category grapple --attacker 7 --defender data/fighters/pete_rammer.json
uv run fights-balance --sheet data/fighters/zoya_mitchell.json        # her own actions too
```

The editor also lints actions: **errors** (an unknown field, a bad dice string, a duplicate id) block saving;
**warnings** are guidelines: the character builder's checks (a cost or to-hit outside the usual range), a tag no
fighter or map carries, a common action a sheet replaces.

## Field reference

Generated from the editor's action form by `uv run python docs/manual/generate.py`: each field as the form shows it,
with its help text.

<!-- generated: action-fields -->

### Basics

| Field | Kind | What it does |
| --- | --- | --- |
| `id` | snake_case id | Unique snake_case id. On a sheet, an id equal to a common action replaces that common action for this character. |
| `name` | text | Short label, used in beats and in the turn summary ("tries: rugby tackle"). |
| `category` | one of: strike, grapple, movement, defense, dirty, improvised, recovery | strike, grapple, movement, defense, dirty, improvised or recovery. Stances react to it: guarding absorbs strike/improvised/dirty, bracing absorbs grapple/movement (+3 defense, then consumed). Compulsions can ask for a category. |
| `target` | one of: opponent, self | opponent: aimed at someone (rolls attack vs defense unless auto). self: never rolls (except vs_clinchers) and needs no defender. |
| `description` | text | How this character does it, for the narrator (required for peculiar actions). Shown in the fight TUI. Over 100 characters without a narration: a warning (the narrator line shows it in parentheses). |
| `narration` | text | Optional: what the turn summary says about the move instead of description. No numbers, no game words like 'turn'. Keep it to 100 characters. |

### Roll

| Field | Kind | What it does |
| --- | --- | --- |
| `range` | any of: apart, striking, clinch | Distances at which an opponent action is usable (empty = any). |
| `cost` | number | Stamina paid up front, hit or miss (0-6 for new actions). Everyone regains +1 at the start of their turn (not while winded); at 0 stamina, -2 attack and defense. |
| `auto` | yes / no | No roll: always succeeds (no crit). |
| `attack` | a stat, or `A\\|B` for the better of two | Attacker's stat: d10 + stat + to_hit + modifiers. 'A\|B' uses the better of the two. |
| `defense` | a stat, or `A\\|B` for the better of two | Defender's stat: d10 + stat + modifiers. Ties go to the defender; a margin of 5+ is a crit (+2 damage and on_crit). AGI defense is 2 lower when cornered. |
| `to_hit` | number | Attacker modifier, -3..3 for new actions. Each point is about 10% hit chance at even stats. |

### Damage and effects

| Field | Kind | What it does |
| --- | --- | --- |
| `damage` | dice (NdS) | Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a crit. |
| `damage_stat` | a stat: STR, AGI, END, TEC, WIT, NRV | Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, -1 at 2-3. A single stat. |
| `on_hit` | condition rows | Conditions on the defender when it lands. One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding it sets that instance). List bleeding twice for two instances. |
| `on_crit` | condition rows | Extra conditions on the defender on a crit (margin 5+). One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding it sets that instance). List bleeding twice for two instances. |
| `set_range` | one of: apart, striking, clinch | Distance between attacker and defender after a hit. On the grid clinch <-> striking changes only the grip; apart from striking or clinch steps the attacker one cell out of reach; striking or clinch on an action usable from apart closes in from 2 cells away first (tackle). |
| `move` | one of: dash, disengage | The action is the turn's movement on the grid. dash: up to twice the speed, zone of control applies (close_in: auto, no attack). disengage: rolled; on a hit up to the speed, free of the enemies next to them (back_off). Not with set_range or push. |
| `push` | number | On a hit the defender is pushed this many cells straight away from the attacker, stopping before a wall or someone else (shove: 1). Empty = no push. |
| `drag` | number | A clinch action: on a hit the attacker moves up to this many cells to the chosen cell and the defender follows into the cell behind, still clinched (drag: 2). Not with move, push or set_range. Empty = no drag. |
| `charge` | yes / no | +1 attack and +1 damage when this turn's move covered 2 or more cells in a straight line and ended next to the defender (tackle, lunge, ram). |
| remove from target (`remove_target_conditions`) | any of the conditions | On a hit the defender loses these. unconscious wakes them (dazed); compelled ends a compulsion. |
| `disarm` | yes / no | On a hit the defender drops what they hold (pair with requires.target_holding). |
| `heal` | dice (NdS) | Restores HP to the targeted character on a hit (an ally). Capped at max HP; a downed target pushed above 0 gets up but stays wounded. Keep it small (common help: 1d4). |

### Attacker

| Field | Kind | What it does |
| --- | --- | --- |
| `self_conditions` | condition rows | Conditions on the attacker: always for self actions, on a hit for opponent actions. One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding it sets that instance). List bleeding twice for two instances. |
| `on_miss_self` | condition rows | Conditions on the attacker when it misses (the price of a wild swing). One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding it sets that instance). List bleeding twice for two instances. |
| remove from self (`remove_self_conditions`) | any of the conditions | Removed from the attacker on success (pinned also releases the pin). |
| `self_damage` | number | The attacker loses this much HP (never below 1). |
| `stamina_gain` | number | Self actions: regain this + END // 4 stamina. Leaves them off_balance if an opponent is in reach. |
| `allow_prone` | yes / no | Usable while on the ground (prone, down). |
| `allow_pinned` | yes / no | Usable while pinned. |

### Requirements

| Field | Kind | What it does |
| --- | --- | --- |
| `requires.min_stat` | stat minimums | The attacker needs at least these stats (empty = no gate). Use it for skilled moves (throw TEC 5, kick AGI 4, compel WIT 7). |
| `requires.self_type` | any of: humanoid, beast, construct | The attacker must be one of these creature types. A common action whose self_type excludes a character isn't in their pool at all. |
| `requires.target_type` | any of: humanoid, beast, construct | The defender must be one of these creature types. |
| `requires.self_has` | any of the conditions | The attacker must have all of these conditions. |
| `requires.self_not` | any of the conditions | The attacker must have none of these. |
| `requires.target_has` | any of the conditions | The defender must have all of these (down: aim at someone at 0 HP; prone counts down and unconscious too). |
| `requires.target_not` | any of the conditions | The defender must have none of these. |
| `requires.target_has_any` | tag groups | The defender needs at least one group. Groups are separated by commas, conditions within a group joined with +: 'prone+dazed, unconscious'. |
| `requires.self_tags` | comma-separated words | The attacker must carry all of these tags (a fighter's or creature's `tags`: undead, armored, wolf...). Comma separated. |
| `requires.self_tags_any` | tag groups | The attacker needs at least one group of tags. Groups are separated by commas, tags within a group joined with +: 'undead+large, boss'. |
| `requires.target_tags` | comma-separated words | The defender must carry all of these tags. Comma separated. |
| `requires.target_tags_any` | tag groups | The defender needs at least one group of tags: 'undead+large, boss' = undead and large, or a boss. |
| `requires.self_tags_not` | comma-separated words | The attacker must carry none of these tags (a beast that won't bite its own: wolf). Comma separated. |
| `requires.target_tags_not` | comma-separated words | The defender must carry none of these tags (poison that does nothing to the undead: undead). Comma separated. |
| `requires.env_tag` | text | A scene tag that must be present (standard: wall, blinding; anything else must be passed with --env). |
| `requires.self_near` | comma-separated words | Map feature tags (wall, exit, tree...): the attacker stands on or next to a cell with every one of them. Comma separated; warned when no shipped map has the tag. |
| `requires.target_near` | comma-separated words | The same for the defender: next to every one of these features (wall_slam: wall). |
| `requires.holding_tag` | one of: light, heavy, swingable, throwable, breakable, sharp, ranged | The attacker must hold an object with this tag. |
| `requires.not_holding` | yes / no | The attacker's hands must be empty. |
| `requires.clinched` | yes / no | The attacker must be in a clinch with someone. |
| `requires.not_clinched` | yes / no | The attacker must not be in a clinch. |
| `requires.not_in_reach` | yes / no | Nobody is within striking range or in a clinch with the attacker (flee). |
| `requires.target_pinned_by_self` | yes / no | The defender must be pinned by the attacker (pair with submissions). |
| `requires.target_holding` | yes / no | The defender must be holding something. |
| `requires.target_pins_someone` | yes / no | The defender is holding someone down (pin or submission). Implied by interrupt. |

### Objects

| Field | Kind | What it does |
| --- | --- | --- |
| `picks_up` | yes / no | Self action that picks up an object from the ground pool (or a new scene object). |
| `held_damage` | yes / no | Damage comes from the held object (its own damage, else its requirements, else light 1d6 / heavy 1d10). Heavy + margin 3 dazes, sharp makes them bleed. Needs requires.holding_tag. |
| `held_after` | one of: drop, break_if_breakable | drop: thrown, leaves the hand hit or miss (one die step less). break_if_breakable: a breakable object breaks on a hit. |

### Submission

| Field | Kind | What it does |
| --- | --- | --- |
| `submission` | section on / off | A hold. Each hit adds 1 to the defender's progress; at lock_at they're locked (the hold's effects start, escaping is harder). Pair it with requires.target_pinned_by_self. Left with every field empty it is `true` (a plain lock after 2 hits). |
| `submission.lock_at` | number | Hits needed to lock it (default 2). |
| `submission.escape_penalty` | number | To-hit penalty (0-6) on the defender's escape moves (any action that removes pinned) while locked. |
| `submission.yield_check` | yes / no | One nerve check (d10 + NRV vs 8) the moment the lock closes; a fail makes them want to yield. |
| hold: stamina (`submission.hold.stamina`) | number | Stamina the locked defender loses at the end of each of their turns. |
| hold: damage (`submission.hold.damage`) | dice (NdS) | Damage the locked defender takes at the end of each of their turns (can down them). |
| hold: conditions (`submission.hold.conditions`) | condition rows | Conditions the locked defender gets at the end of each of their turns. One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding it sets that instance). List bleeding twice for two instances. |
| pass_out: at (`submission.pass_out.at`) | number | From this hit on (>= lock_at), each hit forces a check: d10 + check stat vs dc + (progress - at). A fail knocks them unconscious. Empty = no knockout. |
| pass_out: turns (`submission.pass_out.turns`) | number | How many of their own turns they stay unconscious (default 3). |
| pass_out: check (`submission.pass_out.check`) | a stat: STR, AGI, END, TEC, WIT, NRV | Stat for the pass-out check (default END). |
| pass_out: dc (`submission.pass_out.dc`) | number | Difficulty of the pass-out check (default 10). |

### Compel

| Field | Kind | What it does |
| --- | --- | --- |
| `compel` | section on / off | A mind game for high-WIT characters (gate it with min_stat WIT 7, contest WIT vs NRV). On a hit the defender may only use the given kind of action on their next turns. Expensive: cost 2-4. |
| `compel.category` | any of: strike, grapple, movement, defense, dirty, improvised, recovery | Categories the defender may use. |
| `compel.actions` | comma-separated words | Action ids the defender may use, comma separated (close_in, back_off). |
| `compel.target` | one of: free, actor, choose | free: any target. actor: must go after the compeller (provoking). choose: the compeller names who, when acting (never the defender). |
| `compel.turns` | number | How many of the defender's turns it lasts (1-5, default 1). The first is always obeyed, so N turns give N-1 resist checks. |
| `compel.min_margin` | number | Hit margin needed for it to take hold (default 0). |
| `compel.fallback` | one of: free, skip | When nothing they're compelled to do is legal: free = act normally that turn (default), skip = lose the turn. |
| resist: stat (`compel.resist.stat`) | a stat, or `A\\|B` for the better of two | End of each compelled turn but the last: d10 + this stat vs dc shakes it off (default NRV). |
| resist: dc (`compel.resist.dc`) | number | Difficulty to shake it off (default 8). A low dc makes a long duration fair. |
| `compel.broken_by_damage` | number | A hit of this much damage snaps them out of it (empty = never). |

### Interrupt

| Field | Kind | What it does |
| --- | --- | --- |
| `interrupt` | section on / off | The defender is holding someone down (pin or submission): on a hit everyone they hold is released. Needs the held characters' sheets in the scene. |
| `interrupt.range` | one of: apart, striking, clinch | Distance between the holder and each released character (default striking; clinch breaks the hold but keeps the grapple). |
| `interrupt.min_margin` | number | Hit margin needed to break the hold (default 0). |

### Special

| Field | Kind | What it does |
| --- | --- | --- |
| `flee` | yes / no | On a hit the attacker gets away and leaves the fight. Opponent action, range [apart], requires.not_in_reach (AGI vs AGI, cost 2). |
| `vs_clinchers` | yes / no | Self action that rolls attack vs defense against every opponent clinched with the attacker; it works only if it beats them all. Needs requires.clinched. |

<!-- end generated -->
