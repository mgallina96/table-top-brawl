## 1. Positional requirements

- [ ] 1.1 `schema.Requires`: `self_near`, `target_near`; map `tags`
- [ ] 1.2 `near(c, tag, grid)`; `why_not` checks (messages "defender isn't next to a wall", "not next to an exit")
  from the post-move cell; scene tags = `--env` ∪ map tags
- [ ] 1.3 Migrate `wall_slam`, `press` (`target_near: [wall]`), `bark_rub` (`self_near: [tree]`), `flee`
  (`self_near: [exit]`); mirror to the skill's references; check sheets and creature templates for `env_tag`

## 2. Objects on cells

- [ ] 2.1 Pool `at`; `drop_held()` on the holder's cell; thrown objects on the target's cell; old entries placed on
  load
- [ ] 2.2 Pick-up range check ("X is out of reach"); `--object` `at`; `spawn --at`; `objects`/`status` list cells
- [ ] 2.3 `THROW_RANGE = 6`; `range_mod` `far` key (checked before `apart`); schema for both
- [ ] 2.4 `fight.py`: objects drawn as `∘` on the map; picker lists only reachable objects for the destination; `n`
  asks for a cell (default the nearest free one to the actor)

## 3. Flanking, drag, charge, walls, landing

- [ ] 3.1 `flank_bonus(actor, target, chars, sides)`; `ev["flanked_by"]`; `beat`; `balance.roll_bonuses(flanked=)`
- [ ] 3.2 `drag` field + common `drag` action (both types); moves the pair, keeps clinch/pin/hold
- [ ] 3.3 `charge` field (straight free run ≥ 2 ending adjacent); on `tackle`, `ram` (sheet), `lunge`
- [ ] 3.4 `push()` into a wall → `cornered`, `<name>:driven_back`, `ev["against"]`; `FLAG_TEXT` entry
- [ ] 3.5 `throw` landing (`land=`, clockwise from behind); CLI `--land`; TUI reuses the away picker

## 4. Analysis and editor

- [ ] 4.1 `balance.scenario()`: near-feature placement (adding a feature cell to a copied map when needed), object
  next to the attacker, straight run-up for charge; notes
- [ ] 4.2 `editor.py`: `self_near`, `target_near`, `drag`, `charge` fields; lint warning for tags no map has

## 5. Tests

- [ ] 5.1 near-feature legality (wall_slam centre vs wall, bark_rub without a tree, scene tag from the map)
- [ ] 5.2 flee needs an exit; run to the door then flee; fled has no position
- [ ] 5.3 pick-up out of reach / after walking; drop on cell; thrown object lands on the target; throw too far;
  `far` modifier
- [ ] 5.4 flanking (pincer yes, side by side no, ally down no, no stacking); odds with `flanked`
- [ ] 5.5 drag keeps clinch and pin; miss moves nobody
- [ ] 5.6 charge with and without run-up
- [ ] 5.7 shove into the bar → cornered + driven_back; landing default and chosen
- [ ] 5.8 summary has no digits with the new flags; `test_scenarios_make_every_shipped_action_legal`
- [ ] 5.9 simulation: objects always on free-floor cells, invariants still hold
- [ ] 5.10 `uv run pytest -n auto`

## 6. Docs

- [ ] 6.1 CLAUDE.md: positional requires, objects on cells, flanking, drag, charge, landing, migrated actions
