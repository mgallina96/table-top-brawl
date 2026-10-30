## Context

How bleeding works today, end to end (what this change generalises):

- **Table**: `vocab.CONDITIONS["bleeding"] = (0, 0, 5)`; `R.BEAT_COND["bleeding"] = "is bleeding"`; `ai.HARM["bleeding"] = 2.0`.
- **State**: `status["conditions"]["bleeding"]` is a list of remaining turns, one per instance (an old sheet stored an
  int: `R.bleeds()` reads both).
- **Applying**: every source ends in `R.apply(c, cond, ev, turns)`: a hit's `condition` steps (queued in `ctx.conds`,
  flushed together by `_flush()` through `apply_all()`), the held object's extras (`steps/harm._held_hit()`: `sharp` or
  `bleeds` gives "bleeding" through `ctx.extra`), a hold's `hold.conditions` (`apply_hold_effects()`), a cell effect's
  `conditions` (`apply_effect()`). `apply_all()` applies each non-bleeding condition once (the longest timer) and every
  bleeding entry as its own instance; `given()` reports `ConditionApplied(cause="action")` for the names it returns.
- **Ticking**: `end_turn()` calls `_tick_bleeding()` (1 HP per instance, straight off `hp`, no nerve roll, then
  `settle()`; a `Damaged(cause="bleeding")`) and then the timers (not for a condition in `fresh`, i.e. gained this turn).
  `upkeep_scene()` runs `end_turn()` for a fighter who can't act, so a downed fighter still bleeds.
- **Removing**: the `remove` step (`R.remove_condition()` pops the key: all instances); in a self action it emits
  `ConditionRemoved`, on the actor of an opponent action nothing.
- **AI**: `ai.trouble()` counts `harm_of(cond) * len(timer)` for bleeding; `trouble_of()` prices
  `ConditionApplied`/`ConditionRemoved` at `cond_trouble()` (one `HARM`); the `ConditionApplied` part is skipped when the
  target already has the condition, except bleeding (it stacks).
- **Words**: `Damaged(cause="bleeding")` has the flag "X loses N HP to bleeding" and the notice "X keeps bleeding"
  (`narration._damaged_flag/_notice`); `DOWN_KEEPS` keeps "bleeding" for someone who went down. The roster writes
  `bleeding ×n (timers)`, `band()` has `bleeding_stacks`, `mapview.marker()` tints a bleeding cell.
- **Cell effects**: a map entry's `effects` (`when` enter/stay/shoved, `check`, `conditions`, `damage`, `text`) are
  applied by `apply_effect()` (the check is the named roll `cell_check`); the AI prices them with `expect.effect_events()`
  and `ai.cells_harm()`.

Not in the way: the spread needs the clinch partners (`R.clinch_partners(c)`, ids) and the partner's fighter view
(`c.scene.by_id`); named dice exist (`dice.ROLLS`); the self action with a `remove` step exists (`get_up`).

## Goals / Non-Goals

**Goals:**
- Three conditions with the rules the author described, each rule in one place that every source goes through.
- Shipped content that uses them: terrain, objects, a few creature actions.
- The AI plays them sensibly: puts itself out when it pays, steers clear of fire cells, uses water on a burning fighter
  (itself or an ally) when that is on offer.
- No behaviour change for fights that never meet the new conditions: same dice, same words, same JSON keys.

**Non-Goals:**
- Fire that spreads over the map, cells that burn out, objects that burn (a wooden table is still a table).
- Antidotes, healing from poison, resistances.
- New step types (the action DSL covers it) and a new event type (existing events carry new causes).

## Decisions

### 1. The three conditions and their numbers

| | attack | defense | lasts | damage | stacks | notes |
|---|---|---|---|---|---|---|
| bleeding (as is) | 0 | 0 | 5 | 1 per instance | yes | |
| `burning` | 0 | 0 | 4 | 1 per instance | yes | put out, spreads, cancels `wet` |
| `poisoned` | 0 | 0 | 5 | 1 per instance | yes | nothing else |
| `wet` | 0 | 0 | 3 | none | no | cancels `burning`, slippery |

- **Burning is 4 turns, not 5**: it has two extra ways to hurt (it spreads, a cell can light it again) and extra ways out
  (put out, wetted). At 1 HP per instance per turn one instance is 4 HP, one bleed is 5. A stack of two burns costs one
  action to undo (one `put_out` ends every instance). No attack or defense modifier: "behaves like bleeding" was the
  brief; a pain malus can be added later with a number in `CONDITIONS`.
- **Poisoned is 5, identical to bleeding** by the brief. `Damaged(cause="poisoned")` is the only difference the rules see;
  the words and the markers differ. It has no put-out: it runs its course, which is what makes it different from
  burning in play.
- **Wet is 3 turns**: long enough to matter for a fight beside a fire, short enough that a puddle is not a status
  forever. It does no damage and has no attack/defense row; its effects are the cancel rule and slippery (decision 6).

*Alternatives:* burning at 2 HP per instance (fire is scarier, but a molotov would out-damage a pistol's bleed; the author
wanted "like bleeding"); burning 5 turns (with spread and the cells it would be the best damage over time in the game);
a per-condition damage table (`TICK = {"burning": 2}`): not added, every kind is 1 HP per instance and the table is easy
to add the day one differs.

### 2. One table for the stacking kinds

`vocab.STACKING = ("bleeding", "burning", "poisoned")`: the conditions whose stored value is a list of remaining turns,
one per instance. Everything that said `"bleeding"` for this reason reads the table:

- `R.instances(c, cond)` (the list, `[]` for none, an old int tolerated); `R.bleeds(c)` stays as
  `instances(c, "bleeding")` (the roster, `mapview` and tests call it).
- `apply()`: `if cond in STACKING: conditions[cond] = [*instances(c, cond), timer]`.
- `apply_all()`: the non-stacking conditions first, once each (the longest timer), then the stacking entries one instance
  each, in list order. It returns the names that were **stored** (decision 3), once each.
- `_tick_bleeding()` becomes `_tick_instances()`: for each kind of `STACKING`, in table order, the HP, a
  `Damaged(who, amount=n, cause=cond, max_hp)` and `settle()`, then the timers (not for `fresh`). A fighter who dies of
  one kind takes no HP of the next (the `dead(c)` check it has today).
- `_tick_conditions()` skips `STACKING` instead of `"bleeding"`.
- `band()` keeps `bleeding_stacks` and adds `burning_stacks` and `poisoned_stacks`.
- `ai.trouble()` multiplies by `len(timer)` for any stacking kind; `R.has()` already answers for a list.
- `balance.give()` gives a stacking kind a one-instance list `[3]` (today only bleeding), else a scenario built from
  `self_has: ["burning"]` would store an int.

*Alternative:* leave `bleeding` special and copy the code per kind (`_tick_burning`, `_tick_poison`): rejected, the brief
says the new kinds behave like bleeding, and a fourth kind then costs a table entry.

### 3. The cancel rule lives in `apply()`

`vocab.CANCELS = {"wet": "burning", "burning": "wet"}`. `R.apply(c, cond, ev, turns=None) -> bool` (whether the condition
was stored):

1. if `CANCELS[cond]` is on `c`: remove it (all instances) and emit `ConditionRemoved(who, condition=other,
   cause="cancel")`; then if `cond` is `wet` store it (soaked, and no longer burning); if `cond` is `burning` store
   nothing (a wet fighter is dried instead) and return False;
2. otherwise as today.

Every source calls `apply()`: the `_flush()` of a hit's condition steps, the held object's extras, a hold's conditions, a
cell effect, a spread, a fall's prone, `wake()`. So the rule holds for a bucket, a puddle, the pond, a molotov, a brazier
and a spread without each knowing it. What the callers report follows the return value:

- `apply_all()` returns only stored names, so `given()` reports no `ConditionApplied(burning)` for a wet fighter, and
  `TerrainEffect.conditions` lists what was stored (a wet fighter shoved into the Pit's brazier: no condition, the
  cell's own 1d6, and the notice that the fire dried them).
- Order inside one batch: non-stacking first, then stacking. A batch with `wet` and `burning` ends with `wet` applied and
  then `burning` cancelling it: nothing. Written in the spec; no shipped action does it.
- `fresh` (conditions the actor gained this turn, which don't tick) is the returned names, as now.

*Alternatives:* in `_flush()` only (misses cells and spreads, which don't go through it); in the `condition` step's
`apply` (same); a pre-pass in the core (a second place to forget). `apply()` is the one funnel, and `pinned` already has
its special case there.

### 4. Burning spreads in a clinch

At the end of a burning fighter's turn, after the burning damage and before the timers tick (inside `end_turn()`, so it
also runs for a skipped turn through `upkeep_scene()`), every clinch partner of the burning fighter
(`R.clinch_partners(c)` in `clinch_partners()` order, resolved in `c.scene.by_id`; a partner the scene lacks, or a dead
one, is skipped) rolls the new named roll `spread`: d10 + AGI against `vocab.SPREAD_DC = 9`. A total below the DC means
the partner catches fire: `apply(partner, "burning", ev)`, which the cancel rule turns into "dries off" for a wet partner.
Each roll is `dice.roll("spread", partner)`, reported as `Checked(check="spread")` with its `RollTotal`, and a stored burn
as `ConditionApplied(cause="spread", by=<the burning fighter>)`.

- The partner rolls, not the burner: it is the partner who may jump back; AGI is already the stat of a cell check against a
  hazard, and this is the same kind of thing. d10 + AGI against 9 is a 30% catch for AGI 5 (`(9 - 5 - 1) / 10`, the
  formula of `expect.fail_chance()`), 10% for AGI 8, 60% for AGI 2.
- At the end of the burner's turn because that is where the damage already happens (no new hook), and a fighter who
  clinches a burning one is exposed at the burner's turn end, not on the clinching action itself.
- A clinch and not "adjacent": the brief, and the clinch is the one relation the fighters chose, which makes `break_free`,
  a shove or a bucket meaningful answers (`put_out` needs no clinch).
- The partner's new instance has the full 4-turn timer; the burner's timers are unchanged.
- A partner who is down or unconscious is rolled for too (their AGI is their AGI); a pinned one burns like anyone.
- Seeded results of fights without a burning clinch do not change: the roll is drawn only then.

*Alternatives:* a flat 25% with no stat (simpler, but AGI would mean nothing on the one roll about getting away from
fire); spreading on the clinching action (the burner would have to be the actor); spreading to everyone adjacent (a crowd
would ignite in two turns).

### 5. `put_out` and `smother` are data

Both are common actions in `data/common/actions/actions.json`, made of steps that exist (no new step type):

```json
{"id": "put_out", "name": "stop, drop and roll", "description": "throws themselves down and rolls until the flames are out",
 "category": "recovery", "target": "self", "cost": 2, "allow_prone": true,
 "requires": {"self_has": ["burning"], "not_clinched": true},
 "on_hit": [{"step": "remove", "on": "self", "conds": ["burning"]},
            {"step": "condition", "on": "self", "cond": "prone"}]}
{"id": "smother", "name": "beat out the flames", "description": "slaps and smothers the flames on them with a jacket or bare hands",
 "category": "recovery", "target": "opponent", "range": ["striking", "clinch"], "cost": 2,
 "requires": {"target_has": ["burning"], "self_type": ["humanoid"]},
 "on_hit": [{"step": "remove", "conds": ["burning"]}]}
```

- Cost 2 stamina and the turn, the same as `get_up`; no roll, like `get_up` and `help` (rolling to put out your own fire
  makes a bad day worse). Prone afterwards is the price, and the reason the AI's value of a single instance is only just
  above it (decision 9). `allow_prone: true` because rolling on the ground works.
- `not_clinched`: you can't roll with someone wrapped around you (the same requirement as `get_up`, whose clinched twin is
  `scramble_up`). A burning fighter in a clinch has `break_free`, a shove, or a bucket: the spread has a price.
- `smother` is the simple ally version: any humanoid beside a burning fighter, no roll, no price. It is not hostile (like
  `help`, whose `target: "opponent"` also names allies). The AI signs the worth by side, so it beats out an ally's flames
  and never an enemy's.
- `remove` on the self reports `ConditionRemoved(cause="action")`; on the target `_take_off()` does the same.
- A fixture (`fixed: true`) has no common pool, so a brazier trap is neither put out nor smothered.

*Alternatives:* a `put_out` with a roll (AGI against 6): adds a failure state to a recovery action and a roll name for
little; a `put_out` that does not leave prone (too cheap: burning would be a one-stamina tax); making `smother` cost the
helper a burn (the brief said keep it simple).

### 6. `wet` is slippery

`vocab.SLIPPERY = {"footing": -1, "grip": 1}` and one function `R.slippery_term(target, a)` (a list of `[label, value]`
parts, empty for a dry target) used where a defense roll is built:

- **footing -1** against an action whose `on_hit` or `on_crit` gives the defender `prone` or pushes (`Q.push(a)`): a trip,
  a tackle, a shove. Label `slippery`.
- **grip +1** against an action that clinches or pins (a `clinch` step, or `pinned` on the defender): a grab is harder to
  hold on to. Label `slippery`. An action with both (the tackle) nets 0 and adds no part.
- The same -1 on the AGI check of a **cell effect** (`cell_check`, in `apply_effect()`) and of a **fall** (`fall_check`,
  in `fall()`), as a `wet` part of that check's `Roll`; `expect.fail_chance()` reads the same term so the AI's odds agree.
- The footing and grip terms enter `_defense_roll()`, so `opposed_scene()`, the AI's odds and the record's `parts` all see
  them. Escapes (`break_free`, `scramble_up`) are not changed.

Why this and nothing more: the brief asked for small. One point is about a tenth of a d10, and it points both ways so a
puddle is not simply bad. It gives the cancel rule a trade: stand in the puddle beside the brazier and the fire can't
hurt you, but you slip. On a cell check it shows for a clumsy fighter (a puddle's AGI 5: AGI 3 fails on d10 of 1 dry, 1
or 2 wet).

*Alternatives:* a flat defense -1 (`CONDITIONS["wet"] = (0, -1, 3)`: one table row, but no "slippery" story, and it hurts
against a bow); wet blocking `prone` altogether (too strong); no malus (the brief wanted one).

### 7. Objects inflict conditions: `inflicts`

A new object field `inflicts: list` of condition entries (a name or `{cond, min_margin, turns}`, the validator of a
`condition` step's entry). `bleeds: true` and `sharp` stay as they are (they mean `inflicts: ["bleeding"]`; no file
changes). `_held_hit()` returns the extra conditions as `(cond, turns)` pairs filtered by the roll's margin
(`R.cond_entries(entries, margin)`), so `StepCtx.extra` becomes a list of pairs and `_flush()` passes them on as they are.
The extras go after the action's own conditions, as now.

Shipped (all in `data/common/objects/objects.json`, mirrored in the skill):

| object | tags | damage | inflicts | used by |
|---|---|---|---|---|
| `torch` | light, swingable | 1d4 | `{"cond": "burning", "min_margin": 2}` | `swing_object` |
| `molotov` | light, throwable, breakable, molotov | 1d4 | `burning` | `throw_firebomb` |
| `water bucket` | throwable, swingable | 1d4, requires STR 3 | `wet` | `throw_object`, `swing_object` |
| `poisoned dagger` | light, sharp, swingable | 1d4 | `{"cond": "poisoned", "min_margin": 2}` | `swing_object` (and it bleeds: it is sharp) |

- `throw_firebomb` is a common action: `always: throw_held`; `on_hit: damage (held), break_held`; AGI against AGI, cost 2,
  range apart and striking, `requires.holding_tag: molotov`, humanoids only. A miss leaves the bottle on the target's cell,
  whole (it can be picked up again; see Risks). A hit uses it up.
- The torch's and the dagger's `min_margin: 2` keep a graze from lighting or poisoning (the dagger bleeds on any hit as a
  sharp object). The molotov always sets alight: it is one throw.
- The bucket is not breakable and lies on the target's cell after a throw: anyone can pick it up and throw it again. That
  is the bucket in the corner of a bar fight, and the walk to it is the price.
- A thrown object does one die step less (`held_dice`), and d4 is the floor of the ladder.

*Alternatives:* tags with fixed meanings (`fire` ignites, `wet` soaks): two more reserved words and no way to say "on
margin 2"; new actions for the torch and the bucket (the object should carry what it does, as `bleeds` does). `inflicts`
is the general form of the flag the objects already have.

### 8. Narration

New words (the flags keep their numbers as the bleeding flag does; the summary uses the notices, which have none):

| fact | flag | notice (summary) | beat |
|---|---|---|---|
| `Damaged(cause="burning")` | "X loses N HP to the flames" | "X keeps burning" | the flag |
| `Damaged(cause="poisoned")` | "X loses N HP to poison" | "X suffers from the poison" | the flag |
| `ConditionApplied(cause="spread")` | `<id>:caught_fire` | "X catches fire from Y" | same words |
| `ConditionRemoved(cause="cancel")` of `burning` | `<id>:doused` | "X is doused and the flames go out" | same |
| `ConditionRemoved(cause="cancel")` of `wet` | `<id>:dried` | "the fire dries X off instead of catching" | same |
| `Checked(check="spread")` | | | recorded as `spread_check` |

- `BEAT_COND`: `burning` "is on fire", `wet` "is soaked", `poisoned` "is poisoned": a hit that burns says "B is on fire", a
  puddle "B is soaked", and a cell effect without `text` reads the same (`terrain_sentences()`).
- `REMOVED_TEXT`: `burning` "{n} is no longer on fire" (a `put_out` or `smother`), `wet` "{n} is no longer soaked".
- `_r_removed` records only `cause == "action"`; a cancel is told by its own notice, so "B is soaked" and "B is doused and
  the flames go out" are two sentences of one turn, and not also "B is no longer on fire".
- `DOWN_KEEPS` adds `burning` and `poisoned` (it still matters about someone who just went down: they go on burning).
- A table `TICK_WORDS = {cond: (flag, notice)}` replaces the two `bleeding` branches of `_damaged_flag/_notice`.
- `Tell`s: `ConditionApplied` and `ConditionRemoved` gain a flag, notice and beat for their new causes; `FLAG_TEXT` gets
  `caught_fire`, `doused`, `dried`. `tests/test_events.py` checks every `Tell` and the digits.

### 9. The AI

- `HARM`: `burning` 3.5, `poisoned` 2.0 (each per instance, like bleeding's 2.0), `wet` 0.5 (the slippery malus; its gain
  against fire comes from the removal below, not from a negative `HARM`). `burning` sits above `prone` (3.0) plus the
  stamina of the action (2 x `STAMINA_WEIGHT`, 0.4), so with one instance `put_out` is worth a little above nothing and
  with two a lot; never enough to put out a fire before a kill shot.
- `trouble()` multiplies `harm_of(cond)` by `len(timer)` for every condition of `STACKING`. In `worth()`, the
  `ConditionApplied` part is skipped for a target who already has the condition except for `STACKING` kinds, and a
  `ConditionRemoved` of a stacking kind is worth all the instances (a `put_out` ends three burns at once).
- **The cancel rule in `expected()`**: one helper `expect.condition_facts(c, cond, on)` gives the facts of giving `cond` to
  `c`: its `ConditionApplied`, and when `CANCELS[cond]` is on `c` the `ConditionRemoved` of that one (for `burning` on a wet
  fighter, instead of the `ConditionApplied`). `Condition.expected` and `expect.effect_events()` call it, and
  `Damage.expected` is extended to the held object's conditions (`_held_hit()` extras: `inflicts` and also `sharp`'s
  bleeding, invisible to the AI until now). So a bucket on a burning ally is a gain and on an enemy a small loss, a
  torch on a wet enemy is damage only, and a puddle beside a burning fighter has a worth.
- **Cells**: fire cells are hazards by the existing machinery (`cells_harm()` prices a `ConditionApplied(burning)` with
  `HARM` times the chance of a failed check; with no check, in full), a puddle is a small gain for a burning fighter through
  the removal above. Nothing new in `ai.py` but the table.
- **Spread**: not modelled in `expected()` (it happens at the burner's turn end, not as an effect of a move); the playouts
  run `resolve()`, which plays it, so the cost of a clinch with a burning fighter shows in the moves they rank.
- **Allies**: `smother` has a `ConditionRemoved` on the target; `worth()` signs it by side. No readiness check
  (`ally_readiness` is for buffs).
- `tests/test_frozen_ai.py` is refrozen if it moves (the held-object extras and `HARM` are on purpose), the roster rerun in
  either case (task group 9).

### 10. Cells on the shipped maps

Cell effects keep the map data shape they have. The new terrain kind, `burning oil`, with the tile `fire`:

```json
"O": {"name": "burning oil", "tags": [], "tile": "fire", "light": 3, "light_color": "#ff9a3c",
      "effects": [{"when": "enter", "conditions": [{"cond": "burning", "turns": 3}]},
                  {"when": "stay",  "conditions": [{"cond": "burning", "turns": 3}]}]}
```

No check: stepping into flames burns. The `stay` effect adds another instance each turn a fighter ends on it, which is the
reason to leave. `turns: 3` keeps the cell's burn a notch under the default; the cell costs 1 (a fighter can run through).

| file (in `data/maps/`) | change |
|---|---|
| `851bc777-0191-4712-83bd-dc1c54a43226.json` (`Warehouse`) | legend `O` `burning oil`; cells (32,31) (33,31) (32,32) (33,32), and (19,18) (20,18) (19,19) |
| `29365e32-5dbd-424f-8eff-fe5558470687.json` (`The Pit`) | the brazier's `shoved` effect also gives `burning` (3 turns), text "is shoved into a brazier and catches fire" |
| `693e72f1-e56e-45f0-bf16-c6456deb635b.json` (`The Bar`) | the fireplace's `shoved` effect also gives `burning` (3 turns), text "is shoved against the fireplace, clothes alight" |
| `19834d62-f0b3-4362-a574-29ce4f6f4711.json` (`Night Alley`), `4ce2ccde-9ade-441d-bc38-86ca62661cdc.json` (`Alley Court`) | the puddle `~`: a second `enter` effect, `wet` (3 turns), after the slip |
| `800faa2c-d5c6-4594-8625-42176109eaad.json` (`Rec Center Court`) | `a wet patch` `~`: the same |
| `47e4da4d-4d47-40d5-a71f-02af83c1e383.json` (`Park Square`), `8259d53d-52f9-4491-ab91-9f914a95aa5d.json` (`City Park`) | `the pond` `w`: its `enter` and `shoved` effects also give `wet` |
| `aa5dc74f-daa8-487d-b0be-cda486e63c33.json` (`The Spike Bridge`) | `the stream` `w` and the puddle `~`: `enter` gives `wet` |

- A `shoved` brazier does 1d6 today and keeps it; burning is added. A wet fighter shoved into it is dried instead (the
  scenario the author named) and still takes the 1d6.
- Tileset: a tile `fire` in the dark tileset (`data/tiles/b870f305-3ec0-426a-ab86-61cf7d1b7025.json`: glyph `^^`, fg
  `#ff7a2a`, bg `#3d1d10`) and the light one (`1ff25f5b-332c-4f91-b57f-6dfd22a86070.json`: glyph `^^`, fg `#c04a10`, bg
  `#f6d8c4`). The ascii tileset has no named tiles (it draws the map's glyph), so it needs none. `^` is one column wide
  (`wcwidth`), as the tileset check wants; the glyph stays distinct from the spiked pit's `▲▲`.
- Glyph `O` is free on Warehouse (its glyphs: `#`, `.`, `D`, `/`, `P`, `C`).

### 11. Creatures

| creature (file in `data/common/creatures/`) | action | change |
|---|---|---|
| `devil` (`monsters.json`) | `hellfire_claw` | the `bleeding` step (margin 2) becomes `burning` (margin 2): its text already says burns that won't stop |
| `plague_rat` (`creatures.json`) | `dirty_bite` | adds `poisoned` (margin 2) after `bleeding` |
| `kunoichi` (`people.json`) | `poison_needle` | adds `poisoned` (margin 2) after `slowed` |

No fire-breather: the one candidate, the devil, already burns, and a ranged fire attack would want a rule for cells that
catch alight. No new creature, so no new rating line.

### 12. Cross-checks

- New rows in `CONDITIONS`, `BEAT_COND`, `ai.HARM`; no `STANCES`, no `SPEED`.
- `dice.ROLLS["spread"]` with its description; `docs/dev/testing.md`'s roll table gets its place (the end of the burning
  fighter's turn: after the burning damage, before the timers).
- No new status key (`conditions` carries the lists; `copy_status()` deep-copies lists); an old `fight.state` is valid.
- The `brawl-character` skill: `references/common_actions/actions.json` and `common_objects/objects.json` mirror the data;
  `references/action_schema.md` lists the conditions and the object fields (check it for `bleeds`).

## Risks / Trade-offs

- **`break_held` after `throw_held`** (the firebomb): `throw_held` puts the object on the target's cell at slot 7.0 and
  `break_held` at 9.5 removes "what the actor holds". The implementer checks what `ctx.held` and the ground hold at that
  slot and makes the break take the thrown copy off the ground; a test covers hit and miss. If that needs more than a few
  lines, ship the molotov as a plain `throw_object` object and let it lie after a hit.
- **A burning fighter and a puddle map**: Night Alley has four puddles; a burning fighter gets a free put-out by stepping
  in one. That is the point; the AI has no goal for it, it only takes one when a move's expected facts say so.
- **`Damage.expected` counts held-object conditions**: every sharp object's bleed becomes visible to the AI, so knife users
  score a little higher and `test_frozen_ai.py` may move. On purpose; refreeze and rerun the ratings.
- **Rating drift**: the devil, the plague rat and the kunoichi change a little; the roster rerun records the levels.
- **The common pool grows by three actions**: every sheet gains `put_out`, `smother`, `throw_firebomb`, all illegal until
  the fighter burns, a neighbour burns, or a molotov is held. `test_scenarios_make_every_shipped_action_legal` covers them
  through `give()` and `object_with("molotov")`.
- **Spread through a downed clinch partner**: a downed burning fighter in a clinch still ignites the one holding them;
  it ends when the clinch does.
- **Effect order on the puddles**: the shipped puddle slips first and wets second, so the first puddle's slip check is
  dry; the slippery term shows from the second.

## Open Questions

None left. Confirmed by the author (2026-10-30):

- Burning has no attack or defense malus (like bleeding).
- A missed molotov lies whole on its cell and can be picked up again; no fire left on cells (cells don't change
  during a fight).
- A downed burning fighter in a clinch still ignites the one holding them.
- The additions stay: `smother`, the object field `inflicts`, the wet cells on six maps.
- The firebomb breaks on a hit if the engine fix (the thrown copy leaves the ground) is small; otherwise the fallback
  of a plain thrown molotov left on the ground, recorded in "What changed in practice".

## What changed in practice

- **The firebomb engine fix was small**: `BreakHeld` after `ThrowHeld` takes the thrown copy off the target's cell
  (`_sweep()`), so a molotov that hits is gone and one that misses lies whole (tests cover both). `BreakHeld.expected`
  reports a zero-chance `ObjectBroke` for a thrown action (the throw already loses the object; counting the break too
  would charge the AI twice).
- **`_tick_bleeding()` became three functions**: `_damage_instances()` (HP, kind after kind), `_spread()` and
  `_tick_instances()` (timers), called in that order by `end_turn()`, so the spread sits after every damage tick and
  before every timer. `apply()` returns False only when nothing was given; `pinned` and a knocked-out `unconscious`
  still return True, as `apply_all()` always reported them.
- **`band()` adds `burning_stacks` / `poisoned_stacks` only when there are some.** `bleeding_stacks` stays always
  present. This keeps the CLI JSON of a fight without the new conditions byte for byte what it was, so
  `tests/test_narration_golden.py` is not updated.
- **`condition_facts()` lives in `steps/conditions.py`** and `expect.py` imports it (the design put it in `expect.py`,
  but `Damage.expected` needs it and `expect` imports the steps).
- **The brazier and the fireplace get a second `shoved` effect with no `text`** (`burning`, 3 turns), instead of a longer
  text on the damage effect. A wet fighter is then told only "the fire dries B off instead of catching", not "catches
  fire". The puddles' and ponds' wet effects are separate effects without a check, as designed.
- **`margin_thresholds()` adds a held object's `inflicts` margins**, so the AI's outcome classes split where a torch
  starts to burn. The object lines come from `Q.inflict_words()`.
- **Test data**: `put_out`, `smother`, `throw_firebomb`, the four objects, the `fire` tile and the map
  `elemental_yard.json` are in `tests/fixtures/data/`; the fixture map is listed by the editor, so `test_editor.py`'s
  two map-list assertions name it. `tests/test_steps_golden.py`'s sweep snapshot gained the three actions (84 added
  lines, none changed); `tests/test_dice.py` names the fifteenth roll, `spread`; `tests/invariants.py` checks every
  stacking kind is a list and that no fighter is wet and burning.
- **`put_out` stamina**: the spec scenario says a fighter with 6 stamina has 4 left; the turn's start gives +1, so the
  test starts at 5.
- **The skill builder** (`build_character.py`) knows the three conditions and `inflicts` in a `starting_holding`.
- **Doc budgets**: `docs/dev/engine.md` 12 to 13 KB and `narration.md` 4 to 5 KB (`tests/test_docs.py`), for the
  stacking and cancel rules and the tick words.
- **The AI**: `tests/test_frozen_ai.py` was refrozen (only the `suggest` snapshot moved: the sharp objects' bleeding is
  now seen by `Damage.expected`; the duels did not move). Roster ratings, `fights-rating ... -n 30 -j 6`, before and
  after: every sheet, wolf, cyclops and kunoichi unchanged (Marie-Claire 3.8, Pete 8.0, Hatsumi 5.1, Luz 5.9, Britney
  4.7, Julia 5.5, Zoie 5.6, Aida 5.2, Irina 3.6, Zoya 6.9, Aria 5.1, Lola 4.7, Daisy 4.9, wolf 5.7, cyclops 11.6,
  kunoichi 6.0); **devil 7.7 to 7.8** (hellfire claw burns) and **plague rat 2.2 to 2.6** (dirty bite poisons).
