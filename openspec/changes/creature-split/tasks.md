## 1. Field, event and lint

- [ ] 1.1 `schema.py`: `Split` model (`into` snake_case id, `count` 1-4 default 2, `text` no digits) as an optional
      `split` on the creature template and the sheet; field descriptions for the generated reference
- [ ] 1.2 `events.py`: `Split(who, into, count, text)` following the new-event recipe in `docs/dev/engine.md` and
      `docs/dev/narration.md`
- [ ] 1.3 `balance.py` lint: unknown `split.into` in the setting's creature templates; a split chain that loops
- [ ] 1.4 Test fixtures: `blob` (large, split into two `droplet`) and `droplet` (medium, no split) in
      `tests/fixtures/data/` (a loop pair only inside the lint test)

## 2. The rules emit it

- [ ] 2.1 `resolve.py`: an end-of-turn pass after `fire_traits()` (played and skipped paths) that emits `Split` for
      each fighter with `split` whose `Down` or `Died` is in the turn's events, once each, in event order; no dice
- [ ] 2.2 Engine helper (`engine/split.py`): the children's cells for a parent and a state (parent's top-left first,
      then the nearest free square to its footprint, reading order on ties; None for one with no room)

## 3. The hosts act on it

- [ ] 3.1 Leaving gets `how` in `fled | finished | split` in `FightLogic.remove_fighter()` and `Playout`'s
      `_Run.leave()`; `ScenarioState` records a split (counted down for `protect`, never fled, never finished)
- [ ] 3.2 `FightLogic.after_turn()`: each `Split`, right after flee handling and before waves and objectives: the
      parent leaves (`split`), each child through `spawn_creature()` with the parent's side, auto, lethality,
      attitude and goal, placed by the helper; "no room" logged
- [ ] 3.3 `Playout.take_turn()`: the same with in-memory sheets, before `tick()`
- [ ] 3.4 `Session.split()` and `fights-resolve act` using it
- [ ] 3.5 `narration.py`: the `Split` line (its `text`, else parent, count in words, template name); no digits, no
      "turn"
- [ ] 3.6 The creature editor keeps `split` on a save that doesn't touch it

## 4. Tests (one per spec scenario)

- [ ] 4.1 The split field: a valid split, too many, an unknown template, a loop
- [ ] 4.2 The emission: down splits, down and dead in one turn, its own turn, out cold doesn't split, nothing changes
      without a split
- [ ] 4.3 The children: two children where the parent was, big into big, grapples end, no room, initiative, undone,
      played out, the CLI
- [ ] 4.4 Objectives: not won yet, not an escape
- [ ] 4.5 Words and editor: the line, kept by the editor
- [ ] 4.6 `tests/select.py` RULES select the new tests for `engine/split.py` and the touched hosts; the selection
      stays inside the five-minute budget

## 5. The blob chain (content, base's `common/creatures/monsters.json`)

- [ ] 5.1 Four templates, each splitting into two of the next: `colossal_blob` (huge, 3x3) into `great_blob` (large,
      2x2) into `blob` (medium) into `blobling` (small, no split). Sticky, translucent ooze: `gore` and description
      to match, immune to acid, a `blob` tag on all four; stats shrinking down the chain (STR and END high at the top,
      AGI rising as they shrink, WIT low)
- [ ] 5.2 Their actions built on acid, grappling and entangling, with existing steps only (a new condition only
      through its recipe if none fits): an engulf (`clinch` plus acid damage while held), a smother or crush that pins
      or holds the engulfed, a lashing pseudopod that pulls or snares (`off_balance`, `prone`), an acid spray or
      splash that leaves an acid `spill`, and for the bigger ones a wide area slam; the blobling a weak clinging
      nibble. Costs and dice scaled to size; each `split` with a short `text` of its own
- [ ] 5.3 Icons for the four (the creature-icons recipe), `uv run fights-balance` clean for them, and a quick
      `uv run fights-rating` look at the chain (no gate)

## 6. Docs

- [ ] 6.1 `docs/manual/creatures.md`: the `split` field with the blob chain as the example; rerun
      `uv run python docs/manual/generate.py` (field and event references)
- [ ] 6.2 `docs/dev/engine.md`: the host contract (rules emit, hosts act before waves and objectives; the three ways
      out), and the pitfall of the after-turn order
- [ ] 6.3 No screenshot reruns unless a screen visibly changes
