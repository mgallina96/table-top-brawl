## 0. Before starting

- [ ] 0.1 Read `docs/dev/presenters.md`, `docs/dev/web.md`, `docs/dev/ui.md`, `docs/dev/testing.md` and what
  `web-fight` shipped (`fights.present.fight`: `FightPresenter`, `HOOKS`, `FIGHT_STATE`, `FightSetup`, `Sides`,
  `fights.present.scenario.Slots`, `fights.present.loop.PlayLoop`, `Program.next()`, `presenter_host.PresenterApp`
  and `screen_for()`); match this change's names to them. Check whether `web-world` has landed: if it has, `StepFight`,
  `Party` and `tests/loop_scripts.py` already exist (use them, don't redo them) and the not-here-yet list and the
  `web-fight` / `web-shell` deltas are re-based on its text
- [ ] 0.2 Read `src/fights/ui/fight/tournament.py` and `src/fights/ui/fight/campaign.py`, and the parts of `world.py`,
  `peace.py` and `saves.py` that use them; list every binding, message, sub-title and result of the five screens, and
  every `HOOKS` and `FIGHT_STATE` name each Textual class still overrides, reads or writes
- [ ] 0.3 Count the `tui_fight` tests per screen (`uv run pytest --collect-only -q -m tui_fight`) and check them
  against the design's counts (tournament 50, campaign 12); record them in `docs/dev/testing.md`

## 1. The runs' logic out of Textual

- [ ] 1.1 `fights.present.tournament`: `Match`, the bracket's text (`match_lines()`, `bracket_text()`, `table_text()`,
  `later_text()`, `future_text()`, `stage_columns()`, `matchdays()`, `fighter_hp()`, `stage_title()`, the words and
  constants), the set-up (`match_setup()`, `resumed_match_setup()`, `saved_match()`, `screen_options()`,
  `match_seed()`, `unfinished()`, `tournament_folder()`, `start_tournament()`, `resume_tournament()` through
  `p.error()`); `fights.ui.fight.tournament` re-exports them
- [ ] 1.2 `fights.present.campaign`: `StepRun`, `Step`, the campaign's text (`fighter_line()`, `story_text()`,
  `next_text()`), `candidates()`, `CAMPAIGN_CSS` as the shared style, the set-up (`fight_setup()`,
  `resumed_setup()`, `step_setup()`, `resumed_step_setup()`, `unfinished()`, `campaign_folder()`, `set_auto()`,
  `start_campaign()`, `resume_campaign()`); `fights.ui.fight.campaign` re-exports them and keeps `fight_app()` and
  `resumed_app()` building the app class asked for from a setup, so `world.py` is unchanged
- [ ] 1.3 `tests/test_layout.py`: `fights.present.tournament` and `fights.present.campaign` under the presenters'
  import rule; `tests/select.py` taught the new paths
- [ ] 1.4 Tests, one per scenario: the old names still work

## 2. The screens on presenters, in Textual

- [ ] 2.1 `Sides` (`fights.present.fight.screens`) takes `locked`, `locked_text` and `on_control`; the sides screen of
  a free fight unchanged; `MatchSidesScreen` and `StepSidesScreen` deleted
- [ ] 2.2 `Bracket`: the view with `TournamentApp`'s ids and CSS, the columns rebuilt from `stage_columns()`, the
  table shown only in a round robin, `left` / `right` listed only then, `PANELS`, the countdown on the `"start"` and
  `"tick"` timers, any key but Enter and `p` pausing in `handle()`; `TournamentApp` a `PresenterApp` with its
  constructor, `run()`, `ready`, `state`, `paused`, `countdown` kept
- [ ] 2.3 `MatchFight(FightPresenter)`: `MatchApp`'s methods as overrides, the outcome hint passed rather than set,
  `#act` / `#dry` from `over`, the `"back"` timer, `Sides` with the participants locked; `MatchApp` a `FightApp`
  with `PRESENTER = MatchFight`, its constructor and `match`, `taken`, `auto_paused` kept
- [ ] 2.4 `Party` and `Campaign`: the views with the apps' ids and CSS, `PANELS`, the messages; `Campaign` pushes
  `Slots` for the living party; `PartyApp` and `CampaignApp` `PresenterApp`s with their constructors, `run()`, `ready`,
  `record`, `options`, `state` kept; `PartyScreen` the adapter's screen of `Party`
- [ ] 2.5 `StepFight(FightPresenter)`: `StepApp`'s methods, `HOOKS` plus `record_step`, `party_fighter`,
  `note_control`; `FightApp.PRESENTER` (default `FightPresenter`) and `FightApp(presenter=...)` for a built one;
  `StepApp` a `FightApp` with `PRESENTER = StepFight`, still the base of `PlaceApp` and `PeaceApp`
- [ ] 2.6 `HOOKS` and `FIGHT_STATE` cut to what a Textual class still uses (`finish`, `finish_scenario`,
  `action_keep_going`, `action_toggle_auto`, `action_sides`, `action_pause_auto`, `auto_paused`, `taken`, `match` out
  unless still used); if `web-world` has landed and both lists are empty, delete them with the forwarding and the
  unlisted-write check
- [ ] 2.7 `fights.present.layout` and `fights.present.render`: a `Row` whose children overflow it is cut at its edge
- [ ] 2.8 `docs/manual/generate.py`: `FIGHT_MODULES` and `FIGHT_OTHER` learn `Bracket`, `Party`, `Campaign` and the
  presenters' modules; `uv run python docs/manual/generate.py` leaves the key reference unchanged
- [ ] 2.9 Tests, one per scenario: after a match as before, a locked side, matchdays only in a round robin, the party
  must be full, a sheet once and a creature twice, back from a step as before, a tournament match's undo is still
  refused, the slot screen from a campaign, a match is its own presenter, every hook has an override, a place still
  records through its override; the world, peace, saves, DM, night, NPC, trade, roam, rest, money, arcs and road
  screens' `tui_fight` tests green as they are

## 3. The flows

- [ ] 3.1 `TournamentFlow` and `CampaignFlow` (`first()`, `next(value)`, `paused` carried, a run in progress first, a
  new campaign's party before its state); `presenter_host.run_flow()`; the Textual `play()`, `run_tournament()`,
  `resume_tournament()`, `run_campaign()` and `resume_campaign()` drive them; `fight.run_target()` unchanged in what
  it calls
- [ ] 3.2 `PlayLoop.next()` hands over to a flow on a tournament's or a campaign's choice and on Resume of their
  folders, and takes the menu back when the flow gives None; the not-here-yet list keeps only the world's and the
  chronicle's entries (and the DM)
- [ ] 3.3 Tests, one per scenario: from the menu to a cup and back, the same flow in Textual

## 4. The tests to the harness

- [ ] 4.1 `tests/loop_scripts.py` with `scripted()`, `argv()`, `pick()` (on the party presenter under the adapter),
  `win_step()`, `survive_step()`, `text_of()`, `new_state()`; `test_campaign_screens.py` imports them back
- [ ] 4.2 Harness fixtures for `Bracket`, `Party`, `Campaign` and a `MatchFight` / `StepFight` fight at 160×48, and a
  flow driver; a port script in `.scratch/web-campaign-tournament/` for the mechanical part
- [ ] 4.3 Move, file by file, keeping each green: `test_tournament_screens.py`, `test_campaign_screens.py`,
  `test_panel_keys_fight.py`'s bracket test and `test_start_menu.py`'s cup test where they aren't the design's six
  adapter tests (`test_the_bracket`, `test_the_countdown`, `test_starting_a_cup`, `test_starting_a_campaign`,
  `test_quit_mid_match_and_resume`, `test_a_run_of_another_setting`), which keep `tui_fight`
- [ ] 4.4 Tests, one per scenario: the countdown on the harness's clock, a key pauses it, taken back before the
  return, the counts hold, the world's tests import as before; record the counts after in `docs/dev/testing.md`

## 5. Parity in cells

- [ ] 5.1 `tests/test_campaign_tournament_parity.py`: the layout engine's rectangles and the renderer's cells against
  Textual's for every screen the requirement lists
- [ ] 5.2 Tests, one per scenario: the bracket at three sizes, a bracket wider than its pane, the dead struck through
- [ ] 5.3 The pictures: `uv run python docs/manual/screenshots.py --only bracket bracket-round-robin campaign-screen`;
  tests, one per scenario: the bracket's pictures, the campaign's picture (the same pictures test, ids normalised)

## 6. In the browser

- [ ] 6.1 `fight --web` with `--tournament`, `--campaign` and `--resume` of their folders runs their flow as the
  program's first screens; `--world`, `--dm` and a chronicle's folder keep the not-here-yet line and status 1
- [ ] 6.2 Tests, one per scenario (`tests/test_web_campaign_tournament.py`): a cup in a tab, from the bracket to a
  match and back, a campaign in a tab, a world still waits, a cup from the menu, a campaign to resume, Esc on the
  party picker, a match in a fresh interpreter, a world on the command line, the world still waits, not here yet, a
  campaign is here

## 7. Parity, speed and docs

- [ ] 7.1 The browser smoke tests (`web`, Chromium): a cup in Chromium, a campaign in Chromium
- [ ] 7.2 `tests/bench_ui.py --campaign-tournament`: the bracket's start-up, `a`, `right`, the match's start, the
  campaign screen's start-up, the slot screen, Textual against the web, median and p95 beside the budget; test, one
  per scenario: the runs' rows; record the numbers in the roadmap's wave 5 notes
- [ ] 7.3 The side-by-side page of `bracket`, `bracket-round-robin`, `campaign-screen`, the party picker and a
  match's sides screen at `.scratch/web-campaign-tournament/parity.html`; say where it is (the user signs it off)
- [ ] 7.4 Docs: `docs/manual/command-line.md` (`fight --web` with `--tournament`, `--campaign` and their folders; the
  not-here-yet exit now only for worlds, the DM and chronicles), `docs/manual/tournaments.md` and
  `docs/manual/campaigns.md` (a line on playing them in the browser), `uv run python docs/manual/generate.py`;
  `docs/dev/presenters.md` (flows and `run_flow()`, `FightApp.PRESENTER`, the hooks' rule and what is left of the
  layer, `Sides`' lock); `docs/dev/ui.md` (where the tournament's and campaign's logic lives now, the apps as shells,
  `StepApp` kept for the world); `docs/dev/web.md` (the play loop's flows, an unattended tournament with no tab, what
  bit); `docs/dev/testing.md` (the counts per screen before and after, `tests/loop_scripts.py`, the six adapter tests
  and why); the roadmap's wave 5 row and the parity table's "campaign, party" and "tournament, match" rows
- [ ] 7.5 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
