## Context

- `fight.main()` (`src/fights/fight.py`) dispatches on the command line: `--tournament` or `--resume` on a folder with
  `tournament.json` -> `FT.run_tournament()` / `FT.resume_tournament()` (`src/fights/ui/fight_tournament.py`);
  `--scenario` -> `_main_scenario()`; no sheets, creatures or resume -> `_main_picker()` (the `ScenarioApp` picker
  when `--scenarios` has a usable scenario, else on to "need at least two characters"); otherwise a free fight
  (`_resume_settings()` for `--resume`, `_open_main_fight()`, `_main_chars()`, `_main_map()` with `--map` / `--maps`,
  `FightApp(...).run()`).
- A fight lives in `data/logs/<date>_<time>/` (`fight.settings` via `load_settings()`: `sheets`, `scenario`,
  `scenario_name`, `round`, ...; `fight.state`; `log.txt`); a tournament in `data/logs/<date>_<time>_tournament/`
  (`T.STATE_FILE`, with its match folders inside); `data/logs/cli/` is the `fights-resolve` CLI's fight. Older loose
  `<date>_<time>.txt` logs sit beside them.
- `ScenarioApp` is a small Textual app run before `FightApp` (which needs its fighters at construction): the same
  "one app at a time" pattern the tournament loop uses. `T.tournament_catalog()` lists tournaments with their errors.
- `FightApp` and `EditorApp` must stay at CBO 15 or less: the menu is its own module.

## Goals / Non-Goals

**Goals:**

- Bare `fight` reaches everything: resume any saved fight or tournament, start a free fight, a scenario, a tournament.
- Reuse the existing paths (resume, scenario picker, tournament loop, map picker, sides and placement screens).
- The command line unchanged.

**Non-Goals:**

- Deleting or renaming saved fights from the menu.
- Choosing sides, lethality, environment tags, seed or AI in the menu (the fight's own screens and keys do it).
- A settings screen (tiles, delay, motion): the command-line options still apply to whatever the menu starts.

## Decisions

### 1. One more app in the loop, returning a choice

`fight_start.py` holds `StartApp(App)`: run by `main()` when nothing on the command line says what to play. Its
`run()` returns a `Choice` (a small dataclass: `kind` in `resume`, `fight`, `scenario`, `tournament`; `path` (the
folder to resume or the tournament file); `sheets`, `creatures` for a fight) or None (quit). `main()` turns the choice
into the `args` the existing paths read (`args.resume`, `args.files` + `args.creature` + `args.maps`,
`args.tournament`) and calls them, so the menu adds no second way to start anything. Why not screens inside
`FightApp`: `FightApp` is built with its fighters and is at the CBO limit; the tournament loop already runs one app
at a time.

### 2. The loop: back to the menu

`main()` with no target becomes `while (choice := StartApp(...).run()) is not None: run(choice)`; each run's apps
exit as today (ctrl+q in a fight, `q` on the bracket), then the menu shows again with its lists re-read (a fight just
saved is at the top). The global state the fight screen sets per fight (`R.open_fight()`, the caches) is reset by
the paths themselves, as each `--resume` is today; a test runs two fights in a row from the menu to check nothing
leaks.

### 3. What can be resumed

`saved_runs(logs)`: the top-level folders of the logs folder, newest first by folder name (`<date>_<time>`), skipping
`cli` and anything that is neither a fight (`fight.settings`) nor a tournament (`T.STATE_FILE`): {path, kind
(`tournament`, `scenario` when the settings have a `scenario`, else `fight`), name (the tournament's or scenario's
name, else the fighters' names joined, from the settings' sheets), started (the folder's date and time, written
"27 Oct 09:52"), progress ("round 4"; a tournament: "next: A vs B (Semifinal)" or "won by A")}. A folder that can't
be read is listed as unusable with the reason (Enter says it), like a broken scenario in the picker.

### 4. The screens

`StartApp` shows one screen in the fight screen's frame (header "Brawl" / "start", rounded panes, footer):

- left, `#menu` (an `OptionList`): "New fight", "New scenario", "New tournament", then a separator and the resume
  list (`saved_runs()`), each two lines (the name in bold; kind, started and progress dimmed).
- right, `#detail`: what the highlighted entry is: for a saved run, its kind, fighters (or entrants), map, progress;
  for New fight / scenario / tournament, a line on what comes next.

Enter on "New fight" pushes `FighterPickScreen`: the fighters folder's sheets (`sheet_options()`) as a selection
list (Space toggles, a name already ticked can't be ticked twice) and the common creatures with a count (`+` / `-`),
"Start" (Enter) once two or more fighters are chosen ("pick at least two fighters" otherwise). The choice is
`fight` with the sheets, the creature ids (repeated by count) and the maps folder, so `FightApp` opens its map
picker.

Enter on "New scenario" returns `scenario`: `main()` runs `run_scenario()` with the picker (no scenarios usable: the
menu says so and stays).

Enter on "New tournament" pushes `TournamentPickScreen`: `T.tournament_catalog(--tournaments)` with each one's lint
(`balance.tournament_errors()`; unusable ones dimmed with the first error) and a summary pane (format, entrants and
who the AI plays, rounds with their scenarios, full recovery, playoff). Enter returns `tournament` with the path.

Keys: Enter (open / start), ↑ / ↓, Tab between panes, `q` and ctrl+q quit, `?` the keys screen
(`HELP_GROUP` "Start"); Esc on a pushed screen goes back to the menu.

### 5. The command line

Every existing option works as before and skips the menu. The options the menu doesn't set (`--tiles`, `--delay`,
`--motion`, `--callouts`, `--logs`, `--fighters`, `--maps`, `--scenarios`, `--tournaments`, `--seed`, `--auto`,
`--env`) apply to what it starts. "need at least two characters" now only comes from a command line with one sheet.

## Risks / Trade-offs

- [State leaking between two runs in one process (module globals like `R.FIGHT`, caches)] → each path opens its
  fight as `--resume` does; a test plays two fights from the menu in a row and checks the second's state.
- [A logs folder with hundreds of runs makes the menu slow to open] → `saved_runs()` reads only `fight.settings` /
  `tournament.json` (small), newest first; no fight state is loaded until one is resumed.
- [Bare `fight` changed: scripts or habits that relied on it opening the scenario picker] → the picker is one Enter
  away ("New scenario"); `--scenario NAME` is unchanged.

## Migration Plan

Nothing to migrate: saved fights and tournaments are read as they are. Rollback: revert the commit.

## Open Questions

(none)

## What changed in practice

- `main()` is split: `has_target(args)` decides between the menu (`fight_start.menu()`) and `run_target()` (the old
  dispatch: tournament, `--scenario`, then `_main_fight()`, the free fight or `--resume`). The menu's choices go
  through `run_target()` and, for New scenario, `main_picker()` (the old `_main_picker()`, made public).
- An error of the path a choice runs (`p.error()`, or a `SystemExit` with a message: a fight already over, a sheet
  that doesn't load) comes back as a line on the menu instead of ending the program: while a choice runs,
  `errors_raised(p)` makes `p.error()` raise instead of printing the usage and exiting.
- Two new fights started from the menu within the same second would have shared a `<date>_<time>` folder (the second
  resuming the first's state): `fight.new_fight_folder()` adds `_2`, `_3` ... when the folder exists (free fights and
  scenario fights; tournaments keep their `_tournament` folder as before).
- The New fight screen also shows the highlighted sheet's card (`sheet_card()`, as the slot screen does), and Space
  in the creatures pane ticks the highlighted sheet; `+` / `-` act on the highlighted creature from either pane.
- "At least two fighters" counts sheets plus creatures that aren't fixed (as `_main_chars()` does), so one sheet and
  a wolf can start.
- `fight_start.py` needs no change in `fight_tournament.py`: `run_tournament()` takes the tournament file's path in
  `--tournament` already.
