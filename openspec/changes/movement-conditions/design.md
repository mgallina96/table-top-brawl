## Context

- **`vocab.CONDITIONS`** maps each condition to `(attack, defense, default turns)`: for example `dazed (-2, -2, 2)`,
  `pinned (0, -3, None)`, `bolstered (2, 1, 2)`. Actions apply conditions through `on_hit`, `on_miss_self` and
  `self_conditions`, either as a name or as `{"cond", "turns", "min_margin"}`. CLAUDE.md's rule: a new condition
  updates `CONDITIONS`, `BEAT_COND` (the narrator's words in `resolve.py`) and maybe `STANCES` together.
- **`R.speed(c)`** returns `c.get("speed") or 2 + AGI // 3`. Everything movement-related goes through it: reachable
  cells, dash and disengage distances, reach, the AI's `threat_cells()`, `advance()` and `in_reach`, and the fight
  screen's shading.
- **`R.move_block(c, others)` / `_held_still()`** says why a fighter can't move at all: fixed, not placed, clinched,
  pinned, down. The free move, `--to`, dash, disengage and the AI's move generation consult it.
- **Actions that move the actor:**
  - closing in from 2 cells (`range` lists `apart` with `set_range` striking or clinch: `tackle`, charges);
  - slipping away (`set_range: apart` on a hit);
  - `move: dash` / `move: disengage`;
  - the then-move after an action;
  - yield and flee to an exit.
- **Forced movement:** `push` (shove), `drag`, throw landing, knockback.
- **`ai.harm_of(cond)`** uses `HARM[cond]`, else judges a condition by its modifiers. A 0/0 condition gets the default
  0.5, which is wrong for `hastened`, a gain.

## Goals / Non-Goals

**Goals:**

- One generic mechanism, a speed factor per condition, giving slow, root and haste.
- Three common actions that use it.

**Non-Goals:**

- Per-action amounts: the factor belongs to the condition. A lighter or heavier slow is another condition.
- Cell effects (mud, caltrops), which could apply `slowed` later.
- Changing existing conditions' speed (for example making `winded` slow). That's a later one-line table edit if
  wanted.

## Decisions

1. **The table.** `vocab.SPEED` is a dict `{"slowed": 0.5, "rooted": 0.0, "hastened": 1.5}` beside `CONDITIONS`.
   `CONDITIONS` gets the three new entries: `slowed (0, 0, 2)`, `rooted (0, 0, 1)` and `hastened (0, 0, 2)`. Keeping
   `CONDITIONS`' tuple shape unchanged avoids touching every reader of it.

2. **`speed()`.** `base * prod(SPEED.get(k, 1.0) for k in conditions)`, rounded half up (`math.floor(x + 0.5)`), and at
   least 1 when the product is above 0. With a product of 0 it returns 0. Reading conditions needs the status, which
   `st(c)` gives, so the signature is unchanged. Check the callers that pass a template or a sheet without a status
   (the balance and rating paths), and treat a missing status as no conditions.

3. **Rooted is a movement block.** `_held_still()` returns `"rooted"` when any condition has factor 0. That covers the
   free move, `--to`, dash, disengage and the AI's moves. The actions that move the actor without going through it get
   an explicit check in `why_not()`, with the reason "rooted":
   - closing in from 2 cells;
   - slipping away;
   - the then-move;
   - flee or yield to an exit.

   Forced movement code (push, drag, landing, knockback) never consults `move_block()` for the moved fighter, so it is
   unaffected. A test confirms that for each.

4. **Narration and AI.**
   - **`BEAT_COND`:** `slowed` "is slowed", `rooted` "is rooted to the spot", `hastened` "is quick on their feet".
     Check that the summary rules hold: no digits, no "turn".
   - **`ai.HARM`:** `slowed` 1.5, `rooted` 2.0, `hastened` −1.0. A negative harm is a gain for whoever gets it: check
     that `harm_of()`'s callers (value of `on_hit`, of `self_conditions`) treat a negative value as a benefit, and that a
     self action giving `hastened` scores positive for the actor.
   - These are starting values. Odd AI behaviour gets fixed as it shows up in play.

5. **The common actions** (`data/common/actions/actions.json`, mirrored into the skill's references), with ids,
   names and numbers in the style of the neighbouring actions:
   - **`leg_kick`** ("leg kick"): `category` strike, `range` striking, `cost` 2, `attack` AGI vs `defense` AGI,
     `to_hit` 0, `damage` 1d4 with STR, `on_hit` slowed, humanoid only. A short `description` (100 characters or fewer).
   - **`stamp_foot`** ("stamp on the foot"): `category` dirty, `range` clinch, `cost` 1, AGI vs AGI, `damage` 1,
     `on_hit` `{"cond": "rooted", "min_margin": 2}`, humanoid only, `target_not` prone.
   - **`sprint`** ("sprint"): `category` movement, `target` self, `cost` 2, `self_conditions` hastened, refused while
     rooted. It isn't humanoid-only, so beasts can use it if a sheet gives it to them.

   `balance.scenario()` must make each of them legal (`test_scenarios_make_every_shipped_action_legal` checks, now in
   `test_shipped_data.py`). The lint and the 100-character narrator warning must stay clean. The test fixtures
   (`tests/fixtures/data/`) are not updated: tests of the new actions use synthetic actions or load them from a test
   copy.

6. **Schema and the editor.** If `schema` validates condition names against `vocab.CONDITIONS`, the new ones pass
   automatically. The editor's condition pickers read the same list. The generated field references in the manual
   update through `docs/manual/generate.py`.

7. **House rules for an AI change.** Refreeze `frozen_ai.json` if `test_frozen_ai.py` fails (no frozen scene uses the
   new conditions, so it probably won't). Rerun the roster ratings on the real data: ratings may move slightly, since
   the AI now has three more common actions. Record them in the design.

## Risks / Trade-offs

- **Rounding on small speeds.** Speeds are 2–8. Half up keeps ×0.5 on 3 at 2, rather than 1. Tests pin the table of
  results.
- **New common actions change the roster's options,** so ratings may move a little. They're recorded, not gated.
- **`hastened` stacking with dash** doubles the effect of a fast fighter's dash. That's intended: a sprint is meant for
  closing distance.

## Open Questions

None.

## What changed in practice

- **`stamp_foot`'s damage is `"1d1"`.** The schema takes damage only as dice (`1d6`), so the design's "damage 1" is
  written as the die that always rolls 1 (it still draws one value from the RNG).
- **`sprint`** carries `requires.self_not: ["rooted"]` ("refused while rooted"), and each of the three actions has a
  short `description` (under 100 characters).
- **The skill's builder** (`build_character.py`'s `CONDITIONS`) and its `references/action_schema.md` table learn the
  three conditions, since `test_builder_knows_every_condition` checks the builder against `vocab.CONDITIONS`.
- **`stopped()`** (a cell effect that ends a move) counts "rooted" too, so a cell that roots would stop the mover.
- **`test_content_edits_keep_the_checks_green`** compared the real skill mirror against the fixtures' copy, which only
  held while the shipped common actions equalled the fixtures'. It now checks a mirror of its own copy (the real mirror
  is checked against the real data by `test_skill_copy_in_sync`).
- **There is no knockback in the engine**, so the forced movements tested are push (shove), drag and throw landing.
- **`frozen_ai.json` did not move** (`test_frozen_ai.py` green on the fixtures' data).

### Roster ratings (`fights-rating data/fighters/*.json --report`, real data)

| sheet | main | branch |
| --- | --- | --- |
| aida_grassi | 5.2 | 5.0 |
| aria_calder | 5.2 | 5.1 |
| britney_rogers | 4.8 | 4.5 |
| daisy_murray | 5.0 | 4.8 |
| hatsumi_masane | 5.3 | 4.9 |
| irina_prikhodko | 3.6 | 3.6 |
| julia_hartman | 5.4 | 5.4 |
| lola_corredor | 4.9 | 4.8 |
| luz_avalos | 5.8 | 5.8 |
| marie_claire_girardot | 3.7 | 3.7 |
| pete_rammer | 7.8 | 7.9 |
| zoie_ross | 5.5 | 5.5 |
| zoya_mitchell | 6.6 | 6.8 |

The ladder's opponents get the three new common actions too, so most of the roster moves by 0.1 to 0.4 against it;
britney_rogers now reads as frail (stat sum 27) and hatsumi_masane as average (29). Recorded, not gated.
