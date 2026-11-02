## 1. Data and lint

- [x] 1.1 `schema.py`: a place's `peace`; a preset's `greeting` (`text`, `choices` of `{text, then: end|leave|fight}`);
  a scenario's `triggers` (zones, or `{zone, text}`); field help for the manual's generated references
- [x] 1.2 `balance.py` / the world lint: a peaceful place needs an exit cell; warnings for `once` / `done_text` on a
  peaceful place; the scenario lint's greeting and trigger checks
- [x] 1.3 Tests, one per scenario: no way out, once means nothing here, a greeting with a bad choice, played as a
  straight fight

## 2. The peace rules (engine)

- [x] 2.1 `src/fights/engine/peace.py`: `offered()` (move, talk, pick up, limited tend), `trigger_at()`, `calm()` and
  `lost()`, `facts()` (fight state to place facts), `setup()` (facts applied to a fresh place: dead and gone left out,
  hostile aggressive, saved ground)
- [x] 2.2 The peace flag in the fight state's scenario record (saved, resumed, replayed); peace moves as the
  `Session`'s `place` op; pick-up and tend played through the rules outside a turn (no `end_turn`, no upkeep)
- [x] 2.3 Starting a fight: initiative rolled for everyone present; the opening blow played first; a greeting's fight
  making the preset aggressive; a grudge starting the visit in a fight
- [x] 2.4 Tests, one per scenario of `peace-mode` that needs no screen: across the room and back, not through a wall, a
  kit at the bar, no jab in peace, a punch at the bar, behind the counter, the bouncer goes down, thrown out, the
  bouncer holds a grudge, the barman ran, a bottle on the floor, an ambush with a greeting

## 3. The chronicle

- [x] 3.1 `world.py`: the ops `talk`, `take`, `brawl`, `calm`, `leave_place` (why_not, apply), `facts` on a lost
  `place_result`, `places` in the state, a peaceful place never done, `enter` of a peaceful place with the whole party
- [x] 3.2 The load check: facts of a deleted place dropped, unknown preset ids ignored, a ground on another map dropped,
  each with its warning
- [x] 3.3 Undo: a `take` / `talk` taken back with its fight-log entry; `brawl` refused from peace; `calm`,
  `leave_place` and a lost `place_result` refused on the world screen
- [x] 3.4 `world.TOLD` / `told()`: arriving, talking, taking, a fight breaking out, a grudge, the calm, leaving (no
  digits, never "turn")
- [x] 3.5 Tests: a quiet visit, the tavern was deleted, put it back, the door is shut behind them, a night at the
  tavern, walking into the bar, a straight place is unchanged

## 4. Screens

- [x] 4.1 The fight screen's peace state: the turn panel's peace options, no initiative in the roster, `F` (the full
  action list; an opponent action starts the fight), `L` (leave), the talk screen (greeting and choices), the footer
  and the keys screen's groups
- [x] 4.2 `ui/fight/campaign.py` and the world screen: a peaceful place's app (no slot screen, the whole party placed),
  the calm back to peace, the visit's end on `L` or a loss, the chronicle entries written through the place's step
- [x] 4.3 The editor: the place form's `peace`; the scenario form's greeting per preset and the placer's trigger zones
- [x] 4.4 Tests (`tui_fight` / `tui_editor`): a word with the barman, words turn to blows, out the door, not while
  fighting, quit in peace, quit mid-brawl; the editor's greeting and trigger fields

## 5. Content and docs

- [x] 5.1 Harbor County: a peaceful bar place (a map with an exit cell, a passive barman with a greeting, a defensive
  bouncer, a trigger zone behind the counter), its entry on the city map; the setting lint clean
- [x] 5.2 Manual: the worlds page (peaceful places, talking, picking a fight, the calm, leaving, what the place
  remembers), `scenarios.md` (greeting, triggers), `fight-screen.md` and `keys.md` (the peace state, `F`, `L`),
  `editor.md`; rerun `uv run python docs/manual/generate.py`; screenshots of the peace state with
  `docs/manual/screenshots.py --only NAME`
- [x] 5.3 `docs/dev/scenarios.md`: the peace state, the calm rule, place facts and why NPC cells and HP aren't kept
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
