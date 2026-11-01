## 0. Before starting

- [ ] 0.1 `character-inventory` is merged into main (the party carries packs); branch from the main that has it

## 1. File, lint and state (engine)

- [ ] 1.1 `paths.py`: `CAMPAIGNS = DATA / "campaigns"`; `schema.py`: `Campaign`, `Party`, `Step`, `FlagRule`, `Join`,
  `NextOption`, `Ending` (design Decision 1), with `FIELD_HELP` entries for the manual's generated field reference
- [ ] 1.2 `src/fights/engine/campaign.py`: `load_campaign()` (scenarios resolved like a tournament's rounds, fighters
  named and numbered), `campaign_catalog()`, `find_campaign()`
- [ ] 1.3 `balance.campaign_errors()` (Decision 4), run by the loader
- [ ] 1.4 A shared base for `TournamentState` and `CampaignState` (fighter records, `sheet_for()`, control, atomic
  `save()`); `CampaignState` (Decision 5) with `start()`, `load()`, `open_step()`, `record_step()`; tournament tests
  unchanged
- [ ] 1.5 `carry()` (Decision 6), preset fates from `ScenarioState`, `sets`, `joins`, `next_step()`, `party_lost`
  (Decisions 2, 3, 7)
- [ ] 1.6 Tests (a new `tests/test_campaigns.py`, no Textual): Scenarios "A straight line", "An unknown step", "No way
  on after a loss", "A flag nobody sets", "A preset the scenario doesn't have", "An ally joins", "Hurt and loaded",
  "Gone for good" (engine part), "Nobody left", "Sparing the boss", "The boss died", "A loss"; a state round trip

## 2. Data

- [ ] 2.1 One shipped campaign in `data/campaigns/` (three steps over shipped scenarios, a preset-fate flag, a branch,
  an ally joining, two endings); `tests/fixtures/data/campaigns/` with a small one over the fixtures' scenarios
- [ ] 2.2 `tests/test_shipped_data.py`: every shipped campaign loads and lints clean

## 3. Fight screen

- [ ] 3.1 `src/fights/ui/fight/campaign.py`: `run_campaign()` / `resume_campaign()`, the `PartyScreen`, the
  `CampaignApp` (Decision 8), the step's fight (a `MatchApp`-like app: sides locked, ends at its outcome), the slot
  screen restricted to the living party
- [ ] 3.2 `fight.py`: `--campaign`, `--campaigns`, `--resume` on a folder with `campaign.json`
- [ ] 3.3 `start.py`: "New campaign", campaigns in the Resume list and its detail pane
- [ ] 3.4 Tests (`tui_fight`, through `tests/tui.py`, `ManualTimers`): Scenarios "Picking the crew", "More fighters
  than slots", "Gone for good" (screen part), "Quit mid-step", "After the ending", "The first look", "Back from a step",
  "Starting a campaign", "A campaign to resume"

## 4. Editor

- [ ] 4.1 `src/fights/ui/editor/campaigns.py` and the tree's Campaigns section (`--campaigns`): the form of
  Decision 10, the lint panel, New / Copy / Delete; the editor-docs entries for the new fields
- [ ] 4.2 Tests (`tui_editor`): Scenarios "Branching on a flag", "A dead end refused"; a campaign opened and saved
  without edits is byte for byte the same

## 5. Docs and finish

- [ ] 5.1 `docs/manual/campaigns.md` (new) and its links from the manual's `README.md`; `playing.md` (the start
  menu's New campaign), `editor.md` (the Campaigns form), `command-line.md` (`--campaign`, `--campaigns`, `--resume` on
  a campaign); test: Scenario "Writing a branch" (`tests/test_manual.py` checks links and flags)
- [ ] 5.2 `uv run python docs/manual/generate.py`; new screenshot recipes `campaign-screen` (the campaign screen after
  a step) and `editor-campaign` (the campaign form) in `docs/manual/screenshots.py`, run with `--only`; rerun
  `start-menu` only if the home changes (it doesn't: the New list does)
- [ ] 5.3 `docs/dev/scenarios.md`: a Campaigns section (the shared state base, why flags only accumulate, preset
  fates read at the outcome, the fallback-per-result lint rule)
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
