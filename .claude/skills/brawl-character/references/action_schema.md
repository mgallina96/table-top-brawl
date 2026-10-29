# Action schema and rules (mirrors src/fights/engine/resolve.py)

## Fields
| field | type | meaning |
|---|---|---|
| id | snake_case | unique within the character |
| name | str | short label, used in beats ("tries: rugby tackle") |
| description | str | how this character does it, for the narrator (required for peculiar actions) |
| narration | str | optional: what the turn summary says about the move instead of `description`, when the in-game text and the narrator's should differ (the summary prints it in parentheses after the action's name). No numbers, no game terms like "turn" |
| category | strike, grapple, movement, defense, dirty, improvised, recovery | stances react to it (see below) |
| target | "opponent" (default) or "self" | self actions never roll, except `vs_clinchers` ones |
| range | list of apart, striking, clinch | where an opponent action is usable |
| cost | int 0–6 | stamina |
| attack / defense | stat or "A\|B" (better of the two) | contest stats |
| to_hit | int −3..3 | attacker modifier |
| auto | bool | no roll, always succeeds |
| damage | "NdS" (S ∈ 4,6,8,10,12) | dice |
| damage_stat | stat | adds (stat − 4) // 2 |
| on_hit | list of cond or {"cond", "min_margin", "turns"} | conditions on the defender. `min_margin` (default 0) asks for a better roll; `turns` overrides how many of the owner's turns it lasts (default: the conditions table; ignored by conditions that last until removed, like prone or pinned; for bleeding it sets just that instance). List bleeding twice for two instances |
| on_crit | list, same entries as on_hit | extra conditions on margin ≥ 5 |
| on_miss_self | list, same entries as on_hit | conditions on the attacker when it fails |
| set_range | apart / striking / clinch | distance after a hit |
| move | dash / disengage | the action is the turn's movement on the grid: `dash` goes up to twice the speed (zone of control applies, no attack: common `close_in`), `disengage` (rolled) gets away up to the speed on a hit, free of the enemies next to them (common `back_off`). Not with `set_range` or `push` |
| push | int ≥ 1 | on a hit the defender is pushed that many cells straight away from the attacker, stopping before a wall or someone else (common `shove`: 1) |
| drag | int ≥ 1 | clinch actions: on a hit the attacker moves up to that many cells to the chosen free cell (no zone of control) and the clinched defender follows into the cell behind them, still clinched, pins and holds kept (common `drag`: 2). Not with `move`, `push` or `set_range` |
| charge | bool | +1 attack and +1 damage when this turn's move covered 2 or more cells in one straight line and ended next to the defender (common `tackle`, creature `lunge`, `ram`) |
| self_conditions | list, same entries as on_hit | applied to the attacker (self actions always, opponent actions on hit) |
| remove_self_conditions | list | removed from the attacker on success |
| self_damage | int | attacker loses HP (never below 1) |
| heal | "NdS" | restores HP to the targeted character on success (opponent actions only; can target an ally). Capped at max_hp. A downed target pushed above 0 HP gets up (flag `<name>:back_up`) but keeps `wounded`. Dead targets are never healed. Keep it small (1d4 like the common `help`) and give it a cost |
| disarm | bool | on a hit the defender drops what they hold. Pair with `requires.target_holding`. Falling prone also makes them drop it |
| stamina_gain | int | self actions; + END // 4; adds off_balance if an opponent is in reach |
| requires | object | see below |
| allow_prone / allow_pinned | bool | usable while on the ground / pinned |
| submission | true or object | a hold. Each hit adds 1 to the defender's hold progress (kept in the fight's state, not on the sheet); at `lock_at` (default 2) the flag `<name>:submission_locked` is raised and the hold's effects start. `true` = a plain lock after 2 hits. Object keys: `lock_at` (1–5), `escape_penalty` (0–6: to-hit penalty on the defender's escape moves, i.e. any action that removes `pinned`, while locked), `hold` (`{"stamina": n, "damage": "1d4", "conditions": [...]}`: paid by the defender at the end of each of their turns while locked; damage can down them), `pass_out` (`{"at": n, "turns": 3, "check": "END", "dc": 10}`: from hit `at` on, each hit forces a d10 + stat check against `dc + (progress − at)`; a fail makes them **unconscious** for `turns` of their own turns), `yield_check` (true: one NRV check, d10 + NRV vs 8, the moment the lock closes; a fail flags `wants_to_yield`). Pair it with `requires.target_pinned_by_self`. Progress and the lock reset when the pin is released, the clinch ends, the defender goes down or an interrupt breaks the hold |
| remove_target_conditions | list | on a hit the defender loses these. `unconscious` wakes them (dazed). Pair with `requires.target_has: ["unconscious"]` for a "wake them up" move (common `shake_awake`) |
| interrupt | object `{"range", "min_margin"}` | the defender is holding someone down (pin or submission): on a hit the hold on every character they hold is released (pin, lock, progress) and the distance between the holder and each of them becomes `range` (apart / striking / clinch, default striking: `clinch` breaks the hold but keeps the grapple). `min_margin` (default 0) asks for a better roll. `set_range` still sets the distance between attacker and defender. Needs the held characters' sheets in the scene (`--with`) and implies `requires.target_pins_someone` (common `pull_off`) |
| compel | object | a mind game for high-WIT characters (gate it with `requires.min_stat: {"WIT": 7}`; contest WIT vs NRV or `NRV\|WIT`). On a hit the defender is **compelled**: on their next `turns` own turns (1–5, default 1) they may only use actions of `category` (one or a list) or the listed `actions` ids. `target`: `free` (any target, default), `actor` (must go after the compeller: provoking) or `choose` (the compeller names who they must go after when acting: `--compel-target NAME`; never the defender, may be the compeller). Self actions ignore the target. `min_margin` (default 0) asks for a better roll. `fallback` decides what happens when nothing they're compelled to do is legal (out of range, pinned, target dead): `free` (default) they act normally that turn, `skip` they lose the turn. `resist` (`{"stat": "NRV", "dc": 8}`, required): at the end of each of their compelled turns that isn't the last, d10 + stat vs dc, a success shakes it off (`<name>:shook_off`); the first compelled turn is always obeyed, so `turns: N` gives N−1 checks. `broken_by_damage` (int, optional): a hit of that much damage snaps them out of it. Once applied it is independent of the compeller (their going down changes nothing); if the forced target dies or leaves, only the target is dropped. A new compel replaces the old one; flag `<name>:compelled`. Expensive: cost 2–4; a low `dc` makes a long duration fair |
| flee | bool | on a hit the attacker gets away and leaves the fight (`<name>:fled`). Opponent action with range `["apart"]` and `requires.not_in_reach`: the defender is the one they outrun (common `flee`, AGI vs AGI, cost 2) |
| vs_clinchers | bool | self action that rolls `attack` vs `defense` against every opponent clinched with the attacker (who can still act); it works only if it beats all of them. Pair with `requires.clinched` (common `scramble_up`: getting up off the floor in a clinch, AGI\|STR vs STR\|TEC) |
| picks_up | bool | self action; needs `--object` when resolved: the name of an object lying on the ground (anything dropped, knocked loose or thrown lands in a shared pool, anyone can grab it) or a new object |
| held_damage | bool | damage from held object: swung light 1d6 / heavy 1d10, thrown light 1d6 / heavy 1d8; heavy + margin ≥ 3 → dazed; sharp → bleeding |
| held_after | "break_if_breakable" or "drop" | breakable objects break on a hit; "drop" = thrown, leaves the hand hit or miss |

Characters that are **down** (HP ≤ 0) can still be targeted, so an action can aim at them: `requires.target_has: ["down"]` (heals, first aid, finishers, checking a pulse) or `target_not: ["down"]` (moves that need a standing foe). Dead characters are never valid targets.

`requires` keys: `self_tags` / `target_tags` (lists: the attacker / defender must carry every one of these character tags, the sheet's or creature's `tags`), `self_tags_any` / `target_tags_any` (they need at least one entry; an entry is a tag or a list of tags that must all be there: `[["undead", "large"], "boss"]` = undead and large, or a boss), `self_tags_not` / `target_tags_not` (lists: the attacker / defender must carry none of these tags, e.g. poison that does nothing to the `undead`), `min_stat` (e.g. `{"TEC": 5}`), `self_has`, `self_not`, `target_has`, `target_not` (condition lists), `target_pinned_by_self` (bool), `env_tag` (scene tag passed with `--env`, or listed in the map's `tags`; standard: `blinding`), `self_near` / `target_near` (lists of map feature tags such as `wall`, `exit`, `tree`: the attacker / defender stands on or next to a cell with every one of them), `holding_tag` (light, heavy, swingable, throwable, breakable, sharp), `not_holding`, `not_clinched`, `clinched` (the attacker is in a clinch with someone), `target_holding` (defender must be holding something), `target_pins_someone` (the defender is holding someone down; needs the other sheets in the scene), `not_in_reach` (nobody is within striking range or in a clinch with the actor), `self_type` / `target_type` (lists of creature types, `humanoid` or `beast`: the attacker / defender must be one of them; a sheet without `creature_type` is humanoid).

## Objects (held or lying on the ground)
An object is `{"name", "tags", ...}` with optional fields:
- `requires`: `{"STR": 5, "TEC": 4}`: stats needed to pick it up. Every entry must be met (hard gate, any stat).
- `damage`: `"1d10"`: its own swung damage dice. Thrown is one die step lower. If omitted, damage comes from the highest `requires` value (≤1 → 1d4, ≤3 → 1d6, ≤5 → 1d8, more → 1d10; thrown 1d4 / 1d6 / 1d8), and if there is no `requires` from the tags (`heavy` 1d10 swung / 1d8 thrown, otherwise 1d6).
- `range_mod`: see `ranged` below.
- `bleeds`: true → a hit with this object makes the target bleed (`sharp` objects always do; use `bleeds` for things that aren't sharp tools: a bullet, an arrow; a sling doesn't). Each hit adds a bleeding stack.
- `damage_stat`: stat that adds (stat − 4) // 2 to the damage, or `"STR|TEC"` for the better of two. Defaults to the action's (STR).
- tags: light, heavy, swingable, throwable, breakable, sharp, ranged. A `ranged` object (bow, pistol, sling) is used with the common `shoot` action (TEC vs AGI, cost 1, any range); ammunition is not tracked. `range_mod` is a to-hit modifier per distance for the weapon, `{"striking": -2, "clinch": -5}`: a pistol needs none (works in a clinch), a bow or rifle should be bad up close (clinch −4 to −6), a sniper rifle could add `"apart": 1`. Always give it an explicit `damage`; it can't be swung or thrown unless it also has `swingable`/`throwable`, and it never dazes. `damage_stat` is empty by default for shooting, so a gun's damage doesn't depend on STR. `heavy` or `requires.STR` ≥ 5 → dazed on margin ≥ 3 when swung; `sharp` → bleeding. A light object that needs skill is a `requires` on TEC plus an explicit `damage` (katana: `{"TEC": 6}`, `1d10`, `damage_stat` `TEC`; greatsword: `{"STR": 7, "TEC": 5}`, `1d12`, `STR|TEC`).
Use these on `starting_holding`. `starting_holding` can also be just the name of an object from `common_objects/` (e.g. `"baseball bat"`, `"pistol"`, `"kitchen knife"`), which the builder expands; prefer that when one fits, and write a full object only for something personal (a mother's hardback library book). Dropped objects keep all their fields.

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
| bolstered | +2 | +1 | 2; egged on by allies. Give it to someone else with an opponent action (`auto`, category recovery; e.g. a rat's `swarm_bolstering`, `requires.target_type: ["beast"]`). Doesn't stack: applying it again restarts the timer |
| slowed | 0 | 0 | 2; speed ×0.5 (rounded half up, at least 1), e.g. the common `leg_kick` |
| rooted | 0 | 0 | 1; speed ×0: no movement of their own (no free move, dash, disengage, closing in, slipping away, move after the action or flee), but they can still act where they stand and still be shoved, dragged or thrown. E.g. the common `stamp_foot` on a margin of 2 |
| hastened | 0 | 0 | 2; speed ×1.5 (rounded half up), e.g. the common `sprint` (a self condition) |
| unconscious | 0 | −10 | 3 (`turns` sets it); knocked out cold: by an action (a knockout blow: `on_crit: [{"cond": "unconscious", "turns": 2}]`, or `on_hit` with a high `min_margin`) or by a submission's `pass_out`, both the same way (`<name>:unconscious`, drops what they hold, any hold on them ends). Can't act and counts as prone, but HP stays above 0 and there is no knockdown or wounded stack. Their pin outlasts it (the holder can follow up). The timer runs on their own skipped turns; when it ends, or a later hit of 4+ damage or a `remove_target_conditions: ["unconscious"]` action reaches them, they come to (`<name>:woke_up`) dazed. The blow's own damage doesn't wake them; going down or dying ends it. Strong: keep it behind a crit or a big margin and a high cost |

### Engine-managed states (requires only; `compelled` can also be removed with `remove_target_conditions`)
| condition | attack | defense | meaning |
|---|---|---|---|
| down | 0 | −10 | HP ≤ 0. Can't act; counts as prone; attacks against them land almost automatically; still targetable |
| compelled | 0 | 0 | set by a `compel` action (see above), timer = its `turns`. Can be removed with `remove_target_conditions: ["compelled"]` (an ally snapping them out of it) |
| wounded | | | permanent mark left by a knockdown. Each knockdown adds a stack: −1 attack and −1 defense per stack, kept even after being helped up |

## Core rules
- HP = 18 + 2×END, stamina = 10 + END. +1 stamina at the start of each own turn (not while winded). Stamina 0 → −2 attack and defense.
- Contest: d10 + attack stat + to_hit + mods vs d10 + defense stat + mods (+3 stance). Ties to the defender. Margin ≥ 5 = crit: +2 damage and on_crit.
- When damage takes the defender to ≤ 30% HP: nerve check d10 + NRV vs 7 (first time) / 9 (after). A fail flags `wants_to_yield` unless `willing_to_yield` is false, and compels them for 3 turns to only `break_free`, `back_off` or `flee` (whichever works; if none does they act freely), with an NRV check vs 9 at the end of each of those turns to steady themselves (`<name>:steadied`, also raised when the 3 turns run out). A successful `flee` takes them out of the fight. The script never ends the fight.
- HP can go negative. At HP ≤ 0 the character is **down** (flag `<name>:down`, +1 knockdown/wounded stack). Further hits on a down character keep lowering HP. A heal that brings them above 0 HP gets them up (`<name>:back_up`, weakened).
- Below −(max_hp/2) the character is **dead** (flag `<name>:dead`): can't act, be targeted or be healed in any way. The encounter ends when all but one character are dead.

A holder who can't act (down, unconscious) lets go: whoever they pinned is released (the clinch stays); the dead let go of everybody (distance `apart`).

## Balance guide for unique actions
Score = (average damage + 1.5 × number of on_hit conditions + to_hit) / cost. Common strikes score 1.3–3.5; the builder warns above 4.5. Ways to pay for a strong effect: higher cost, negative to_hit, a `min_margin` on the condition, a requirement (range, holding, condition on the target), `on_miss_self`, or `self_damage`. Grapples without damage are balanced by what they set up (prone, pinned, clinch), so keep them at cost 2–4.

## Common pool
`common_actions/` (every `.json` file in it and its subfolders, each with an `actions` list) is the pool every character can always use, minus the actions whose `requires.self_type` excludes their creature type (hand, object and speech moves are humanoid only; a beast keeps movement, `break_free`, `guard`, `brace`, `catch_breath`, `get_up`, `scramble_up`, `wait`, `tackle`, `pin`, `press`, `fear`) (copy of the repo's `data/common/actions/`; includes `help`, which heals a downed target for 1d4). The resolver checks legality: range, stamina, conditions, scene tags and `min_stat` gates (tackle STR 5, kick AGI 4, throw TEC 5, choke TEC 5, arm_bar TEC 5, compel_duel WIT 7). The pool also has `compel_duel` (from apart, WIT vs NRV: on a hit the defender's next turn must be `close_in` towards the caller), `get_up` (automatic, only when nobody is clinched with them) and `scramble_up` (getting up in a clinch: must beat every clinching opponent, so a takedown in a clinch gives the holder a chance to `pin`), `pull_off` (interrupt a hold), `shake_awake` (wake someone unconscious) and the two submissions `choke` (locks after 2 hits, can knock out) and `arm_bar` (hurts every turn, no knockout). Peculiar actions must not reuse a common id.
