## Context

- **Today's outcome** (`src/fights/engine/resolve.py`): `resolve()` builds `ev` with `_new_event()` (the header:
  `actor`, `action`, `action_name`, `description`, `narration`, `source`, `category`, `aimed`, `target`, `object`,
  `result`, the roll keys, `damage`, `target_conditions`, `actor_conditions`, `flags`, `nerve_check`). Then any of
  ~55 keys is set by the branch that knows it. `upkeep()` builds its own small `ev` (`skipped`, `why`, `flags`,
  `terrain`, `actor_state`). The end of `resolve()` (`close_turn()`) writes `moved`, `moved_after`, `fled_path` and
  then `ev["beat"], ev["summary"] = beat(ev), summary(ev)` with `_SHOWN` set to the grid (cells as files write them).
- **The flags:** a `flags` list threaded through 45 helpers (and an `ev` dict through 33). 30 `flags.append` sites in
  `resolve.py`, plus `cmd_act`'s `warning: ...` (`_warn_unseen_holds()`) and `forced: ...`. The kinds:

  | Flag text | Sites |
  |---|---|
  | `<name>:down`, `<name>:dead` | `knock_down()`, `settle()` |
  | `<name> drops <item>` | `knock_down()`, `settle()`, `pass_out()`, `apply()` (prone) |
  | `<name>:unconscious`, `<name>:woke_up` | `pass_out()`, `wake()` |
  | `<name>:compelled`, `<name>:wants_to_yield`, `<name>:fled` | `compel()`, `want_to_yield()`, `flee()` |
  | `<name>:steadied`, `<name>:shook_off`, `<name> is no longer compelled` | `resist_compulsion()`, `end_turn()`, `hurt()` |
  | `<name> loses N HP to bleeding` | `_tick_bleeding()` |
  | `<name> is held in a <hold>`, `<name> takes N damage from the hold` | `apply_hold_effects()` |
  | `<name>:submission_locked`, `<name>:released` | `submit()`, `_break_holds()` |
  | `<name> is kept down by <names>` | `contest_clinchers()` |
  | `<name> has nowhere to go` | `apply_set_range()` |
  | `<name> drops their guard to breathe` | `_catch_breath()` |
  | `<name>'s <stance> absorbs part of it` | `_defense_side()` |
  | `<item> is thrown`, `<item> breaks` | `_let_fly()`, `_held_hit()` |
  | `<name>:driven_back` | `_push_back()` |
  | `<name> is disarmed of <item>` | `_hit_target()` |
  | `<name>:back_up` | `_heal()` |
  | `knockdown` | `resolve()` (prone in `target_conditions`) |
  | `warning: ...`, `forced: ...` | `cmd_act()` (after `summary` and `beat` were built: they are in neither) |

- **The readers:**
  - `summary()` (`_summary_sentences()`: move, terrain "move", `_turn_sentences()`, terrain "action", "Then" move,
    terrain "then", terrain end, then each flag through `summary_flag()`, then `_closing_sentences()`);
  - `beat()` (`_beat_flag()` and its suffix tables);
  - `narration_line()`;
  - `fight.py`: `_log_action()` and the skipped turn print `   ! <flag>` for every flag, `log_checks()` the four
    check keys, `contests`; `after_turn()` reads `fled`;
  - `mapview.py`: `callout_specs()` (`OUT_FLAGS`, `target_conditions`, `fell`, `terrain`), `build_animation()`
    (`moved.path`, `moved_after.path`, `fled_path`, `line`, `pushed_from` / `pushed_to`, `landed` / `landed_from`,
    `fell`, `terrain[].at`, `result`);
  - `ai.roll_on()` and `ai.lookahead()` (`fled`), `rating.duel()` (`fled`, `action`);
  - `balance.simulate()` (`result`, `damage`, `healed`, `stamina_gained`, both condition lists, flags split into
    "defender down", "defender compelled", "knockdown", ...);
  - `cmd_act` / `cmd_upkeep` print the whole dict;
  - the tests (~80 flag references, many more key reads), `tests/invariants.py` (`record()` counts flag tags for the
    coverage tests, `check_parts()`, `narrator_text()`).
- **After `v2-fight-state-value`** (assumed landed): `resolve(state, command, dice) -> (new_state, outcome)`, the state
  a value with fighters by id (`v2-fighter-ids`). This change defines what `outcome` is.

## Goals / Non-Goals

**Goals:**
- One typed event per fact, emitted where the fact happens, fighters by id, serialisable.
- Summary, beat and flags rendered from events by templates per type: no string parsing anywhere.
- Byte-identical prose and an unchanged CLI JSON (two keys added).
- A shape change #6 (`v2-effect-steps`) can emit from each step without touching narration code beyond adding a
  template.

**Non-Goals:**
- New facts or new prose. Events cover exactly what `flags` and `ev` report today.
- Changing the order dice are drawn (`v2-named-rolls`) or any rule.
- Reworking the summary's sentence order into "one sentence per event in event order" (it would change the prose).
- The AI reading events for its scoring (`v2-ai-from-rules`).

## Decisions

### 1. Events are frozen dataclasses in `src/fights/engine/events.py`

```python
FighterId = str                      # the sheet's id (v2-fighter-ids)
Cell = tuple[int, ...]               # (x, y) or (x, y, z) on a map with levels

@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    def to_json(self) -> dict: ...   # {"type": "Down", "who": "..."}; tuples as lists, nested values as dicts

@dataclass(frozen=True, slots=True, kw_only=True)
class Down(Event):
    who: FighterId

def event_from_json(d: dict) -> Event  # by d["type"] through the registry of Event subclasses; unknown type: ValueError
```

`RollTotal(total: int, parts: tuple[tuple[str, int], ...])` is the value for a d10 total and its parts (what
`R.Roll` builds today).

Alternatives considered:
- **pydantic models** (like `schema.py`): validation buys nothing (the engine makes every event), and construction
  costs more in AI playouts, which resolve thousands of turns per pick.
- **TypedDicts or dicts with a `"type"` key**: serialise for free, but no `isinstance` dispatch, no frozen values,
  and a typo in a key is silent again: the same weakness as `ev`.
- **One `Event(kind, data)` class**: the same, with an extra layer.

### 2. The event types

45 types, one per fact today's outcome reports. "Replaces" is the flag or key each one takes over; the `record()`
keys (Decision 6) are derived from exactly these.

| Event | Fields | Replaces |
|---|---|---|
| `Skipped` | who, why | `skipped`, `why` |
| `Moved` | who, phase (`before` / `after`), frm, to, path, how, place, toward, away, feature, ally, object, dragging | `moved`, `moved_after` |
| `Interrupted` | who, at, feature, text, during | `interrupted` |
| `ThenBlocked` | who, reason | `then_blocked` |
| `Charged` | who, target | `charged` |
| `NowhereToGo` | who | `has nowhere to go` |
| `Attacked` | actor, target, attack: RollTotal, defense: RollTotal, margin, result, flanked_by, high_ground, high_ground_level, on_stairs, dark, range_mod, escape_penalty, cover | `attack_roll`, `defense_roll`, `attack_parts`, `defense_parts`, `margin`, `flanked_by`, `high_ground`, `high_ground_level`, `on_stairs`, `dark`, `range_mod`, `escape_penalty`, `cover` |
| `StanceAbsorbed` | who, stance | `'s <stance> absorbs part of it` |
| `Contested` | actor, vs, attack, defense, margin | `contests[]` |
| `KeptDown` | who, by (ids) | `kept_down_by`, `is kept down by` |
| `Flew` | by, cells | `line` |
| `ObjectThrown` | by, item, to | `<item> is thrown` |
| `ObjectBroke` | by, item | `<item> breaks` |
| `Disarmed` | who, by, item | `is disarmed of <item>` |
| `Dropped` | who, item | `drops <item>` |
| `Damaged` | who, amount, cause (`hit`, `bleeding`, `hold`, `terrain`, `fall`), max_hp | `damage`, `loses N HP to bleeding`, `takes N damage from the hold` |
| `Cushioned` | who, feature | `cushioned` |
| `Healed` | who, amount | `healed` |
| `BackUp` | who | `:back_up` |
| `CaughtBreath` | who, stamina, exposed | `stamina_gained`, `drops their guard to breathe` |
| `ConditionApplied` | who, condition, turns, cause (`action`, `terrain`, `hold`, `wake`), by | `target_conditions`, `actor_conditions` (cause `action`) |
| `ConditionRemoved` | who, condition, cause | `removed_target_conditions`, `removed_self_conditions` |
| `Knockdown` | who | `knockdown` |
| `Down`, `Died` | who | `:down`, `:dead` |
| `PassedOut` | who, turns | `:unconscious` |
| `WokeUp` | who | `:woke_up` |
| `Checked` | who, check (`nerve`, `pass_out`, `yield`, `resist`, `steady`), roll: RollTotal, needed, passed | `nerve_check`, `pass_out_check`, `yield_check`, `resist_check` |
| `WantsToYield` | who | `:wants_to_yield` |
| `SubmissionProgress` | who, by, progress | `submission_progress` |
| `Locked` | who, by, hold | `:submission_locked` |
| `HoldSqueezed` | who, by, hold | `is held in a <hold>` |
| `Released` | who, by | `released[]`, `:released` |
| `Compelled` | who, by, what, target, turns | `compelled`, `:compelled` |
| `ShookOff` | who, cause (`resist`, `damage`) | `:shook_off` |
| `Steadied` | who, cause (`resist`, `timer`) | `:steadied` |
| `CompulsionEnded` | who | `is no longer compelled` |
| `Fled` | who, path | `fled`, `fled_path`, `:fled` |
| `Pushed` | who, by, cells, blocked, frm, to, against | `pushed`, `push_blocked`, `pushed_from`, `pushed_to`, `against`, `:driven_back` |
| `Slid` | who, cells, on | `slid`, `slid_on` |
| `Landed` | who, frm, to, place | `landed`, `landed_from`, `landed_place` |
| `Dragged` | who, by, to, place | `dragged` |
| `Fell` | who, frm, to, levels, damage, prone, check, edge, onto, level, place | `fell` |
| `TerrainEffect` | who, feature, at, when, during, check, conditions, damage, severity, text, sprung, avoid_text, cushioned | `terrain[]` |
| `Note` | kind (`warning`, `forced`), text | the CLI's `warning: ...`, `forced: ...` |

Notes:
- **`frm`**, not `from` (a keyword); `to_json()` writes `from` so the JSON reads as today's keys.
- **`Damaged` is the one HP-loss fact**: `hurt()` emits it for every loss (hit, hold, terrain, fall) and
  `_tick_bleeding()` for bleeding. `Fell` and `TerrainEffect` keep their own `damage` (what that effect dealt: their
  records print it), and their summary says it; `Damaged` with cause `terrain` or `fall` adds no sentence.
  `max_hp` makes the severity word computable from the event alone.
- **`Knockdown`** is its own event, emitted where `"knockdown"` is appended today, so the derived `flags` keep their
  order exactly (deriving it from `ConditionApplied(prone)` would move it earlier in the list).
- **Roll context on `Attacked`**: flank, high ground, stairs, dark, range, escape penalty and cover only exist when
  dice are rolled (`_attack_side()`, `_defense_side()`), so they are fields of the roll, not events. `Charged` is an
  event because an automatic action can charge.
- **Not events:** `crossed` (an input to `describe_move()`, told as `Moved.how` `climb`), the scratch keys `_path`,
  `_mid`, `_crossed_after` (they stay in the turn's trail), and the states (Decision 3).
- **`ConditionApplied.cause` `action`** is set exactly where today's code appends to `target_conditions` or
  `actor_conditions` (the action's `on_hit` / `on_crit` / `self_conditions` / `on_miss_self`, the held object's extras,
  `cornered` from a push, `off_balance` from catching breath, `prone` from a fall). `apply()` calls from terrain,
  holds and waking carry their own cause, so the legacy lists come out the same.

### 3. The `Outcome`

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    actor: FighterId
    action: str | None  # None: a skipped turn
    action_name: str | None
    description: str | None
    narration: str | None
    source: str | None
    category: str | None
    aimed: bool
    target: FighterId | None
    object: str | None
    result: str | None  # hit, crit, miss, auto, interrupted; None for a skipped turn
    events: tuple[Event, ...]
    actor_state: dict  # band(): hp, bands, conditions, range, holding, cell, ...
    target_state: dict | None
    names: Mapping[FighterId, str]  # every fighter an event names, as named at resolve time

    def of(self, kind: type[E], **match) -> list[E]: ...
    def has(self, kind: type[Event], **match) -> bool: ...
    def first(self, kind: type[E], **match) -> E | None: ...
```

The header is the command and its result, not a fact that happened, so it stays as fields. The state snapshots stay
(the summary's "looks badly hurt", "is exhausted", "they are locked together" read them, and the summary must not need
the live state). `names` keeps the summary pure and lets a tool resolve ids without the sheets; a renamed sheet
doesn't change an outcome already made. `to_json()` / `outcome_from_json()` round-trip it.

Alternative considered: events only, the header as a first `ActionTaken` event. Every reader would then search for it
first; the header is always there exactly once, so a field is simpler.

### 4. Emitting: one `emit` instead of `flags` and `ev`

The 45 `flags` and 33 `ev` parameters become one `emit: Callable[[Event], None]` (the turn's list's `append`). After
`v2-fight-state-value` it lives on the turn's context next to the state and the dice; until then it is a parameter.
Each fact is emitted at the line that makes it happen (`knock_down()` emits `Dropped` then `Down`, as it appends
today), so event order is happening order and the derived `flags` keep their order. `close_turn()` emits the
`Moved` events (both phases) and `Fled.path` once the trail is known; since summaries and beats render by section
(Decision 5), emitting `Moved` last doesn't change the prose. Helpers that only fed `ev` keys (`_cushion()`,
`describe_move()`) return values or emit; none writes a dict.

### 5. Narration: `src/fights/engine/narration.py`, templates per event type

The narration code moves out of `resolve.py` into `narration.py` (imported `as N`): `summary()`, `beat()`,
`narration_line()`, `flags()`, `record()`, `move_sentence()` and its helpers, `positions_prose()`, `names_list()`,
`Namer`, `where()`, `severity()`, `still_matters()`, `terrain_sentences()`, `SEVERITY`, `FLAG_TEXT`, `REMOVED_TEXT`,
`DOWN_KEEPS`, `PROSE_SMALL`. `place_of()`, `features()`, `describe_move()` and `exit_near()` stay in the rules
(`resolve()` uses them to decide `Moved.how`); `BEAT_COND` stays in `resolve.py` (the terrain's `stop_text()` uses it).

One registry, `TELL: dict[type[Event], Tell]`:

```python
class Tell(NamedTuple):
    notice: Callable[[E, Outcome], str | None] | None  # the summary's closing notices (today's flags in words)
    beat: Callable[[E, Outcome], str | None] | None  # the beat's words (today's _beat_flag and _beat_effects)
    flag: Callable[[E, Outcome], str | None] | None  # the legacy flag string, names resolved
    record: Callable[[E, Outcome, dict], None]  # fills the legacy record keys
```

- **The summary keeps its sections** (`_summary_sentences()`): the before-move, terrain `move`, the turn (skip,
  never-came, or the action's sentences: `_summary_head()` from the header, `Attacked` and the target's `Damaged`
  (cause `hit`); `_condition_effects()` from `ConditionApplied` / `ConditionRemoved` with cause `action`;
  `_scene_effects()` / `_ground_effects()` from `Pushed`, `Attacked.cover`, `Landed`, `Slid`, `Cushioned`,
  `Attacked.dark`, `Fell`, `Healed`, `CaughtBreath`), terrain `action`, "Then " + the after-move, terrain `then`, terrain
  end, the notices (each event's `notice` in emission order, a sentence never repeated), the closing sentences. Each
  section selects its events by type; no section reads a string.
- **"Said elsewhere" is a rule on events:** `PassedOut`'s notice is None when the same fighter has a
  `ConditionApplied(unconscious, cause=action)` ("is out cold" already says it); `Pushed`'s driven-back notice is None
  when it has `against` (the push sentence says it, which is always); `Knockdown` and `Note` have no notice.
- **Numbers are never written into notices** (`Damaged` cause `bleeding` says "keeps bleeding", `hold` "is hurt by
  the hold"), so `_plain_flag_words()`'s regexes go; a plain notice like `HoldSqueezed` ("Dario is held in a rear
  naked choke") is a template, not a string that happens to have no digit.
- **The beat** keeps its order too (`beat(out, grid)`; the grid sets the cell format, `_SHOWN` today): move, action
  or stop, the effects, the after-move, the stop, the terrain records, each event's `beat` in order, the state, the
  dropped second move.
- **`flags(out)`** is the legacy list: each event's `flag`, in order. It is what the CLI prints and the fight screen's
  `   ! ` lines show. `Note`'s flag is its text; `Note` has no notice and no beat (today they are appended after both
  are built).

Alternative considered: one sentence per event in event order. Cleaner, but the summary's order (move, action,
effects, then-move, terrain, notices, closing) is specified and tuned; reproducing it from a pure event order would
need the sections anyway.

### 6. The CLI's JSON is `record(out, grid)`, plus `events` and `names`

`record()` builds today's dict from the header, the states and each event's `record` hook (`Attacked` fills the five
roll keys and the context keys, `Moved` fills `moved` or `moved_after`, `Checked` the four check keys, ...), then adds
`summary`, `beat`, `flags`, `events` (each `to_json()`) and `names`. `cmd_act` and `cmd_upkeep` print it. Keys keep
their names and shapes; fighters in them are what `v2-fighter-ids` settled (names inside flag strings and prose,
as today).

This is the narrator's public contract, not a shim: it stays. Nothing inside the program reads `record()` except the
CLI and the CLI tests.

Alternatives considered:
- **Only `events` in the JSON:** a cleaner contract, but it breaks every narrator script and the manual's outcome
  section for no gain inside the program.
- **Keep the flat dict as the internal outcome too:** that is today's problem.

### 7. No prose in `resolve()`

`resolve()` stops building `summary` and `beat`. The fight screen calls `N.summary(out)` in `log_summary()` and
`N.beat(out, grid)` in `_log_action()`; the CLI through `record()`. AI playouts (`roll_on()`, `lookahead()`), ratings
and `balance.simulate()` never pay for prose. Alternative: keep both as fields filled at the end of `resolve()` (as
today); simpler for callers, but every playout turn pays for two strings nobody reads.

### 8. Serialised, nothing to migrate

`Outcome.to_json()` / `outcome_from_json()` round-trip every event (a test does it over seeded fights). Outcomes are not
stored today (`log.txt` and `narration.txt` are text; `fight.state` holds the state), so no old file holds an `ev`
to migrate. If `v2-fight-state-value`'s command log keeps outcomes per turn, it stores `to_json()`.

### 9. Proving the prose unchanged

Task 1 records, before any code moves, a syrupy snapshot (`tests/test_narration_golden.py`) of seeded fights on the
test fixtures: `tests/invariants.py`'s `fight()` on the arena, the warehouse, the bar and the pit, grapple-heavy and
compel-heavy pools, with moves after the action; per turn the `summary`, `beat`, `flags` and `narration_line`. The
change must leave it byte-identical (no `--snapshot-update` in this change). The draw order doesn't change, so
`tests/test_frozen_ai.py` passes untouched.

### 10. For `v2-effect-steps`

A step's `apply` emits events through the same `emit`. A step that reports a new fact adds an event type in
`events.py` and its `Tell` in `narration.py`; `tests/test_events.py` fails for an `Event` subclass without a `Tell`,
without a `to_json()` round trip, or whose `notice` text has a digit.

## Risks / Trade-offs

- **A large mechanical diff** (45 + 33 signatures, ~1 000 lines moved). Mitigation: the golden snapshot, the existing
  suite, and the move done first as a pure move (narration functions still reading dicts) in its own commit, then the
  events.
- **`cause` classification** for `ConditionApplied`: a condition put in the wrong class changes the legacy lists and the
  summary. The golden snapshot catches it on the fixtures; the rule (Decision 2) names the sites.
- **Order-sensitive outputs** (`flags`, the beat's flag part, the notices): the same emission sites keep the order;
  `Knockdown` exists for this.
- **`names`** must hold everyone an event names, including a `KeptDown.by` holder or a `Compelled.target` not in the
  header. `Outcome` construction collects every `FighterId` field; a test checks each id in the events is in `names`.
- **Playout speed**: one dataclass per fact instead of a dict key. Offset by dropping the per-turn summary and beat
  (Decision 7). `tests/bench_grid.py --check` can confirm on demand.
- **Parallel changes**: `v2-grid-relations` (#5) may rename how clinches and pins live in the state; the outcome
  still snapshots `range` in the states and tells a pin as `ConditionApplied(pinned)`. Whichever merges second
  adapts its side.

## Migration Plan

1. Golden snapshot on the branch's starting code.
2. Move the narration code to `narration.py` unchanged (dict in, text out); callers use `N.`.
3. Add `events.py` and the `Outcome`; convert the emitting sites helper by helper; `record()` rebuilds the dict, and
   `summary()` / `beat()` read events.
4. Move the readers (fight screen, map, AI, rating, balance, tests) to events; delete `flags`, `ev`, the parsing
   helpers.
5. Docs.

Rollback is reverting the PR; no data format changes.

## Open Questions

None left.

- **The CLI JSON's flat keys**: Decided (2026-10-29): kept, and #8 does not trim them. Nothing outside the project reads the JSON
  (the external narrator reads only the beat, the summary and `narration.txt`), so trimming would be churn for no
  reader.
- **Events for facts not reported today** (a pick-up, a wave's arrival, initiative): Decided (2026-10-29): not here; each is added
  by the change that first needs it (the fight-screen undo follow-up may want initiative).

## What changed in practice

Written after the implementation (v2-fighter-ids, v2-named-rolls and v2-fight-state-value landed first: the names are
theirs, `resolve(state, command, dice)` / `step()` / `upkeep()` and the scene-level `resolve_scene()` /
`upkeep_scene()` all return an `Outcome`).

- **One container, `Events`.** The 45 `flags` and 33 `ev` parameters became one `ev: Events` (a list with `emit()`,
  `of()`, `has()`, `first()`, and two non-fact slots: `.result`, the action's result so far, and `.scratch`, for the
  cells walked, where the move after the action started, the object the header names, the two states). The rules read
  back what they used to read from `ev` through it (`ev.has(EV.Charged)`, the conditions given so far for `fresh`).
  `describe_move()` takes a `facts` dict (`charged`, `dragged`, `crossed`) instead of the record.
- **The summary's sections read the record derived from the events, not the events.** Decision 5 had every section
  select its events by type. Instead `narration._core(out)` derives the legacy record (the header, the states and each
  event's `record` hook) and the existing sections (`_summary_head()`, `_condition_effects()`, `beat()`'s effects,
  `terrain_sentences()`, ...) read it unchanged through `said()`; the notices and the beat's flag part read the events
  through `TELL` (no string is parsed anywhere). That kept the words identical by construction: the golden snapshot
  passed on its first run. `record()` is `_core()` plus `flags`, `summary`, `beat`, `events` and `names`.
- **Differences in the printed record.** `crossed` is gone (the climb is `Moved.how` "climb" with its `feature`);
  `contests` is `[]` for a scramble with nobody to beat, as before (a rule on `_core()`: a self action that hit or missed
  without an `Attacked`). The record's `names` holds every id the outcome mentions, not only some. `cleanup` is the
  outcome's `cleanup` field (the CLI prints none). `Note.text` is the whole line ("forced: wrong range ..."), which is
  also the flag.
- **Which events carry what.** `ConditionApplied` is emitted only for `cause` "action" (the sites that filled
  `target_conditions` / `actor_conditions`), with `turns` None: terrain, holds and waking report nothing new today.
  `Checked` with `check` "nerve" is emitted only for a hit's damage (`hurt(cause="hit")`), the one the record reported;
  the same roll for a hold, a cell or a fall is still drawn and still reported by nobody. `hurt()` returns nothing now.
  `Fled` is replaced in the list when `close_turn()` knows the path. `Pushed` is emitted for every push (its `cells` the
  net distance, `blocked` the rest). `Dragged.who` is the dragged fighter, `by` the dragger.
- **Digits.** The plain notices keep the old guard: a prose flag whose text still has a digit once the actor's and the
  defender's names are out says nothing (`_plain()`), so a third fighter named "C0" is not told in a summary, exactly as
  before. Bleeding and the hold's damage still say "keeps bleeding" / "is hurt by the hold".
- **Small moves.** `SEVERITY` and `severity()` live in `vocab.py` (the rules store the word on a `TerrainEffect`);
  `MOVED_FIGHTERS` is in `narration.py`; `upkeep_scene()` takes the `scene` so the outcome names everyone; `apply_all()`
  emits nothing, the caller reports what the action gave with `given()`; `narration.tags()` gives the `(id, tag)` pairs
  (`balance.simulate()`, the coverage tests); `CELL_LISTS` has `cells` for the events' JSON on a map with levels.
- **Tests.** Reading the record is the narrator's public contract, so most tests keep asserting on `conftest.rec(out)`
  (the command line's record, the `Outcome` in `.out`): an AST pass wrapped the calls. The flag assertions of
  `test_resolve.py` become events; the others still read `flags` of the record, which the command line prints.
  Hand-written records for narration tests are built with `made(**fields)`. `tests/invariants.py` reads events.
- **Measurements.** The golden snapshot and `tests/test_frozen_ai.py` pass untouched (no refreeze, no rating rerun: the
  draw order is the same). pyscn on `src/`: grade B (82) on the branch.
