## 1. Positional requirements

- [x] 1.1 `schema.Requires`: `self_near`, `target_near`; map `tags`
- [x] 1.2 `near(c, tag, grid)`; `why_not` checks (messages "defender isn't next to a wall", "not next to an exit")
  from the post-move cell; scene tags = `--env` ∪ map tags
- [x] 1.3 Migrate `wall_slam`, `press` (`target_near: [wall]`), `bark_rub` (`self_near: [tree]`), `flee`
  (`self_near: [exit]`); mirror to the skill's references; check sheets and creature templates for `env_tag`

## 2. Objects on cells

- [x] 2.1 Pool `at`; `drop_held()` on the holder's cell; thrown objects on the target's cell; old entries placed on
  load
- [x] 2.2 Pick-up range check ("X is out of reach"); `--object` `at`; `spawn --at`; `objects`/`status` list cells
- [x] 2.3 `THROW_RANGE = 6`; `range_mod` `far` key (checked before `apart`); schema for both
- [x] 2.4 `fight.py`: objects drawn as `∘` on the map; picker lists only reachable objects for the destination; `n`
  asks for a cell (default the nearest free one to the actor)

## 3. Flanking, drag, charge, walls, landing

- [x] 3.1 `flank_bonus(actor, target, chars, sides)`; `ev["flanked_by"]`; `beat`; `balance.roll_bonuses(flanked=)`
- [x] 3.2 `drag` field + common `drag` action (both types); moves the pair, keeps clinch/pin/hold
- [x] 3.3 `charge` field (straight free run ≥ 2 ending adjacent); on `tackle`, `ram` (sheet), `lunge`
- [x] 3.4 `push()` into a wall → `cornered`, `<name>:driven_back`, `ev["against"]`; `FLAG_TEXT` entry
- [x] 3.5 `throw` landing (`land=`, clockwise from behind); CLI `--land`; TUI reuses the away picker

## 4. Analysis and editor

- [x] 4.1 `balance.scenario()`: near-feature placement (adding a feature cell to a copied map when needed), object
  next to the attacker, straight run-up for charge; notes
- [x] 4.2 `editor.py`: `self_near`, `target_near`, `drag`, `charge` fields; lint warning for tags no map has

## 5. Tests

- [x] 5.1 near-feature legality (wall_slam centre vs wall, bark_rub without a tree, scene tag from the map)
- [x] 5.2 flee needs an exit; run to the door then flee; fled has no position
- [x] 5.3 pick-up out of reach / after walking; drop on cell; thrown object lands on the target; throw too far;
  `far` modifier
- [x] 5.4 flanking (pincer yes, side by side no, ally down no, no stacking); odds with `flanked`
- [x] 5.5 drag keeps clinch and pin; miss moves nobody
- [x] 5.6 charge with and without run-up
- [x] 5.7 shove into the bar → cornered + driven_back; landing default and chosen
- [x] 5.8 summary has no digits with the new flags; `test_scenarios_make_every_shipped_action_legal`
- [x] 5.9 simulation: objects always on free-floor cells, invariants still hold
- [x] 5.10 `uv run pytest -n auto`

## 6. Docs

- [x] 6.1 CLAUDE.md: positional requires, objects on cells, flanking, drag, charge, landing, migrated actions
