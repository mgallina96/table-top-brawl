## 1. Groundwork

- [ ] 1.1 Read the specs and `docs/dev/` files each page draws on; try every procedure in the apps (or a headless `run_test` session) while writing, and note any bug or spec gap found for the PR description instead of fixing it
- [ ] 1.2 If a program's parser is built only inside `main()`, factor it out into a `parser()` function (no behaviour change) so the flag check can read it; otherwise use `--help` in a subprocess

## 2. Generator and screenshot script

- [ ] 2.1 `docs/manual/generate.py`: render the `keys` section (fight screen groups via `fight.key_rows()`, then each editor app/screen's `BINDINGS`), `action-fields` (`editor.SECTIONS`), `sheet-fields` (`SHEET_SECTIONS`) and `creature-fields` (`CREATURE_SECTIONS`); rewrite only between `<!-- generated: NAME -->` and `<!-- end generated -->`; expose a function that returns a page's expected text for the test
- [ ] 2.2 `docs/manual/screenshots.py`: recipes (name, app and args, size, steps), run through `run_test()` with the `tests/tui.py` helpers, written with `export_screenshot()` to `docs/manual/images/<name>.svg`; fixed seeds, `dark` tileset, motion and callouts off; `--only NAME`; an output-directory argument for the test
- [ ] 2.3 Recipes for: scenario picker, slot screen, placement, fight screen mid-fight at 160×45, move preview, big map with log strip, overview, threat/sight overlay, AI suggestion, keys screen, editor on an action with balance figures, strength panel, map painter, scenario placer
- [ ] 2.4 Run the full script twice and check the SVGs are identical

## 3. Manual pages

- [ ] 3.1 `docs/manual/README.md`: the contents page with the "I want to play" and "I want to make things" paths
- [ ] 3.2 Players: `getting-started.md`, `playing.md` (picker, slots, placement, map picker, turns, the end, `--resume`/`--reset`), `fight-screen.md`, `map.md`, `ai.md`
- [ ] 3.3 Shared: `rules.md` (rolls, damage, conditions, stances, grappling, compulsion, yielding, down and dead) and `keys.md` (generated section plus a short intro)
- [ ] 3.4 Creators: `characters.md` (with the generated sheet fields), `actions.md` (with the generated action fields), `objects.md`, `creatures.md` (with the generated creature fields), `maps.md` (links the existing light shot in `docs/screenshots/map-look/`), `scenarios.md` (worked example: `wolves_in_the_park`), `editor.md`, `command-line.md` (moves the accurate content of the old README)
- [ ] 3.5 Embed the screenshots where they help; every SVG in `docs/manual/images/` is used by a page
- [ ] 3.6 Run `uv run python docs/manual/generate.py` to fill the generated sections

## 4. README

- [ ] 4.1 Rewrite `README.md`: what it is, `uv sync`, play a shipped scenario in at most two commands, links to the manual's two paths, a three-line developer section linking to the tests, `docs/dev/`, `openspec/` and `CLAUDE.md`; drop the stale notes

## 5. Tests

- [ ] 5.1 `tests/test_manual.py`: every generated section is up to date (message names the file and `uv run python docs/manual/generate.py`)
- [ ] 5.2 Relative links, `#anchor` links (GitHub heading slugs) and images in `README.md` and `docs/manual/*.md` resolve
- [ ] 5.3 Every page in `docs/manual/` is reachable from `docs/manual/README.md`; every image is referenced and has a recipe
- [ ] 5.4 Every `--flag` after `fight.py`, `editor.py`, `resolve.py` (main parser or a subcommand), `rating.py` or `balance.py` in a code block is accepted by that parser; every scenario, map or fighter file named in a command exists
- [ ] 5.5 One cheap screenshot recipe runs into `tmp_path` and writes a non-empty SVG; nothing under `docs/manual/images/` is written by tests
- [ ] 5.6 Players' pages contain no internal names (`why_not`, `R.`, `FightApp`, `MapView`)
- [ ] 5.7 `uv run pytest -n auto` passes; `tests/stress.sh` if the TUI helpers were touched

## 6. House rule and pointers

- [ ] 6.1 `openspec/config.yaml`: a change altering what a player or creator sees updates the manual page, reruns `docs/manual/generate.py` and the screenshots it affects, and its tasks name them
- [ ] 6.2 CLAUDE.md Reference section: a line pointing to `docs/manual/` and its two scripts
- [ ] 6.3 `docs/dev/testing.md`: describe `tests/test_manual.py` and the offline `docs/manual/screenshots.py` run; `.claude/agents/change-implementer.md`: mention the manual update for user-facing changes
