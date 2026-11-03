## Why

Wave 5 of `next_features/10_web_v3_roadmap.md`, beside `web-world`. `web-fight` (wave 4) puts the fight screen, its
dialogs, the scenario picker and the slot screen on presenters and plays them in the browser, but a tournament and a
campaign are still Textual apps around it: the bracket (`TournamentApp`), a match (`MatchApp`), the party picker
(`PartyApp` and `PartyScreen`), the campaign screen (`CampaignApp`) and a step (`StepApp`), in
`src/fights/ui/fight/tournament.py` (842 lines) and `src/fights/ui/fight/campaign.py` (750 lines), driven by 62
`tui_fight` tests. `MatchApp` and `StepApp` reach the fight presenter only through `web-fight`'s compatibility layer
(`FIGHT_STATE` forwarding and the named `HOOKS`). In the web start menu New tournament, New campaign and Resume of
their folders still say "isn't in the web version yet". This change moves those five screens onto presenters, runs
the Textual versions on them, plays tournaments and campaigns in the browser, and takes the compatibility layer's
tournament and campaign parts away.

## What Changes

- **The bracket on a presenter** (`fights.present.tournament`): `Bracket` shows what `TournamentApp` shows (the
  stages as columns, a round robin's table and its matchdays, the fighters still in, the message line) with the same
  keys (`enter`, `a`, `A`, `p`, `left` / `right`, `b`, `s`, ctrl+q, `?`); the countdown before an all-AI match and
  "any key but Enter and `p` pauses it" run on the context's timers. `bracket_text()`, `table_text()`,
  `stage_columns()` and the rest of the drawing move with it, re-exported.
- **A match on the fight presenter**: `MatchFight`, a `FightPresenter` subclass, holds `MatchApp`'s logic (the
  sub-title, the referee, the round limit, the high-risk extra rounds, the recorded result, undo refused once
  recorded, `K` refused, Enter back to the bracket, the unattended return on a timer, control saved at once). The
  sides screen's lock is a parameter of `web-fight`'s `Sides` presenter, in place of the `MatchSidesScreen` and
  `StepSidesScreen` subclasses.
- **The campaign on presenters** (`fights.present.campaign`): `Party` (the party picker), `Campaign` (the story, the
  party, the next step; Enter pushes `web-fight`'s `Slots` presenter for the living party) and `StepFight` (a step's
  fight: recorded at its outcome, a stalled party a loss, `K` refused, Enter back). `fighter_line()`, `story_text()`,
  `next_text()` and `candidates()` move with them.
- **One loop logic for both front ends**: `TournamentFlow` and `CampaignFlow` say which screen follows which (the
  bracket, the match, the bracket again; the party, the campaign screen, the step, the campaign screen again; a run
  in progress resumed first). The Textual `play()` loops drive a flow one app per screen as today; the web's play loop
  hands over to a flow when the start menu chooses a tournament or a campaign and takes the menu back when it ends.
- **The Textual apps on the presenters.** `TournamentApp`, `PartyApp` and `CampaignApp` become `PresenterApp`s and
  `MatchApp` and `StepApp` `FightApp`s over `MatchFight` and `StepFight`, their constructors, `run()`, `ready` and
  the attributes the tests and the other modules read kept. `StepApp` stays the base of the world's `PlaceApp` and
  `PeaceApp`, whose overrides keep being called through the hooks until `web-world` moves them.
- **The compatibility layer shrinks.** The hooks and forwarded names only `MatchApp` and `StepApp` used leave
  `HOOKS` and `FIGHT_STATE`; the rest stays for `PlaceApp`, `PeaceApp` and `FightSaves`, and goes with whichever of
  this change and `web-world` lands last.
- **No new kit component.** The five screens use `Header`, `Footer`, `Pane` (scrolling), `Row`, `Column`, `Static`,
  `OptionList`, and `web-fight`'s `Select`, `Checkbox` and focus styles (the sides and slot screens). No `Tree`,
  `ContentSwitcher`, `Collapsible` or `TabbedContent`; the bracket is Rich text in columns. One layout case is added: a
  row of `width: auto` columns wider than its pane is cut at the pane's edge, as Textual's `Horizontal` cuts it.
- **Tournaments and campaigns in the browser**: `uv run fight --web --tournament NAME`, `--campaign NAME` and
  `--resume` of a tournament's or a campaign's folder; the web start menu's New tournament, New campaign and Resume of
  their folders. New world, the DM and Resume of a chronicle still say "isn't in the web version yet" until
  `web-world`.
- **Parity**: the cells of the bracket (knockout and round robin), the party picker, the campaign screen and a match's
  and a step's fight equal Textual's; the manual's `bracket`, `bracket-round-robin` and `campaign-screen` shots
  unchanged under the adapter; the side-by-side page for the user's sign-off; browser smoke tests; `tests/bench_ui.py
  --campaign-tournament`. The tests move to the presenter harness, counted per screen before and after.

## Capabilities

### New Capabilities

- `web-campaign-tournament`: tournaments and campaigns in the browser (`fight --web` with one, the start menu's
  choices), their screens' and loops' logic free of Textual, the countdown and the unattended return on the context's
  timers, the compatibility layer shrunk, their cell parity, the tests counted, the two screens' rows at parity.

### Modified Capabilities

- `tournaments`: the bracket and a match run on presenters, as before (every key, message, file and result unchanged).
- `campaigns`: the party picker, the campaign screen and a step run on presenters, as before.
- `fight-screen`: the apps built on `FightApp` (from `web-fight`'s requirement): a match and a step are presenters
  now; a world's place and peaceful place keep their overrides through the hooks.
- `ui-presenters`: a program hands over to a flow and takes the screen back when it ends (from `web-fight`'s
  requirement).
- `web-fight`: `fight --web` and the web start menu play tournaments and campaigns; only worlds, the DM and
  chronicles are still not there (from `web-fight`'s requirements).
- `web-shell`: the start menu in the browser, its not-here-yet list cut to New world and a chronicle (from
  `web-fight`'s copy of the requirement).

## Dependencies

`web-fight`, merged and archived before this one is (this change's MODIFIED requirements are `web-fight`'s, and it
builds on `FightPresenter`, `HOOKS`, `FIGHT_STATE`, `Sides`, `Slots`, `PlayLoop` and `Program.next()`). Run beside
`web-world` (wave 5), which shares little with it: the pieces both need (`StepFight`, `Party`, `fighter_line()`, the
shared test helpers) are this change's, and `web-world` builds on them and merges after it (both designs say so); if
it lands first after all, it brings them as written here (see the design). The editor waves (6, 7) don't depend on it.

## Impact

- New: `src/fights/present/tournament.py` (`Bracket`, `MatchFight`, `Match`, the bracket's text, `TournamentFlow`,
  the setup), `src/fights/present/campaign.py` (`Party`, `Campaign`, `StepFight`, `Step`, `StepRun`, the campaign's
  text, `CampaignFlow`, the setup), `tests/loop_scripts.py` (the loop helpers the world's tests import),
  `tests/test_campaign_tournament_parity.py`, `tests/test_web_campaign_tournament.py`.
- Changed: `src/fights/ui/fight/tournament.py` and `campaign.py` (the apps as presenter shells, the logic moved and
  re-exported), `src/fights/present/fight/` (`HOOKS` and `FIGHT_STATE` cut, `Sides` with locked sides, `FightApp`
  taking a built presenter), `src/fights/present/loop.py` (the flows), `src/fights/present/layout.py` (a row cut at
  its pane), `src/fights/fight.py` (`run_target()` through the flows' setup), `src/fights/web/` (the targets
  `fight --web` takes), `tests/test_tournament_screens.py`, `tests/test_campaign_screens.py`,
  `tests/test_panel_keys_fight.py`, `tests/test_start_menu.py`, `tests/test_start_menu_settings.py`,
  `tests/bench_ui.py`, `tests/select.py`, `docs/manual/generate.py` (`FIGHT_MODULES`, `FIGHT_OTHER`),
  `docs/manual/screenshots.py` (the three recipes build the shells as before).
- Docs: `docs/manual/command-line.md`, `docs/manual/tournaments.md`, `docs/manual/campaigns.md` (`--web`),
  `docs/dev/presenters.md`, `docs/dev/ui.md`, `docs/dev/web.md`, `docs/dev/testing.md`, the roadmap's wave 5 row and
  the parity table's "campaign, party" and "tournament, match" rows.
