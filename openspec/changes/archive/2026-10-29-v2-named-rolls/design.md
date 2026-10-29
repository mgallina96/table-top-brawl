## Context

- **Where the dice are today.** `resolve.py` draws through `rng.randint(1, 10)` at 10 sites and `roll(spec, rng)`
  (NdS: n calls of `randint(1, S)`) at 5: hit damage (`_damage()`), heal (`_heal()`), a hold's damage
  (`apply_hold_effects()`), a cell effect's damage (`apply_effect()`), a fall's d6s (`fall()`). Initiative is
  `randint(1, 10)` then `random()` per fighter in `cmd_initiative()`, `FightApp.roll_initiative()` and `rating.duel()`
  (the sort key). Nothing else in a fight calls `random()`. `end_turn()`, `upkeep()` and `stay_effects()` fall back to
  the `random` module itself when no rng is passed (`fights-resolve upkeep`).
- **Who passes an rng.** The CLI (`random.Random(args.seed)`), the fight screen (`FightApp.rng = random.Random(seed)`,
  handed to `resolve()` and `upkeep()`), `rating.duel()` (`random.Random(seed)`, initiative then `AI.play_turn()`),
  `balance.simulate()` (`random.Random(seed)`), `ai.lookahead()` (`Dice(seed + i)`, a wrapper counting draws so a run
  that drew nothing ends the loop), `tests/invariants.py` (`fight()`: one `random.Random(seed)` that rolls and chooses,
  interleaved) and `tests/test_properties.py` (`HypothesisRNG`, every die a hypothesis draw).
- **Tests.** `ScriptedRNG(*values, random_values=())` pops values in draw order and checks each against the bounds;
  `exhausted()` and `calls` are read 45 times. 485 test functions in 21 files build it, 584 constructions: 417 with
  only literal values, 162 with a spread (`*HIT`, `*MISS`, `*rolls`), 5 with a variable (`die`, `dmg`, `HOLDS`); 67
  assignments put one on an app (`app.rng = ScriptedRNG(...)`). Seven more stubs stand in for an rng:
  `test_fight.py`'s `ThenRandom` (and a copy in `test_motion.py`) and a recording `random.Random` subclass,
  `test_ai.py`'s `LuckyRng`, `test_ai_hazards.py`'s "first die top, the rest lowest", `test_invariants.py`'s
  `Dice(*values, rest=5)`, `test_properties.py`'s `HypothesisRNG`.

## Goals / Non-Goals

**Goals:**
- Every die is asked for by name and by fighter; a test scripts names, not positions.
- The same seed gives the same draws as before: no AI snapshot refreeze, no rating change, the seeded simulation and
  property tests unchanged.
- One dice class for the engine, the AI's playouts, the CLI, the fight screen and the tests (scripted or hypothesis).
- `ScriptedRNG` and the draw-order documentation gone at the end of the change.

**Non-Goals:**
- `BranchDice` / exact-chance playouts (`v2-ai-from-rules` absorbs them; Decision 7 says how this helps).
- Per-roll random streams (Decision 6, rejected for now).
- The tournament's draws, the AI's varied pick and the invariants' chooser: choices, not dice.
- Any rule change.

## Decisions

### 1. The API

`src/fights/engine/dice.py` (engine: no Textual, no UI):

```python
class Dice:
    def __init__(self, source: random.Random | int | None = None, *, record: bool = False) -> None:
        ...
        # int: random.Random(source); None: the random module (unseeded); anything with randint() and random()

    draws: int  # dice drawn so far (ai.lookahead()'s "nothing was rolled")
    asked: list[Asked] | None  # every roll, when recording (Scripted always records; Dice(record=True))

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int: ...
    def tiebreak(self, name: str, who: dict | None) -> float: ...
    def draw(self, name: str, who: dict | None, sides: int) -> int: ...  # one die: source.randint(1, sides)


class Asked(NamedTuple):
    name: str
    who: str | None
    spec: str
    value: int | float


class Scripted(Dice): ...  # Decision 3


def always(v: int) -> Always: ...


class UnscriptedRoll(AssertionError): ...


ROLLS: dict[str, str]  # name -> what it is for (Decision 2)
```

`roll()` refuses a name outside `ROLLS` (`ValueError`), so a mistyped name in the engine fails on its first use, and
sums `draw()` over the spec's dice. `who` is the fighter the roll is about (the sheet dict, or None for a roll about
nobody, which no rule has today). `draw()` is the one primitive a subclass overrides to change where faces come from
(`HypothesisDice` labels each draw `"attack d10 for B"`, so a shrunk property failure prints rolls by name).

A call site reads as the rule: `ck = Roll().die(dice.roll("nerve", t)).stat(t, "NRV")...`,
`dmg = dice.roll("damage", target, dice_spec)`. Parameters are renamed `rng` to `dice` throughout (29 annotated
`random.Random` in `resolve.py`), `R.roll()` is deleted, `ai.Dice` is deleted (its draw counter is `Dice.draws`).

Alternatives: keeping `randint(a, b, name=...)` on a `random.Random` subclass (no new type, but the name stays
optional and a forgotten one is silent); a free function `roll(rng, name, ...)` (no place for the counter, the
recording or a scripted override).

### 2. The roll names

| name | who | spec | drawn in |
|---|---|---|---|
| `attack` | the actor | 1d10 | `_attack_side()`; `contest_clinchers()`, once per clincher |
| `defense` | the defender | 1d10 | `_defense_side()`; `contest_clinchers()`, once per clincher (who: that clincher) |
| `damage` | the one hit | the action's or held object's dice | `_damage()` |
| `heal` | the one healed | `heal` | `_heal()` |
| `nerve` | the one hurt | 1d10 | `hurt()` (low-HP check) |
| `pass_out` | the one held | 1d10 | `submit()` |
| `yield` | the one held | 1d10 | `submit()` (`yield_check`) |
| `hold_damage` | the one held | the hold's `damage` | `apply_hold_effects()` |
| `resist` | the compelled | 1d10 | `resist_compulsion()` |
| `cell_check` | the one on the cell | 1d10 | `apply_effect()` (`enter`, `shoved`, `stay`) |
| `cell_damage` | the one on the cell | the effect's `damage` | `apply_effect()` |
| `fall_check` | the one falling | 1d10 | `fall()` |
| `fall_damage` | the one falling | `{levels}d6` | `fall()` |
| `initiative` | the fighter | 1d10 | `cmd_initiative()`, `FightApp.roll_initiative()`, `rating.duel()` |

`tiebreak("initiative", c)` is the initiative's tie-break float. A new rule that rolls adds its name to `ROLLS` (a
line in `docs/dev/engine.md`'s rules that bite). Names say what the roll is for, not the stat: the AGI fall check
and an AGI chair check are different rolls.

Alternatives: one name per stat (`"AGI"`: ambiguous between a fall and a chair); names carrying the action
(`"jab.attack"`: every action would need its own script keys, and `v2-effect-steps` would rename them all).

### 3. Scripts

```python
Scripted({"attack": 6, "defense": 5, "damage": 3})  # a jab that hits for 3
Scripted({"attack": [7, 7], "defense:B": 5, "defense:C": 6})  # scramble_up past B, held by C
Scripted({"attack": 6, "defense": 5, "damage": 4, "nerve": 2})  # the hit, then a failed nerve check
Scripted({"initiative:A": 9, "initiative:B": 3}, otherwise=Dice(1))  # initiative fixed, then a seeded fight
Scripted({"attack": always(10)}, otherwise=1)  # every attack hits, every other die is 1
```

- **A value** is one roll's result: a d10's face, a damage or heal roll's total (checked against `n..n*S` of the
  asked spec, `AssertionError` outside it, as today's bounds check).
- **A list** is consumed in the order that name is drawn; `always(v)` never runs out.
- **A qualified key** `"name:who"` matches only rolls about that fighter (by `name`; after `v2-fighter-ids` also by
  id), and is used before the plain key. That is how a test tells two defenders of one scramble apart, or B's nerve
  die from C's in one turn, without knowing which comes first.
- **Unknown keys** (a name outside `ROLLS`) fail at construction: a typo can't silently leave a roll unscripted.
- **An unscripted roll** raises `UnscriptedRoll` naming the roll, the fighter, the spec and what the script holds
  (`unscripted roll: nerve for B (1d10); scripted: attack, defense, damage`). With `otherwise=` it goes there
  instead: a `Dice` (a seed for the rest of a fight, replacing `ThenRandom`) or an int (that face on every die,
  clamped to the die, replacing `test_invariants.py`'s `rest=`).
- **Tie-breaks** come from `ties=` (a float, a list or a dict keyed like the script), else 0.5, as today's
  `random()` default: tie-breaks rarely matter and a strict default would burden every fight screen test.
- **`exhausted()`** is true when every list and value has been used (`always()` aside); `asked` lists every roll;
  `names()` the names asked, for "no attack was rolled" (`assert "attack" not in dice.names()`).
- **Leftovers fail** (author's decision, 2026-10-29): every `Scripted` built during a test registers itself, and an
  autouse fixture in `tests/conftest.py` checks them at teardown: a value or list entry never rolled fails the test
  with `LeftoverRolls` naming them (`never rolled: defense:C 6, nerve 2`). `always()` and `otherwise=` never count.
  `spare=True` on a script opts out, for the rare test that stops before its dice are reached on purpose (a fight
  screen test that quits mid-turn); each use says why in a comment. A failing test already reports its own error,
  so the check runs only on a test that passed.

Several draws of one roll in one turn (the question the old order answered): `contest_clinchers()` (attack and
defense per clincher, in scene order), `nerve` (the target's after the damage, a faller's, a cell effect's victim's),
`cell_check` / `cell_damage` (each effect in the order it applies), `fall_damage` (one roll of `{n}d6`, so one value).
Bleeding draws no die (1 HP per instance, `_tick_bleeding()`), so nothing per instance needs a key. The order within
one name is the only order a test may still need, and the docs keep a line for each of the names above.

Alternatives: unscripted rolls returning a default (the die's middle, or a seeded generator): quieter, but a new die
in a rule would pass every test unnoticed; tuple keys `("defense", "C")`: harder to read in a literal and in the
failure message.

### 4. Seeded results stay the same

`Dice.roll()` draws `source.randint(1, S)` once per die of the spec, `tiebreak()` calls `source.random()` once, and
every call site keeps its place in the code, so for any seed the generator sees the same calls in the same order as
before. Hence: `--seed N` on the CLI and the fight screen, `rating.duel()`, `balance.simulate()`, the playouts'
`SIM_SEED + i`, `tests/invariants.py`'s seeded fights (the same `random.Random` wrapped in `Dice` for the rolls and
kept bare for the chooser, so the interleaving is the same) and hypothesis's draws are unchanged. The checks: the AI
reference snapshots pass without a refreeze, and `uv run fights-rating "Zoie Ross" -n 10` prints the same level and
range before and after.

The `random`-module fallback in `upkeep()` / `end_turn()` / `stay_effects()` becomes `Dice()` (the module as its
source): the same unseeded behaviour.

### 5. Migration of the tests

1. **Positional mode first.** `Scripted.sequence(*values, random_values=())` replays old scripts: values consumed die
   by die across names (a 2d4 takes two values), exactly `ScriptedRNG`'s semantics; `conftest.ScriptedRNG` becomes
   that. With the engine converted, the whole suite passes before a single test changes. This proves Decision 4 too.
2. **Recording.** With `FIGHTS_RECORD_ROLLS=FILE`, the positional mode appends one JSON line per construction:
   the test's node id, the construction site (file and line, from the caller's frame), each roll (name, who, spec,
   the values it took) and the values left unused.
3. **Rewrite** (`.scratch/rewrite_rolls.py`, throwaway): for each site whose every recorded run gives the same rolls,
   a literal `ScriptedRNG(6, 5, 3)` becomes `ScriptedDice({"attack": 6, "defense": 5, "damage": 3})`: multi-die
   values summed, a name drawn twice for one fighter as a list, a name drawn for two fighters as qualified keys,
   `random_values=` as `ties=`. A spread of a module constant (`HIT = (6, 5)`) is rewritten through the constant
   (`HIT = {"attack": 6, "defense": 5}`, `ScriptedRNG(*HIT, 3)` → `ScriptedDice(HIT | {"damage": 3})`) when every use
   of the constant records the same names. `app.rng = ` becomes `app.dice = `. Each file keeps its own newline
   (read bytes, detect `\r\n`). It prints what it left: unused values, sites whose runs differ (parametrized
   tests), computed values, sites never run.
4. **By hand:** what the script left, the 7 stubs (`ThenRandom` → `otherwise=Dice(seed)`, `LuckyRng` and the hazards
   stub → `always()` and `otherwise=1`, `test_invariants.py`'s `Dice` → `otherwise=`, `HypothesisRNG` →
   `HypothesisDice`, the recording subclass → `Dice(seed, record=True).asked`), the `.calls` assertions → `asked`,
   and the `random.Random(...)` the tests and benches hand to the engine → `Dice(...)`.
5. **Delete** `Scripted.sequence`, the recording and `ScriptedRNG`. A test that relied on order across names (rare:
   "the hold's damage is rolled before the resist d10") asserts it through `asked`.

Alternative: keep the positional mode as a shim for later changes to remove. Rejected: the plan's rule is no old and
new path side by side, the rewrite is mechanical for most sites, and every later V2 change would otherwise keep
paying the draw-order cost this change exists to remove.

### 6. Per-roll streams: considered, not now

Each name could draw from its own generator (`random.Random(f"{seed}:{name}")`): a playout's runs would compare
moves on the same attack die even when one move walks over glass first (today the glass's check shifts every later
die), and seeded fights would survive a refactor that adds a draw. Rejected here because it moves every seeded
result (AI snapshots, ratings, the property and simulation seeds), which Decision 4 avoids so that this change is
provably behaviour-neutral. `v2-ai-from-rules` may adopt it (it is a `Dice` subclass and one constructor) and pay
the refreeze there.

### 7. How this helps `BranchDice` (not implemented here)

The parked `exact-chance-playouts` had `BranchDice` serve a prefix of values by position, find the attack pair as
"the first two `randint(1, 10)` of an opposed action" (`balance.rolls(a)`), group n `randint` calls back into one
damage roll, and add a `need=` keyword to the checks. With named rolls, `BranchDice` is a `Dice` subclass overriding
`roll()`:
- the pair is the `attack` and `defense` rolls, by name;
- a damage, heal or fall roll arrives whole with its spec, so its exact sum distribution needs no regrouping;
- the checks (`nerve`, `pass_out`, `yield`, `resist`, `cell_check`, `fall_check`) are known by name; the difficulty
  is an optional keyword added to `roll()` then (`need=`), ignored by `Dice` and `Scripted`;
- a branch's forced values are keyed like a script (name, who, k-th draw of that name), not by position, so when a
  branch changes which dice are drawn (a miss draws no damage) the later forced values still land on the right
  rolls.

## Risks / Trade-offs

- **A call site moved by accident** during the rename would change seeded results: the frozen AI snapshots and the
  rating check (task 2.4) catch it, and the positional-mode run of the whole suite catches an order change.
- **Rewrite errors**: the rewritten test must still pass with named dice; a value fed to a different roll than
  intended was already the test's bug and shows up as a failure to fix by hand.
- **`who` by name** until `v2-fighter-ids`: two fighters with one display name can't be told apart by a qualified key;
  tests don't do that, and after `v2-fighter-ids` the id works.
- **Strictness cost**: fight screen tests that play many turns must script everything or pass `otherwise=`; that
  is what `ThenRandom` already did.

## Migration Plan

Within the change, in order: the engine and its callers on `Dice` (suite green in positional mode, snapshots
unrefrozen), the recording and the rewrite, the hand conversions, then the positional mode deleted. No data file,
log or `fight.state` changes, so nothing to migrate on read. Rollback is reverting the PR.

## Open Questions

- Decided (author, 2026-10-29): an unscripted roll fails the test (`UnscriptedRoll`) unless the script passes
  `otherwise=`. No default value.
- Decided (author, 2026-10-29): leftover scripted values fail the test too (Decision 3, "Leftovers fail"); the
  explicit `exhausted()` checks become redundant and go in the rewrite.

## What changed in practice

- **Tie-breaks follow `otherwise`.** `Scripted.tiebreak()` takes `ties=` first, then `otherwise` when it is a `Dice`,
  then 0.5. The old `ThenRandom` drew every `random()` from its seeded generator, so a fight screen test on
  `otherwise=Dice(seed)` plays the same fight it played before only if the tie-breaks go there too.
- **A qualified key that is used up falls back to the plain key**, so `{"defense:C": 6, "defense": [5, 4]}` reads as
  "C's is 6, the others in order".
- **`initiative(chars, init, **kw)`** in `conftest.py` replaces the drivers' `ScriptedRNG(*init)`: one
  `"initiative:<name>"` per fighter in order, values past them as a plain `"initiative"` list (a wave, a spawned
  creature). Fight screen helpers that rolled the same face for everyone use `{"initiative": always(v)}`.
- **`fight.new_dice(seed)`**, a module function, builds `FightApp.dice`: referencing `dice.Dice` in the class put
  `FightApp` at CBO 16 (`test_class_coupling_bound` holds it at 15).
- **`_damage()` takes the target** (the `damage` roll is about the one hit); `ai.choose()`'s unused `_rng` is
  `_dice: object`.
- **The recording** is written by `conftest.py`'s autouse fixture at each test's teardown (one line per positional
  script: site, values, rolls, values left), not at construction. The rewrite (`.scratch/rewrite_rolls.py`) turned
  554 constructions into named scripts and rewrote the `HIT`/`MISS`/`CRIT` constants as dicts where every use
  allowed it; at 14 sites, values that no run ever rolled were dropped (the leftover check would have failed on them). By
  hand: 40 constructions (computed values, the drivers, padding such as `*[1] * 6`, now `otherwise=1`), the `.calls`
  checks (now `asked` / `names()`), the stubs (`ThenRandom` -> `initiative(..., otherwise=Dice(seed))`, the hazards
  stub -> `{"attack": always(10)}, otherwise=1`, `test_invariants.py`'s `Dice(..., rest=)` -> `faces(script, rest)`,
  `DiceRecorder` -> `Dice(7, record=True)`, `HypothesisRNG` -> `HypothesisDice`). `test_ai.py`'s `LuckyRng` stays:
  `choose()` never reads its dice argument, so it isn't a die. The test helpers that rolled initiative and played
  on one `random.Random` (`test_ai_crowd.py`, `test_search.py`, `test_stall.py`, `test_tournaments.py`, the benches)
  use one `Dice(seed)` for both, which draws the same.
- **Not refrozen, not rerun**: with the engine on `Dice` and every test still positional, the whole suite passed,
  `tests/test_frozen_ai.py` passed as it was, and `fights-rating "Zoie Ross" -n 10` (level 5.3, 5.1-5.6) and eight
  seeded `act ... jab ... --dry-run` printed the same as before.
- `ruff format .` also formats Python code blocks in Markdown: it reformatted this file's and three other V2 design
  files' blocks, which `ruff format --check .` otherwise flags.
