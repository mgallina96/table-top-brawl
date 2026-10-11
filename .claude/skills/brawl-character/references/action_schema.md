# Action schema and rules (mirrors resolve.py)

## Fields
| field | type | meaning |
|---|---|---|
| id | snake_case | unique within the character |
| name | str | short label, used in beats ("tries: rugby tackle") |
| description | str | how this character does it, for the narrator (required for peculiar actions) |
| category | strike, grapple, movement, defense, dirty, improvised, recovery | stances react to it (see below) |
| target | "opponent" (default) or "self" | self actions never roll |
| range | list of apart, striking, clinch | where an opponent action is usable |
| cost | int 0–6 | stamina |
| attack / defense | stat or "A\|B" (better of the two) | contest stats |
| to_hit | int −3..3 | attacker modifier |
| auto | bool | no roll, always succeeds |
| damage | "NdS" (S ∈ 4,6,8,10,12) | dice |
| damage_stat | stat | adds (stat − 4) // 2 |
| on_hit | list of cond or {"cond", "min_margin"} | conditions on the defender |
| on_crit | list | extra conditions on margin ≥ 5 |
| on_miss_self | list | conditions on the attacker when it fails |
| set_range | apart / striking / clinch | distance after a hit |
| self_conditions | list | applied to the attacker (self actions always, opponent actions on hit) |
| remove_self_conditions | list | removed from the attacker on success |
| self_damage | int | attacker loses HP (never below 1) |
| heal | "NdS" | restores HP to the targeted character on success (opponent actions only; can target an ally). Capped at max_hp. A downed target pushed above 0 HP gets up (flag `<name>:back_up`) but keeps `wounded`. Dead targets are never healed. Keep it small (1d4 like the common `help`) and give it a cost |
| disarm | bool | on a hit the defender drops what they hold. Pair with `requires.target_holding`. Falling prone also makes them drop it |
| stamina_gain | int | self actions; + END // 4; adds off_balance if an opponent is in reach |
| requires | object | see below |
| allow_prone / allow_pinned | bool | usable while on the ground / pinned |
| submission | bool | each hit adds 1 to the defender's submission_progress; at 2 → flag submission_locked |
| picks_up | bool | self action; needs `--object` when resolved: the name of an object lying on the ground (anything dropped, knocked loose or thrown lands in a shared pool, anyone can grab it) or a new object |
| held_damage | bool | damage from held object: swung light 1d6 / heavy 1d10, thrown light 1d6 / heavy 1d8; heavy + margin ≥ 3 → dazed; sharp → bleeding |
| held_after | "break_if_breakable" or "drop" | breakable objects break on a hit; "drop" = thrown, leaves the hand hit or miss |

Characters that are **down** (HP ≤ 0) can still be targeted, so an action can aim at them: `requires.target_has: ["down"]` (heals, first aid, finishers, checking a pulse) or `target_not: ["down"]` (moves that need a standing foe). Dead characters are never valid targets.

`requires` keys: `min_stat` (e.g. `{"TEC": 5}`), `self_has`, `self_not`, `target_has`, `target_not` (condition lists), `target_pinned_by_self` (bool), `env_tag` (scene tag passed with `--env`; standard: `wall`, `blinding`), `holding_tag` (light, heavy, swingable, throwable, breakable, sharp), `not_holding`, `not_clinched`, `target_holding` (defender must be holding something).

## Objects (held or lying on the ground)
An object is `{"name", "tags", ...}` with optional fields:
- `requires`: `{"STR": 5, "TEC": 4}`: stats needed to pick it up. Every entry must be met (hard gate, any stat).
- `damage`: `"1d10"`: its own swung damage dice. Thrown is one die step lower. If omitted, damage comes from the highest `requires` value (≤1 → 1d4, ≤3 → 1d6, ≤5 → 1d8, more → 1d10; thrown 1d4 / 1d6 / 1d8), and if there is no `requires` from the tags (`heavy` 1d10 swung / 1d8 thrown, otherwise 1d6).
- `range_mod`: see `ranged` below.
- `bleeds`: true → a hit with this object makes the target bleed (`sharp` objects always do; use `bleeds` for things that aren't sharp tools: a bullet, an arrow; a sling doesn't). Each hit adds a bleeding stack.
- `damage_stat`: stat that adds (stat − 4) // 2 to the damage, or `"STR|TEC"` for the better of two. Defaults to the action's (STR).
- tags: light, heavy, swingable, throwable, breakable, sharp, ranged. A `ranged` object (bow, pistol, sling) is used with the common `shoot` action (TEC vs AGI, cost 1, any range); ammunition is not tracked. `range_mod` is a to-hit modifier per distance for the weapon, `{"striking": -2, "clinch": -5}`: a pistol needs none (works in a clinch), a bow or rifle should be bad up close (clinch −4 to −6), a sniper rifle could add `"apart": 1`. Always give it an explicit `damage`; it can't be swung or thrown unless it also has `swingable`/`throwable`, and it never dazes. `damage_stat` is empty by default for shooting, so a gun's damage doesn't depend on STR. `heavy` or `requires.STR` ≥ 5 → dazed on margin ≥ 3 when swung; `sharp` → bleeding. A light object that needs skill is a `requires` on TEC plus an explicit `damage` (katana: `{"TEC": 6}`, `1d10`, `damage_stat` `TEC`; greatsword: `{"STR": 7, "TEC": 5}`, `1d12`, `STR|TEC`).
Use these on `starting_holding`. `starting_holding` can also be just the name of an object from `common_objects.json` (e.g. `"baseball bat"`, `"pistol"`, `"kitchen knife"`), which the builder expands; prefer that when one fits, and write a full object only for something personal (a mother's hardback library book). Dropped objects keep all their fields.

## Conditions (fixed vocabulary)
Actions may inflict (`on_hit`, `on_crit`, `on_miss_self`, `self_conditions`) only the conditions in the first table. `down` and `wounded` are set by the engine from HP; use them only in `requires` (`target_has`, `target_not`, `self_has`, `self_not`).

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
| pinned | 0 | −3 | until break_free / clinch ends; only allow_pinned actions |
| guarding | +3 defense vs strike, improvised, dirty | | until absorbed or owner's next turn |
| bracing | +3 defense vs grapple, movement | | until absorbed or owner's next turn |

### Engine-managed states (requires only)
| condition | attack | defense | meaning |
|---|---|---|---|
| down | 0 | −10 | HP ≤ 0. Can't act; counts as prone; attacks against them land almost automatically; still targetable |
| wounded | | | permanent mark left by a knockdown. Each knockdown adds a stack: −1 attack and −1 defense per stack, kept even after being helped up |

## Core rules
- HP = 18 + 2×END, stamina = 10 + END. +1 stamina at the start of each own turn (not while winded). Stamina 0 → −2 attack and defense.
- Contest: d10 + attack stat + to_hit + mods vs d10 + defense stat + mods (+3 stance). Ties to the defender. Margin ≥ 5 = crit: +2 damage and on_crit.
- When damage takes the defender to ≤ 30% HP: nerve check d10 + NRV vs 7 (first time) / 9 (after). A fail flags `wants_to_yield` unless `willing_to_yield` is false. The script never ends the fight.
- HP can go negative. At HP ≤ 0 the character is **down** (flag `<name>:down`, +1 knockdown/wounded stack). Further hits on a down character keep lowering HP. A heal that brings them above 0 HP gets them up (`<name>:back_up`, weakened).
- Below −(max_hp/2) the character is **dead** (flag `<name>:dead`): can't act, be targeted or be healed in any way. The encounter ends when all but one character are dead.

## Balance guide for unique actions
Score = (average damage + 1.5 × number of on_hit conditions + to_hit) / cost. Common strikes score 1.3–3.5; the builder warns above 4.5. Ways to pay for a strong effect: higher cost, negative to_hit, a `min_margin` on the condition, a requirement (range, holding, condition on the target), `on_miss_self`, or `self_damage`. Grapples without damage are balanced by what they set up (prone, pinned, clinch), so keep them at cost 2–4.

## Common pool
`common_actions.json` is the pool every character can always use (copy of the file shipped with resolve.py; includes `help`, which heals a downed target for 1d4). resolve.py checks legality: range, stamina, conditions, scene tags and `min_stat` gates (tackle STR 5, kick AGI 4, throw TEC 5, choke TEC 5). Peculiar actions must not reuse a common id.
