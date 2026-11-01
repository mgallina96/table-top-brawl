## Context

An object is one dict (`schema.GameObject`) wherever it is: on the ground, in `holding`, in a sheet's starting hands,
in `data/common/objects/`. It is copied whole on every move, and a hit reads its fields: `damage`, `inflicts`, tags such
as `breakable` (`break_held`) or `molotov` (`throw_firebomb`). Actions find it through `requires.holding_tag`, and
`balance.scenario()` arranges one with `object_with(tag)`. Healing already exists as the `heal` step (slot 16, the
roll named `heal`, `Healed` and `BackUp`), and the `remove` step ends conditions (`shake_awake` wakes someone that way).
A self action has no target (`ctx.target` is None); an opponent action may target anyone, an ally included (`help`).

The next changes (inventory, then equipment) put objects in a bag and give them passive effects. This change keeps to
the hand.

## Goals / Non-Goals

**Goals:**
- An object says what using it does (`use`) and how many times (`uses`); one step and two common actions use any
  consumable on yourself or on someone next to you.
- Same seed, same outcome for every fight without a consumable (no change to existing actions, slots or dice).
- The AI uses a consumable when it's worth it, with no special code beyond pricing what `expected()` reports.

**Non-Goals:**
- No inventory, no bag, no "use from the belt" (next change). No passive or worn effects (equipment change).
- No consumable-specific actions per item (a "drink" action, an "apply" action): one generic pair.
- No ammunition for ranged objects, no recharge, no buying or looting rules.

## Decisions

**1. The effect lives in the object, read by one step (not one action per item).**
`use: {heal?: dice, stamina?: int ≠ 0, remove?: [cond], gives?: [cond | {cond, turns?, check?}], hurt?: int ≥ 1 |
{hp, check?}}`, at least one key, and `uses: int ≥ 1` (absent: 1). This mirrors `inflicts`: the object carries the
effect, a generic action applies it. One record holds the good and the bad together: a field dressing heals and
slows, moonshine gives stamina and may poison, an adrenaline shot costs HP. A negative `stamina` takes stamina (to 0
at the least); `hurt` takes HP, never below 1, like `self_damage`, so a consumable can't down or kill whoever uses it.
*Alternative:* tag-specific actions like `throw_firebomb` (a `bandage` tag and a `bandage_up` action). Rejected: every
new consumable would need a new common action, the editor couldn't make one, and the AI would see a dozen near-copies.
*Alternative:* `use` as a list of ordinary steps. Rejected: steps have slots, lists and margins that mean nothing
here, and `Q.plan()` caches an action's steps by identity, which an object's steps would break.

**1b. A downside can be resisted with a check, not a flat chance.**
A `gives` entry and `hurt` may carry `check: {stat, dc}` — `schema.Check`, the shape cell effects already use: the
person it is used on rolls d10 + the stat (`STR|END` takes the higher), and meeting `dc` avoids that one downside.
Each entry rolls on its own, in list order, `hurt` last; the roll is named `use_check` (in `dice.ROLLS`) and reported
as `Checked(check="use_check", ...)`, so a test scripts `{"use_check": 4}` and the narration tells a pass. A sturdy
fighter shrugs moonshine off where a frail one doesn't, which a flat chance can't say. *Alternative:* an opposed roll
like an attack. Rejected: nobody rolls against a bottle; the engine's unopposed resistance (cell effects, falls,
fire spreading, a compulsion's resist) is d10 + stat against a DC. *Alternative:* `chance` (a flat percentage).
Rejected for now: one mechanism is enough, and a check with a low DC is nearly a chance. Benefits carry no check: a
benefit that "works if you pass" is a weaker benefit.

**2. The tag `consumable` marks it, and the schema keeps tag and `use` together.**
The common actions require `holding_tag: "consumable"`, so legality, the action list, `balance.scenario()` and the
AI's move listing work unchanged. `GameObject` validates: `use` without the tag, the tag without `use`, or `uses`
without `use` are errors (`lint_object()` shows them in the editor). *Alternative:* a new predicate `holding_use`.
Rejected: it duplicates `holding_tag` everywhere it is read.

**3. One step `use_held`, slot 16.5, in `on_hit` of self and opponent actions.**
After `heal` (16) and before the damage dealt and the end of the turn, so it can lift someone up exactly like `help`.
On whom: the actor in a self action, `ctx.target` in an opponent action. In order, benefits first, then the
downsides: heal (a new roll named `use`, in
`dice.ROLLS`, so a test scripts `{"use": 5}` apart from a `heal` step's roll; on the person, capped at max HP, `Healed`, `BackUp` when it lifts a downed fighter: shared with `Heal.apply` through one
helper in `resolve.py`, not copied), stamina (capped, reported in `ItemUsed`), `remove` (`ConditionRemoved` each, a pin
or a condition through `R.remove_condition()`), `gives` (each entry's check first when it has one; given through `R.apply_all()` + `R.given()`, so `wet`/`burning`
cancel as for every source), `hurt` (its check first; HP lost, never below 1, `Damaged(cause="use")`). Removals run
before gives, so an item that both ends and gives a condition ends up giving it. A dead person gets nothing and no use is spent. `check`: the held object has a `use` ("nothing to
use in hand" otherwise, for an action whose `requires` forgot the tag). `expected()`: `Healed` (exact dice), `BackUp`,
`"stamina"` (positive or negative), `ConditionRemoved` per condition actually present, `ConditionApplied` per given
and `Damaged` for `hurt`, each downside with `p` the exact chance of failing its check (d10 + the person's stat below
`dc`; 1 without a check), all `on` the person.
`arrange()`: when `object_with("consumable")` finds none (a pool without consumables), the actor holds a made-up
`{"name": "consumable object", "tags": ["consumable"], "use": {"stamina": 1}}`, so the scenario is legal and valid.

**4. Spending a use.** After the effects the actor's held copy has `uses` lowered by one and `ItemUsed(by, on, item,
left)` is emitted; at 0 the hand is empty (`holding = None`: gone, never dropped). `uses` is written into the record
even when it was absent (1 → 0 → gone, so nothing to write); a 3-use flask in hand after one sip has `"uses": 2`, and
dropping or throwing it carries that.

**5. Two common actions.**
- `use_item` "use what's in hand": recovery, self, cost 1, `requires {holding_tag: consumable, self_type: [humanoid]}`,
  `on_hit [use_held]`.
- `use_item_on` "use it on them": recovery, opponent, range `[striking, clinch]`, cost 2, automatic (no `roll`),
  `requires {holding_tag: consumable, self_type: [humanoid]}`, `on_hit [use_held]`. Works on a downed or unconscious
  person (no `target_has`): someone out cold can only be helped this way.

Neither has `allow_prone`: you get up first. Cost 1 for yourself keeps it cheaper than `help` for an ally (2).

**6. Common consumables** (`data/common/objects/objects.json`, mirrored into the skill):

| name | tags | uses | use |
|---|---|---|---|
| bandage | light, consumable | 2 | remove bleeding |
| field dressing | light, consumable | 1 | heal 2d4, remove bleeding, gives slowed |
| painkillers | light, consumable | 1 | heal 2d4 |
| antidote | light, breakable, throwable, consumable | 1 | remove poisoned |
| smelling salts | light, consumable | 2 | remove dazed, rattled, unconscious |
| hip flask | light, throwable, consumable | 3 | stamina 3 |
| moonshine | light, throwable, breakable, consumable | 1 | stamina 6, gives poisoned (END check, dc 9, avoids) |
| adrenaline shot | light, consumable | 1 | stamina 4, gives hastened, hurt 2 |

Smelling salts are not a second `shake_awake` (which wakes an ally for cost 1 with no item): nothing else ends
`dazed` or `rattled`, so they clear your own head, and waking someone is a bonus.

The fixtures' common objects (`tests/fixtures/data/common/objects/`) get `bandage`, `painkillers`, `smelling salts`
and `moonshine` with the same records, and the fixtures' actions get the two actions, so tests and `balance.scenario()` find them.

**7. Words.** `ItemUsed` in `TELL`: beat "A uses the bandage" / "A uses the bandage on B", "…, the last of it" when
`left` is 0; summary notice none (the `Healed`, `BackUp` and `ConditionRemoved` it brings are told already). A passed check is `Checked`, told as "<person> shrugs off the <item>"; a failed one is told by the
condition or the damage it lets through. The details pane's line from `describe()`: "Uses the held object: heals
2d4, ends bleeding, slows (2 uses left)", a checked downside with its avoidance ("poisons, END 9 avoids"), with the
held object, "Uses the held object (what it does depends on it)" without one.

**8. The AI** lists the moves as for any action. It values them through the effects `expected()` reports; healing,
stamina and conditions ended are already priced for `help`, `catch_breath` and `remove` on the actor or the target.
Where the pricing ignores one of them `on: "self"` or on an ally, the implementer adds it in the same place (`ai.HARM`
for conditions, the healing term for HP). Downsides are priced like any harm to that person, weighted by the chance of failing
the check, so an AI fighter with END 7 drinks the moonshine when it needs stamina and one with END 2 leaves it. A
consumable used on a foe is priced as helping a foe (negative), so it doesn't happen; one whose downsides outweigh
its benefits could be used on a foe on purpose, which is fine. Nobody holds a consumable in the frozen fixtures, so the snapshots should not move; if they do, refreeze.

**9. Editor and fight screen.** The object form gets `uses` (integer, empty = 1) and five rows under a "Use" section,
`use.heal` (dice), `use.stamina` (integer, negative takes), `use.remove` (condition list), `use.gives` (condition
rows with `turns` and an optional check stat and dc), and `use.hurt` (HP, with an optional check stat and dc), which
together write `use` (all empty: `use` removed). The fight screen's held-object text adds "×N" for a consumable
with more than one use left ("bandage ×2").

## Risks / Trade-offs

- [The AI wastes a consumable (painkillers at full HP)] → `expected()` reports the dice as `heal` does, and the AI's
  healing value counts only the HP that is missing; a test checks a full-HP fighter doesn't pick `use_item` for
  painkillers. Anything else is fixed as it shows up in play.
- [`uses` mutated on a shared dict] → the step changes the actor's own working copy (`ctx.sa["holding"]`), as
  `break_held` does; tests check that the ground or a sheet's start is never touched.
- [A consumable with a downside kills by a thousand cuts] → `hurt` never goes below 1 HP; poison and burning given
  by `gives` can still down someone over time, as they do from any source.
- [A made-up arrange object leaks into data] → only `balance.scenario()` builds it, never saved.
- [Same seed, same outcome] → no existing action, step or slot changes; `test_the_steps_play_in_the_engines_slots_not_the_lists_order`
  and the frozen AI snapshots catch an accident.

## Migration Plan

No migration: `use` and `uses` are new optional fields; old objects, sheets and fight folders load unchanged.

## Open Questions

None blocking. Later: an inventory (next change) lets `use_item` take from the bag; equipment reuses `use`'s effect
vocabulary for passive effects where it fits.

## What changed in practice

- **Stamina gained on yourself is priced like catching breath.** The AI had no gain term for stamina on the actor:
  `"stamina"` meant the action's cost, and catching breath is a flat `LOW_BREATH` when low. Priced at `STAMINA_WEIGHT`
  a point, moonshine (6) was worth 1.2 and lost to a free catch breath (5.0), so "Moonshine for the sturdy" could not
  hold. `use_held` reports a gain as `"stamina"` with a negative value and `what="use"` (so `facts()` keeps it apart
  from the cost), and `ai.stamina_gain_worth()` makes it worth `LOW_BREATH` per `BREATH` (4, the common catch's base)
  points when the person is low on stamina, `STAMINA_WEIGHT` a point otherwise. On a target it is the plain trouble
  (`_worth_target` gained a `"stamina"` branch); `_worth_self` gained `Healed` and `BackUp` (it ignored them on
  oneself). `idle()` doesn't count a `use_held` move as idle.
- **Smelling salts wake and clear.** Waking (`R.wake()`) dazes; with the removals in list order, salts on someone out
  cold left them dazed. `use_held` takes `unconscious` off first, whatever the order, so the `dazed` of the same list
  clears the grogginess (the data keeps the spec's order, which the editor's tick list also writes).
- **Words.** `Healed` on the actor in a self action fills `healed_self` (the summary says "A recovers a little"; the
  beat leaves the number out, so "The last painkillers" has no digit), and a turn's heals add up in `healed`. The beat
  of `ItemUsed` on someone else also says what it ended ("Bruno is no longer bleeding"): the beat lists no removed
  condition otherwise, and changing that would move the golden beats. `hurt` is `Damaged(cause="use")`, told as
  "<name> is hurt by it". `ItemUsed` carries `stamina`, the change it made (the design said stamina is reported there).
  The CLI record lists the uses under `used`.
- **`hurt` lowers HP directly**, not through `R.hurt()`: that would roll a nerve check at low HP, which no consumable
  should bring.
- **The editor** shows `use.remove` as a tick list (kind `multi`), `use.gives` as condition rows with a stat and a dc
  (kind `gives`, `CondRow` with `stats`), `use.hurt` as HP, a stat and a dc (kind `hurt`); `use` is pruned when its
  last row is emptied. The object's summary line says what using it does.
- `dice.ROLLS` gains `use` and `use_check`; `tests/test_dice.py`'s list of names changed with it. The main
  action-resolution spec's list of roll names (already missing `spread`) is left to the archive.
