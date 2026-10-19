## Context

The README is a command-line note from before the grid: it still says "there is no distance tracking" and covers none of maps, scenarios, objectives, the map and scenario editors, tiles, overlays, motion or auto-play. Everything a user needs exists, but in places written for developers: `docs/dev/` (function names, caches, test hooks) and `openspec/specs/` (requirements). Both were checked against the code in the docs split (PR #36), so they are a reliable source.

Two readers:
- **Players** run `fight.py`, pick a scenario, fill its slots with fighters and play: the fight screen, the map, the AI, saving and resuming. They never open a JSON file.
- **Creators** make characters (with the `brawl-character` skill or the editor), actions, objects, creatures, maps and scenarios, mostly in `editor.py`, sometimes by hand in JSON, and some drive fights from `resolve.py` for their own narration.

The apps are Textual: `App.run_test(size=...)` drives them headless (the TUI tests already do, through `tests/tui.py`) and `App.export_screenshot()` gives an SVG of the screen with no extra dependency. The fight screen's keys are already a table (`fight.KEY_GROUPS`, `fight.key_rows()`), every editor class declares `BINDINGS`, and every editor form field carries a help text (`editor.SECTIONS`, `SHEET_SECTIONS`, `CREATURE_SECTIONS`; `test_form_covers_every_field` requires a field per schema key).

## Goals / Non-Goals

**Goals:**
- A README that says what this is, how to install it and how to play a scenario in a couple of commands, and links onward.
- A manual with a path for each reader, from a first fight to writing a scenario with waves.
- Screenshots that can be regenerated in one command whenever a screen changes.
- Checks that fail when the manual falls behind the apps in the places where drift is likely: links and images, keys, command-line flags, data fields.

**Non-Goals:**
- No documentation site or generator (MkDocs, Sphinx): plain Markdown reads well on GitHub and in the Obsidian vault the project lives in.
- No change to `docs/dev/`, the specs, the engine or the apps. If writing the manual turns up a bug or a spec gap, it is reported, not fixed here.
- No translation, no API reference for library use (that stays in `docs/dev/cli.md`).
- The old `docs/screenshots/` (map-look, map-motion, map-overlays) are left alone: archived changes refer to them.

## Decisions

### Layout: one page per topic under `docs/manual/`

```
README.md                      front page: what, install, first fight, links
docs/manual/
  README.md                    contents: "I want to play" / "I want to make things"
  getting-started.md           install, the first scenario, the first free fight
  playing.md                   a fight from start to end: picker, slots, placement, turns, the end, resume
  fight-screen.md              the screen's parts: roster, map pane, turn panel, details, log, strip
  map.md                       the map in play: moving, previews, overlays, overview, expanded map
  ai.md                        suggestions, AI-played fighters, sides, lethality, delay, pausing
  rules.md                     how a turn works: rolls, damage, conditions, grappling, compulsion, yielding, down and dead
  keys.md                      every key, by screen and group
  characters.md                sheets, stats and tiers, the skill, the strength rating
  actions.md                   writing actions: categories, costs, rolls, requires, effects; field reference
  objects.md                   objects and the ground
  creatures.md                 creature templates, spawning, fixed creatures (traps)
  maps.md                      map files, terrain, traps, lights, tiles and tilesets
  scenarios.md                 presets, slots, zones, objectives, waves
  editor.md                    the editor: actions, fighters, creatures, maps, scenarios, lint, balance figures
  command-line.md              resolve.py for narrators: act, options, status, the outcome JSON, the summary
  images/                      generated screenshots
```

Players read the first seven pages and `keys.md`; creators go on from `characters.md`. `rules.md` is shared: players want to know why a blow missed, creators need it to write actions. One page per topic instead of one long file, so each reader skips what they don't need and GitHub's outline stays short. `docs/manual/` beside `docs/dev/` keeps the two audiences apart.

Alternative considered: a single `MANUAL.md`. Simpler to link, but it would be well over 100k with the field reference, and a player would scroll past the action format to find the keys.

### Write from the specs, check in the apps

Each page is written from the matching spec and `docs/dev/` file, and every procedure is tried in the app (or in a headless `run_test` session) before it goes in. The manual uses the shipped data in its examples (the three scenarios, the shipped fighters and maps), so a reader can follow along. Style: plain second person, short sentences, task first ("To give a fighter a knife, ..."), no internal names (`why_not()`, `R.POOL`) outside `command-line.md`'s outcome reference.

### Generated reference sections, checked by tests

Three parts change whenever the apps do, so they are generated rather than written, between marker comments (`<!-- generated: keys -->` ... `<!-- end generated -->`), by one script, `docs/manual/generate.py` (offline, like the benchmarks):
- **Keys** (`keys.md`): from `fight.key_rows()` (fight screen and its modal screens, by group) and from the editor's classes' `BINDINGS` (by screen).
- **Action fields** (`actions.md`): from `editor.SECTIONS`: each field's label, kind and help text, by section. The form test already guarantees a field per schema key, so the reference is complete by construction.
- **Sheet and creature fields** (`characters.md`, `creatures.md`): from `SHEET_SECTIONS` / `CREATURE_SECTIONS`.

A test (`tests/test_manual.py`) regenerates each section in memory and fails when the file's section differs ("docs/manual/keys.md is out of date: run uv run python docs/manual/generate.py"). Alternative: write the tables by hand and test coverage only. Rejected: the help texts already exist, and a hand copy would drift in wording even when the coverage test passes.

### Screenshots: an offline script, SVG, one size

`docs/manual/screenshots.py` builds each shot from a recipe (`name`, the app and its arguments, `size`, a list of steps: keys to press, a predicate to wait for), runs it through `run_test()` with the helpers in `tests/tui.py` (`start`, `press`, `until`, `settled`), and writes `docs/manual/images/<name>.svg` with `export_screenshot()`. Every recipe uses fixed seeds, the `dark` tileset and motion and callouts off (except a shot that shows a callout), so a rerun on unchanged code gives the same picture. `--only NAME` regenerates one. Planned shots (about 12-15): the scenario picker, the slot screen, the placement screen, the fight screen at 160×45 mid-fight, the target and action choice with a move preview, the expanded map with the log strip, the overview, the threat and sight overlays, an AI suggestion in the details, the keys screen, the editor on an action with its balance figures, a fighter's strength panel, the map painter, the scenario placer.

SVG over PNG: it is what Textual exports with no dependency, stays sharp, renders on GitHub, and diffs as text. The cost is size (about 150-200 KB each, about 3 MB in total); acceptable for a docs folder, and the shot list is kept small for that reason.

A test runs one cheap recipe into `tmp_path` so the script can't rot silently; the full run is offline (`uv run python docs/manual/screenshots.py`), like `tests/stress.sh`.

### Other checks in `tests/test_manual.py`

- Every relative link in `README.md` and `docs/manual/*.md` points to an existing file (and an existing heading, for `#anchor` links); every image exists.
- Every `--flag` written after `fight.py`, `editor.py`, `resolve.py`, `rating.py` or `balance.py` in a code block is one that program's parser accepts (the parsers are built by the scripts' `main()`/`parser()` functions; the test reads their options without running them).
- Every page is reachable from `docs/manual/README.md`.

### House rule

`openspec/config.yaml` gains: a change that alters what a player or creator sees updates the manual page that describes it and reruns the screenshots it affects; its tasks say which. CLAUDE.md's Reference section gets a line pointing at `docs/manual/` and its generator.

## Risks / Trade-offs

- [The prose drifts from the apps in ways no test catches] → the house rule puts manual updates into every user-facing change's tasks; the generated sections and the flag check cover the parts most likely to change.
- [Screenshots go stale silently (a test can't tell a picture is outdated)] → they are cheap to regenerate (one command), and the house rule names the shots a change affects.
- [Exporting depends on Textual's SVG output, which can change between versions and make reruns differ] → reruns are only expected to be identical on the same Textual version; the script is the source, the SVGs are output.
- [Headless shots of a timing-dependent screen (AI thinking, motion) are flaky] → motion off, auto-play off, waits through `until()` on what the shot shows, never a timed pause.
- [The flag check needs the parsers without running the apps] → if a script builds its parser inside `main()` only, the task factors it out into a function (no behaviour change); otherwise the check uses `--help` output in a subprocess.
- [Writing from the specs repeats them in prose, a second copy to keep up] → the manual explains how to do things and why, not every rule's edge case; it links to `rules.md` and the field reference instead of restating, and leaves edge cases to the specs.

## Settled Questions

- Screenshots are dark only (half the size). `maps.md` mentions the `light` tileset and links the existing light shot in `docs/screenshots/map-look/`.
- The README keeps a short "for developers" section: three lines (tests, `docs/dev/`, `openspec/`) with links, and a link to CLAUDE.md.
