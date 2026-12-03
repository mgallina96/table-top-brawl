## 1. Field, event and lint

- [ ] 1.1 `schema.py`: `Split` model (`into` a non-empty list of `{creature, count}`, `creature` a snake_case id,
      `count` 1-9 default 1; `text` no digits) as an optional `split` on the creature template and the sheet; field
      descriptions for the generated reference
- [ ] 1.2 `events.py`: `Split(who, pieces, text)` (`pieces` one template id per piece, in placement order) following the new-event recipe in `docs/dev/engine.md` and
      `docs/dev/narration.md`
- [ ] 1.3 `balance.py` lint: a piece naming no creature template of the setting; pieces that don't pack into the
      parent's footprint (the helper's own packing, 2.2); a split chain that loops
- [ ] 1.4 Test fixtures in `tests/fixtures/data/`: `blob` (large, split into two `droplet`), `droplet` (medium, no
      split), `lump` (large), a huge one splitting into a lump and two droplets, and a medium one splitting into one
      small `blobling` (bad splits and the loop pair only inside the lint tests)

## 2. The rules emit it

- [ ] 2.1 `resolve.py`: an end-of-turn pass after `fire_traits()` (played and skipped paths) that emits `Split` for
      each fighter with `split` whose `Down` or `Died` is in the turn's events, once each, in event order; no dice
- [ ] 2.2 Engine helper (`engine/split.py`): the pieces in order (largest first, ties as listed) and each one's
      top-left in the parent's footprint (first square in reading order inside it that no earlier piece took; None
      for one with no room); the lint and every host use it

## 3. The hosts act on it

- [ ] 3.1 Leaving gets `how` in `fled | finished | split` in `FightLogic.remove_fighter()` and `Playout`'s
      `_Run.leave()`; `ScenarioState` records a split (counted down for `protect`, never fled, never finished)
- [ ] 3.2 `FightLogic.after_turn()`: each `Split`, right after flee handling and before waves and objectives: the
      parent leaves (`split`), each piece through `spawn_creature()` with the parent's side, auto, lethality,
      attitude and goal, placed by the helper; a piece without room (unlinted data) logged and skipped
- [ ] 3.3 `Playout.take_turn()`: the same with in-memory sheets, before `tick()`
- [ ] 3.4 `Session.split()` and `fights-resolve act` using it
- [ ] 3.5 `narration.py`: the `Split` line (its `text`, else the parent and the pieces counted in words); no digits,
      no "turn"
- [ ] 3.6 The creature editor keeps `split` on a save that doesn't touch it

## 4. Tests (one per spec scenario)

- [ ] 4.1 The split field: a valid split, an empty split, an unknown template, doesn't fit, a loop
- [ ] 4.2 The emission: down splits, down and dead in one turn, its own turn, out cold doesn't split, nothing changes
      without a split
- [ ] 4.3 The pieces: two pieces where the parent was, mixed sizes, one into one, grapples end, initiative, undone,
      played out, the CLI
- [ ] 4.4 Objectives: not won yet, not an escape
- [ ] 4.5 Words and editor: the line, kept by the editor
- [ ] 4.6 `tests/select.py` RULES select the new tests for `engine/split.py` and the touched hosts; the selection
      stays inside the five-minute budget

## 5. The blob chain (content, base's `common/creatures/monsters.json`)

- [ ] 5.1 Four templates: `colossal_blob` (huge, 3x3) splits into one `great_blob` (large, 2x2) and five `blob`
      (medium); `great_blob` into four `blob`; `blob` shrinks into one `blobling` (small); `blobling` doesn't split.
      Every split fills the parent's whole footprint; one colossal blob ends as nine bloblings, so the pieces' numbers
      are scaled for the crowd (a blob or blobling alone is weak, and the chain's total threat stays sane) Sticky, translucent ooze: `gore` and description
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
