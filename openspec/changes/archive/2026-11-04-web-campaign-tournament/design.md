## Context

Wave 5 of `next_features/10_web_v3_roadmap.md`, after `web-fight`, beside `web-world`. What exists (2026-11-03):

- `src/fights/ui/fight/tournament.py` (842 lines): `Match` (the match a `MatchApp` plays), `MatchSidesScreen` (the
  sides screen with the participants' sides locked and the AI ticks saved in the tournament), `MatchApp(FightApp)`
  (overrides `undo_refusal()`, `update_subtitle()`, `scenario_tick()`, `finish()`, `finish_scenario()` with an
  `extra` keyword, `begin_turn()`, `action_keep_going()`, `action_pause_auto()`, `action_toggle_auto()`,
  `action_sides()`; adds `referee()`, the high-risk extra rounds (`start_aftermath()`, `aftermath_tick()`,
  `end_aftermath()`, ...), `record_match()`, `back_unattended()` on a timer, `action_bracket()` on Enter; sets
  `OUTCOME_HINT` for a moment and `#act` / `#dry` disabled through `query_one()`), the bracket's text
  (`match_lines()`, `bracket_text()`, `table_text()`, `later_text()`, `future_text()`, `stage_columns()`,
  `fighter_hp()`), `TournamentApp(PanelKeys, App)` (panels `stages` "Bracket" (b) titled with the tournament's name
  and `people` "Still in" (s); `enter`, `a`, `A`, `p`, `left` / `right` for a round robin only (`check_action()`),
  ctrl+q, `?`; the countdown: `set_timer(countdown, action_play)` and `set_interval(1, tick)` on `self.clock`; any key
  but Enter and `p` pauses through `on_event()`), and the loop (`match_app()`, `resumed_match_app()`,
  `saved_match()`, `screen_options()`, `unfinished()`, `play()` carrying `paused` from app to app,
  `run_tournament()`, `resume_tournament()`).
- `src/fights/ui/fight/campaign.py` (750 lines): `StepRun` (the protocol a step reports to: a campaign's `Step` or
  the world's `PlaceStep`), `Step`, `StepSidesScreen`, `StepApp(FightApp)` (overrides `undo_refusal()`,
  `update_subtitle()`, `finish()`, `finish_scenario()`, `action_keep_going()`, `action_toggle_auto()`,
  `action_sides()`; adds `party_fighter()`, `record_step()`, `note_control()`, `action_campaign()` on Enter), the
  campaign screen's text (`fighter_line()`, `story_text()`, `next_text()`), `CampaignApp` (panels `story` (s),
  `party` (p), `nextpane` (n); Enter pushes `F.SlotScreen` for the living party, `a` toggles the AI, ctrl+q, `?`),
  `candidates()`, `PartyScreen` (panels `cands` "Fighters" (f) and `crew` "Party" (p); `space`, `minus`, Enter, Esc)
  inside `PartyApp`, and the loop (`step_app()`, `fight_app()`, `resumed_step_app()`, `resumed_app()`,
  `unfinished()`, `play()`, `run_campaign()`, `resume_campaign()`).
- The world builds on the campaign: `PlaceApp(FightSaves, StepApp)` (`world.py`, overrides `record_step()`) and
  `PeaceApp(FightSaves, StepApp)` (`peace.py`, 52 methods, overrides `begin_turn()`, `scenario_tick()`,
  `update_subtitle()`, `undo_refusal()`, `check_action()`, `save_settings()`, `after_turn()`, ... and reaches `#act`),
  `run_world()` picks the party with `FC.PartyApp`, places are set up by `FC.fight_app()` and `FC.resumed_app()`,
  the world screen draws its party with `FC.fighter_line()` and its CSS starts with `FC.CAMPAIGN_CSS`.
- `web-fight` leaves `MatchApp` and `StepApp` (and `PlaceApp`, `PeaceApp`) on the fight presenter through its
  compatibility layer: `FightApp` forwards the names of `FIGHT_STATE` to the presenter, and the presenter calls a
  method of `HOOKS` on its owner when the owner's class overrides it. Its `Sides` and `Slots` presenters replace the
  sides and slot screens (`CampaignApp` pushes `screen_for(Slots(...))`), and its `PlayLoop` with `Program.next()`
  plays the web start menu's fights; tournaments and campaigns there still notify "isn't in the web version yet".
- Widgets the five screens use, counted 2026-11-03 in `tournament.py` and `campaign.py`: `Static` 9, `OptionList` 3,
  `Header` and `Footer` 3 each, `VerticalScroll` 4, `Horizontal` 4, `Vertical` 1, `Button` 0 of their own (only the
  fight's `#act` and `#dry` reached), and through the sides and slot screens `web-fight`'s `Select`, `Checkbox` and
  `Input`. No `Tree`, `ContentSwitcher`, `Collapsible`, `TabbedContent`, `DataTable` or `TextArea`; the bracket is
  Rich `Text` (`reverse bold` for the next match, `✓` for a winner) in `Static` columns of `width: auto; min-width:
  24; margin-right: 3` mounted into a `Horizontal` inside a `VerticalScroll`.
- 62 `tui_fight` tests drive these screens (counted 2026-11-03 with `pytest --collect-only -m tui_fight`). The
  tournament (bracket and match) 50: `test_tournament_screens.py` 48, `test_panel_keys_fight.py::test_the_bracket`,
  `test_start_menu.py::test_starting_a_cup`. The campaign (party, campaign screen, step) 12:
  `test_campaign_screens.py` 11, `test_start_menu_settings.py::test_a_run_of_another_setting` (the menu, the party
  picker of another setting's campaign, the menu). The engine's tests (`test_tournaments.py` 121,
  `test_campaigns.py` 28) don't start an app and don't move. `test_world_screens.py`, `test_peace_screens.py` and
  `test_saves_screens.py` import `scripted()`, `argv()`, `pick()`, `win_step()`, `text_of()` and `new_state()` from
  `test_campaign_screens.py`.

## Goals / Non-Goals

**Goals:**

- One implementation of the bracket, a match, the party picker, the campaign screen and a step, and of the loops
  between them, run by both front ends until the cut-over.
- Tournaments and campaigns at parity in the browser (looks, tests on presenters, browser smoke tests, speed).
- `web-fight`'s compatibility layer cut to what the world's apps still need.

**Non-Goals:**

- The world's screens and apps (`WorldApp`, `PlaceApp`, `PeaceApp`, `FightSaves`, the journal, the DM): `web-world`.
- Anything new on these screens; no new key, word or file.
- The editor's tournament and campaign forms (wave 7b, `web-editor-scenarios`).

## Decisions

**One logic, as `web-fight` decided.** `TournamentApp`, `PartyApp` and `CampaignApp` become `PresenterApp`s whose
programs run `Bracket`, `Party` and `Campaign`; `MatchApp` and `StepApp` become `FightApp`s over `MatchFight` and
`StepFight`. Their constructors, `run()`, `ready` and the attributes the tests, the recipes and the other modules read
(`state`, `paused`, `countdown`, `record`, `options`, `match`, `step`, `auto_paused`, `taken`) stay, as properties
reading the presenter where the value now lives there. The tests move to the harness, and the manual's `bracket`,
`bracket-round-robin` and `campaign-screen` shots, taken again, must equal the committed ones.

**The presenters keep the apps' ids, panels and words.** `Bracket`'s view is `TournamentApp.compose()`'s tree with
its ids (`bracket`, `stages`, `stagerow`, `table`, `people`, `brmsg`) and `TournamentApp.CSS` as styles; the columns
are `Static`s with the `stage column` classes rebuilt from `stage_columns()` on every view (no mount and remove);
`#table` is `display: none` outside a round robin; `left` and `right` are bindings only a round robin's view lists
(Textual's `check_action()` hides them from the footer and the keys screen the same way). `Campaign` keeps `story`,
`storytext`, `right`, `party`, `nextpane`, `nexttext`, `cmsg`; `Party` keeps `partypanes`, `cands`, `crew`,
`crewtext`, `partymsg`. `PANELS`, `HELP_GROUP` ("Bracket", "Campaign", "Party", and the program's "Party picker"),
every message (`OVER`, `SIDES_LOCKED`, `NO_KEEP_GOING`, `PAUSED_NOTE`, the countdown line, "pick N more for the
party (space adds the highlighted one)", ...) and every sub-title are unchanged. The keys screen is `KeysPresenter`
with the groups the apps' `action_keys()` built (the open screen's group first, then the app's).

**The countdown on the context's timers.** `Bracket.arm()` sets `ctx.set_timer(max(countdown, MIN_TIMER), "start")`
and a one-second `"tick"` timer it sets again at each tick, and shows `ceil(countdown - ticks)` seconds: the same
numbers `tick()` computes from `self.clock` today, with no clock in the context (the harness's `advance(2.2)` and
Textual's `ManualTimers` both run two ticks). Cancelling is `ctx.cancel("start")` and `ctx.cancel("tick")`. Any key
but Enter and `p` pauses while armed: `Bracket.handle()` sees every `Key` event before routing it, as `on_event()`
does. `MatchFight` sets the unattended return as `ctx.set_timer(max(delay * RETURN_FACTOR, MIN_TIMER), "back")`.

**A match and a step are fight presenters.** `MatchFight(FightPresenter)` takes `match` and `paused` and holds
`MatchApp`'s methods as they are, its overrides now plain overrides of the presenter's methods (no hook): the
`extra` keyword of `finish_scenario()`, `OUTCOME_HINT` passed to the outcome's line instead of set on the instance for
a moment, `#act` and `#dry` enabled through the presenter's `over` (which the view reads) instead of `query_one()`,
`exit("bracket")` through the context. `StepFight(FightPresenter)` takes `step` (a `StepRun`) likewise. The sides
screen's two subclasses become two arguments of `web-fight`'s `Sides`: `locked` (fighter id to side, refused with
`locked_text` as a warning and the field set back) and `on_control` (called after an AI tick, which then
saves the control in the tournament or the campaign at once). `Match`, `Step` and `StepRun` move unchanged.

**`StepApp` stays the world's base until `web-world`.** `PlaceApp` and `PeaceApp` subclass `StepApp` and override
both fight methods and `StepApp`'s own (`record_step()`). So `StepApp` stays a class: a `FightApp` whose presenter
class is `StepFight` (`FightApp.PRESENTER`, a class attribute `web-fight`'s `FightApp` gains here, `FightPresenter`
by default), and `StepFight.HOOKS` adds `record_step`, `party_fighter` and `note_control` to `FightPresenter.HOOKS`,
so a `PlaceApp`'s `record_step()` is still the one called. A `super()` call in such an override reaches the
presenter's own method, as `web-fight`'s hooks do. `MatchApp` has no subclass and keeps only its constructor.

**The compatibility layer shrinks by a rule.** A name stays in `HOOKS` only while a Textual class in `src/` overrides
it, and in `FIGHT_STATE` only while one reads or writes it; a test lists both against the classes. Here the hooks only
`MatchApp` and `StepApp` overrode leave (`finish`, `finish_scenario`, `action_keep_going`, `action_toggle_auto`,
`action_sides`, `action_pause_auto`), and so do the names only they forwarded (`auto_paused`, `taken`, `match`;
`step` stays for `FightSaves.save_folder()`). What stays is the world's: `PlaceApp`, `PeaceApp` and `FightSaves`
(`begin_turn`, `scenario_tick`, `update_subtitle`, `undo_refusal`, `check_action`, `save_settings`, `after_turn`,
`record_step`, the save actions, ...). `web-world`, which lands after this change as the last of wave 5, finds both
sets empty and deletes `HOOKS`, `FIGHT_STATE`, the forwarding and the unlisted-write check entirely, and `StepApp`'s
and `MatchApp`'s shells become plain `FightApp(presenter=...)` calls.

**Order with `web-world`.** The two changes share `campaign.py`'s step and party picker. This change owns them:
`StepFight`, `Step`, `StepRun`, `Party`, `candidates()`, `fighter_line()`, `CAMPAIGN_CSS` (as the presenters' shared
style) and `fight_setup()` / `resumed_setup()` (what `fight_app()` and `resumed_app()` compute, as a `FightSetup`
with the presenter class, so `place_app()` builds a `PlaceApp` from it as before), in `fights.present.campaign`;
`fights.ui.fight.campaign` re-exports every name `world.py`, `peace.py`, `saves.py` and the tests import from it.
`web-world` builds its `PlaceFight` and `PeaceFight` on `StepFight` and starts a world with `Party`. The order is
decided: this change first, then `web-world`, which deletes what is left of the compatibility layer. Nothing else is
shared but `tests/loop_scripts.py` (below), the start menu's not-here-yet list, and the `web-fight` and `web-shell`
requirements both modify: this change leaves New world, the DM and a chronicle's Resume in the list, and
`web-world`'s deltas build on this change's text and empty it.

**Flows: one loop for both front ends.** `TournamentFlow(state, args)` and `CampaignFlow(state, args)`
(`fights.present.tournament`, `fights.present.campaign`) have `first()` and `next(value)` (a presenter, or None when
the run is over or quit), and hold what `play()` holds: the tournament's `paused` carried from the bracket into the
match (`MatchFight(paused=...)`) and back (`auto_paused`); a run in progress resumed first (`unfinished()`); the
bracket's "play" giving the next match, a match's "bracket" the bracket; a new campaign's party first, the campaign
screen's pick giving the step, a step's "campaign" the campaign screen; anything else (None: ctrl+q) ending the run.
In Textual `play()` drives the flow one app per presenter, as now (`presenter_host.run_flow(flow)`: a fight
presenter in its `FightApp` class, any other in a `PresenterApp`); the scripted tests that count the apps run
(`[StartApp, TournamentApp, StartApp]`) still see them. On the web `PlayLoop.next()` hands over to the flow when the
start menu exits with a tournament's or a campaign's choice (or Resume of their folders), asks the flow on each exit
until it gives None, then brings the menu back with its resume list read again. The start-up (`run_tournament()`,
`resume_tournament()`, `run_campaign()`, `resume_campaign()`: the file found and loaded, `--auto` names checked, the
state started in a new folder) moves to `start_tournament()` and the like, Textual-free, with errors still through
`p.error()`, which the web menu turns into its note as `web-fight` does for a fight.

**A new campaign's party before its state.** `run_campaign()` runs `PartyApp` before the campaign's state exists, and
Esc there writes nothing. `CampaignFlow.new(record, args)` keeps that: its first presenter is `Party`, its result
(the picks, or None) starts the state (`CampaignState.start()` in a new `campaign_folder()`, `set_auto()`) or ends
the run with no folder written.

**No new kit component; one layout case.** Everything the five screens draw is in the kit after `web-fight`:
`Header`, `Footer`, `Pane` with `scroll`, `Row`, `Column`, `Static`, `OptionList` with multi-line options (a party
line's second line of gear), the focus style (`#people:focus`, `.pane:focus-within`), and, in the sides and slot
screens, `Select`, `Checkbox` and `Input`. The one thing the layout engine lacks is a row whose children overflow it:
Textual's `Horizontal` has `overflow: hidden`, so a bracket of five stages at 100×30 shows the stages that fit and cuts
the next at the pane's edge. `fights.present.layout` learns it (the children laid out at their own widths, clipped to
the row), and the parity test pins it.

**The tests move to the harness, one for one.** Fixtures build a `Bracket`, a `Party`, a `Campaign` and a fight of
`MatchFight` or `StepFight` in the harness at 160×48 (the size `test_campaign_screens.py` and
`test_tournament_screens.py` use) from the arguments their tests pass today; a flow test drives `TournamentFlow` and
`CampaignFlow` with a harness per screen, as `scripted()` drives `App.run()`. `scripted()`, `argv()`, `pick()`,
`win_step()`, `text_of()` and `new_state()` move to `tests/loop_scripts.py`, working on Textual apps as before (for
the world's tests until `web-world` moves them) and imported back by `test_campaign_screens.py`, so the world's
`from test_campaign_screens import ...` lines keep working until `web-world` lands. Kept as `tui_fight`, one per
thing only Textual shows: the bracket's panel-key check (`test_the_bracket`), the countdown under `ManualTimers`
(`test_the_countdown`), the menu to the bracket and back in Textual (`test_starting_a_cup`), the menu to the party
picker to the campaign in Textual (`test_starting_a_campaign`), a match resumed from the Textual loop
(`test_quit_mid_match_and_resume`), the menu with another setting's campaign
(`test_a_run_of_another_setting`): 6. The counts before and after are written per screen in `docs/dev/testing.md`
and the roadmap's parity table.

**Cell parity as for the fight.** `tests/test_campaign_tournament_parity.py` runs each screen under the adapter and
through the layout engine and renderer and compares every rectangle and every cell: the Back Alley Cup's bracket
after its first match at 160×45, 120×40 and 100×30, with the countdown line; the Round Robin Cup's table and a
matchday; a knockout of 32 participants (five stages) at 100×30 (the cut row); the party picker of Fixture Night
with one picked and its message line; the campaign screen after the first step with a dead fighter struck through,
and after the ending; a match's fight with its sub-title and its sides screen with a locked side refused; a step's
fight at its outcome. The side-by-side page adds the browser's shots of the manual's `bracket`,
`bracket-round-robin` and `campaign-screen` for the user's eye.

**Keys in the browser.** The five screens' bindings pass `web-shell`'s audit with no second key: ctrl+q is the
fight's, `minus`, `space`, `a`, `A`, `p` and the arrows are plain keys, and `escape` on the party picker is the
host's to deliver. Nothing new to guard.

**An unattended tournament with no tab.** A web session keeps running while the server runs (`web-shell`), so an
all-AI tournament with auto-play on goes on playing matches after its tab is closed, as a terminal left open does,
and a tab that reconnects sees it where it got to. Nothing pauses on a disconnect (the open question).

## Risks / Trade-offs

- [The world's apps still subclass `StepApp`, so its overrides ride the hooks one wave longer] → `StepFight.HOOKS`
  lists the three names they add, the hook test fails on a name nobody overrides, and the world's 9 + 20 + 13
  `tui_fight` tests run unchanged as the gate.
- [Both wave-5 changes edit the start menu's not-here-yet list and the same `web-fight` / `web-shell` requirements]
  → each touches only its own entries of the play loop's list of choices still not in the web version (the
  tournament and campaign ones here, the world and chronicle ones there); `web-world` lands second and its deltas are
  written on this change's text.
- [A flow drives Textual apps one by one in tests, and a script that hangs ends the run at the timeout] → the flow
  tests run on the harness; only the six adapter tests start apps.
- [The bracket's columns rebuilt on every view] → they are a few `Text`s; the patch sends only the rows that changed
  (`web-shell`), and `bench_ui.py --campaign-tournament` measures it against the one-frame budget.
- [A tournament played in two tabs at once] → as with two terminals today, nothing stops it; each tab is its own
  session over the same folder, and the last save wins. Not new, not fixed here.

## Migration Plan

None for data: tournament and campaign folders, their fight folders and states open in either front end, both
driving the same `TournamentState`, `CampaignState` and `Session`. The Textual version stays the default
(`uv run fight`); `--web` opts in until the cut-over.

## Open Questions

- Should an all-AI tournament with auto-play on keep playing on the server when its last tab is closed? Default
  written: yes (as a terminal left open does; a reconnect sees it where it got to). The alternative pauses auto-play
  when a session's last tab disconnects, which adds a rule the Textual version doesn't have.

## What changed in practice

- **`HOOKS` and `FIGHT_STATE` were already computed, not listed** (web-fight part 3: `fight_hooks()`, `HOOKABLE`,
  the forwarders), so "the layer shrinks by a rule" is structural: `MatchApp` and `StepApp` define no `FightLogic`
  method any more (their overrides are `MatchFight`'s and `StepFight`'s), so they hand the presenter no hook; the
  hooks left are FightApp's dialogs and the world's apps' overrides. `StepFight.HOOKS` (`record_step`,
  `party_fighter`, `note_control`) join the hookable names for an app whose `PRESENTER` is `StepFight`, and
  `forward_hooks(StepApp)` gives them forwarders. A forwarder now calls the presenter class's own implementation
  (`getattr(type(fight), name)`), so `PeaceApp.update_subtitle()`'s super() reaches `StepFight`'s. The tests: "A match
  is its own presenter", "Every hook has an override" (no Textual app defines `action_keep_going`,
  `action_pause_auto`, `action_sides`, `finish`, `finish_scenario`), "A place still records through its override".
- **The sides screen's lock** was already `Sides(locked=, locked_note=, on_ai=)` (web-fight part 4); the names are
  kept (not `locked_text`, `on_control`). `open_sides(done, sides)` takes the locked one.
- **The bracket's keys:** ctrl+q moves to second in `Bracket.BINDINGS` and `Campaign.BINDINGS` (after Enter), where
  the app's ctrl+q showed in the footer before: so the footers and the manual's shots are unchanged, and the key
  reference's Bracket and Campaign tables list ^q second (a row order, regenerated). The tables are read from the
  adapter's screens `BracketScreen` and `CampaignScreen` (generate.py's `FIGHT_OTHER`, as `SlotScreen`'s).
- **Enter on a match or a step steps aside** before the outcome: `KY.Skip` (Textual's SkipAction) in the presenters,
  `route()` going on to the focused list; `MatchApp.action_bracket()` and `StepApp.action_campaign()` raise
  SkipAction in Textual (and with a dialog up).
- **"Any key pauses"** is `Presenter.key_seen()`, called by `route()` and `PresenterApp.on_event()`, not
  `Bracket.handle()` (the router hands a presenter a `Key` only when it has a binding for it).
- **A campaign's slot screen** has ctrl+q and `?` of its own (`Slots(quit_keys=True)`): the flow has no app-level
  keys while the campaign screen is up (its own ctrl+q is in its bindings), and the slot screen's ctrl+q ended the
  campaign app before. In Textual the `ViewScreen` takes the instance's bindings.
- **The party picker's keys** in a flow: the flow's `BINDINGS` and `HELP_GROUP` follow its screen (Program's ctrl+q
  and `?`, "Party picker", on the party picker only), which `PlayLoop` takes on at each screen.
- **The campaign's `--auto` names** are checked after the party is picked (as before); in the web loop the error is
  the menu's note, with no parser (`fight --web --campaign`) the run just ends.
- **The pictures:** `bracket-round-robin` equals the committed shot; `campaign-screen` equals origin/main's own output
  (the committed one was already stale: the fixtures' data moved since); the `bracket` recipe draws at random (no
  seed), so it was compared with origin/main's output under the same `random.seed()`: equal. The committed SVGs are
  left as they are.
- **Parity found, fixed in the renderer** (small, generic): a focused option list's own keys are Textual's merged
  ones (`left` / `right` from ScrollView shadow a round robin's matchdays in the footer); a Static's own Text style
  reads colour names as CSS colours (`bold red` is #ff0000 there, the ANSI theme's in a span or a log); a screen
  beneath a dialog has its logs at their ends. The match's sides screen is compared as opened (the refusal itself
  is the harness's test: a field's value set from outside keeps Textual's selection, which no key does). A fight's
  log thumb is left out of the comparison (web-fight's 80-column wrap pitfall), and a fight's regions (its roster sits
  in a stable gutter Textual measures a cell narrower).
- **The tests moved through a driver, not one by one by hand**: `flow_scripted()` (tests/loop_scripts.py) replaces
  `presenter_host.run_flow()` and runs each screen of the flow in its own Harness with the next script, so most
  bodies kept their shape; patches of `FT.COUNTDOWN` / `FT.match_app` became `PT.COUNTDOWN` / `PT.match_fight`.
- **Not done here:** the layout engine's "row cut at its pane" needed nothing new (the clip was already there: the
  32-participant knockout at 100×30 is cell-equal).
