## Context

Tournaments already run a sequence of scenario fights: `TournamentState` (`src/fights/engine/tournament.py`) keeps
`tournament.json` in the tournament's folder beside one fight folder per match, carries each fighter's status between
matches (`status`, recovered by `recover()`: half max HP back, a wound healed, stamina full, conditions and the held
object gone), writes creatures and numbered copies as sheets into `participants/` (`sheet_for()`), opens a match with
`open_match()` (each fighter joins with their carried status) and records it with `record_result()`. The fight screen
side (`src/fights/ui/fight/tournament.py`) loops between a `TournamentApp` (the bracket) and a `MatchApp` (the fight
screen on the scenario, ending at its outcome), one app at a time; `--resume` on the folder goes back to the bracket or
the match in progress. A scenario fight decides its outcome through `objectives.py` (`ScenarioState`: `refs` preset id
→ fighter id, `fled`, `outcome` `{side, result, text}`), and `T.winner_of()` turns an outcome into a side's win or loss.
The start menu (`src/fights/ui/fight/start.py`) lists new runs and saved ones (`saved_runs()`).

`character-inventory` (a prerequisite) adds `pack` to a fighter's status.

## Goals / Non-Goals

**Goals:**
- A campaign is a file, played through the same machinery as a tournament (state file, a fight folder per step, a
  loop of two apps, resume), with a party that carries wounds, gear and deaths from step to step.
- Branching that a story needs (on the outcome and on what became of named people) without a scripting language.
- Every campaign file checked before it can start (no step without a way on, no unknown step, preset or scenario).

**Non-Goals:**
- No flags that change a scenario's content (which presets appear, which objectives): a different scenario is a
  different step. No counters, no numbers in flags, no clearing a flag.
- No shops, money, experience or levelling. No AI-only campaigns (auto-play exists per fighter, but nobody
  schedules unattended campaigns).
- No retries of a step: a loss is a branch like any other (it may lead to a step that replays the same scenario).

## Decisions

**1. A campaign file.** `schema.Campaign`:
```json
{
  "name": "Night Shift",
  "briefing": "...",
  "party": {"size": 2, "roster": [{"sheet": "fighters/<id>.json"}, {"creature": "thug"}]},
  "start": "alley",
  "steps": [
    {"id": "alley", "scenario": "Dogs in the Alley", "side": "players", "briefing": "...",
     "sets": [{"flag": "boss_spared", "when": {"alive": "boss"}}, {"flag": "won_alley", "when": "win"}],
     "joins": [{"sheet": "fighters/<id>.json", "when": "win"}],
     "win_text": "...", "lose_text": "...",
     "next": [{"result": "win", "flags": ["boss_spared"], "go": "rooftop"},
              {"result": "win", "go": "warehouse"},
              {"go": "captured"}]}
  ],
  "endings": [{"id": "free", "result": "win", "text": "..."}, {"id": "captured", "result": "lose", "text": "..."}]
}
```
`party.size` 1 to 6; `party.roster` optional (absent: any sheet of the fighters folder or common creature). A step's
`side` is the party's side in its scenario (absent: the side of the scenario's first slot); `id`s are snake_case and
unique across steps and endings. Scenarios resolve like a tournament round's (`--scenario` rules). `_`-prefixed keys
are notes. *Alternative:* a step list in order with `next` implied. Rejected: branching is the point; an explicit `go`
reads the same for a straight line.

**2. Flags: set at a step's end, tested by `next`.** `sets` is a list of `{flag, when}`; `when` is `"win"`,
`"lose"`, `"always"`, or `{alive | dead | fled: preset_id}`. A preset's fate is read from the step's
`ScenarioState` and fight state when the outcome is reached: `fled` when its fighter id is in `fled`, `dead` when its
status is dead, else `alive` (down and out cold count as alive). Flags are a set of names in the state; they only
accumulate. `next` options are tried in order; an option matches when its `result` (absent: either) equals the step's
result and every name of `flags` is set and none of `not_flags`; `go` names a step or an ending. *Alternatives:* flags
as a condition language (and/or/not trees) — rejected, an ordered list of conjunctions with a fallback covers it and
lints simply; flags set by events mid-fight (a preset knocked down once) — rejected, needs hooks in the turn loop.

**3. The step's result.** `T.winner_of(outcome, {"party": side, "foes": other})`: a win when the outcome is the
party's side winning or another side losing a `protect`; otherwise a loss. A step's fight ends at its outcome (no `K`,
as a tournament match: `NO_KEEP_GOING`); a fight with no outcome can't be recorded and stays the current step. A party
with nobody alive after a step (every member dead) ends the campaign at the built-in ending `party_lost` (lose, "No one
is left to go on."), whatever `next` says.

**4. The lint (`balance.campaign_errors()`, run by the loader and the editor).** Errors: an unknown `start`, `go` or
preset id in `sets` (checked against the step's scenario presets' `id`s); a duplicate id; a scenario that doesn't
resolve or has its own lint errors; a step's scenario with no slot on the party's side, or a slot on another side (no
one would fill it); no option reachable for a win, or for a loss, without flags (each step needs a fallback per
result: an option whose `flags` and `not_flags` are empty and whose `result` is that result or absent); a roster
smaller than `party.size`; a `joins` sheet or creature that doesn't resolve. Briefings and texts are free text,
like a scenario's briefing (the no-digits rule is the narrator's, not theirs). Warnings: a step no `go` reaches; an ending no `go` reaches; a flag tested that no step
sets.

**5. State: `CampaignState`, `campaign.json`.** In the campaign's folder (`data/logs/<stamp>_campaign/`): `version`,
the campaign as loaded, `party` (fighter ids in order), `fighters` (records like a tournament's: id, name, sheet or
creature), `status` ({fighter: status as they left their last step}), `control` ({fighter: ai | player}), `dead`,
`flags`, `history` ([{step, folder, result, text, fighters}]), `current` (the step being played and its folder, or
None), `next` (the step to play) and `ending` (once over). Atomic writes as `TournamentState.save()`. Fighters' sheets
go through `sheet_for()`'s rule (a creature or a renamed copy written once into the folder's `participants/`), so the
code is shared: the common parts of `TournamentState` (fighter records, `sheet_for()`, `save()`, `control`) move into a
small base both states use. *Alternative:* reuse `TournamentState` with a "campaign" format. Rejected: stages, draws,
tables and seeds mean nothing here.

**6. Carry over (`campaign.carry(status)`).** `tournament.recover()` with the held object and the pack kept: half max
HP back, a wound healed, stamina full, no conditions, no position, the `holding` and `pack` as they ended (the fight's
own drops already happened: a fighter who went down dropped their held object on that scenario's ground). A fighter
dead at the end of a step joins `dead` and never fills a slot again. A fighter who fled is alive and carries on.
Loot is what the party holds and carries at the outcome; the ground stays behind.

**7. Joining.** `joins` entries (`sheet` or `creature`, `when`: `"win"` default, `"lose"`, `"always"`, or a flag test
`{flag}`) are added to the party after the step, fresh (their starting status), on the player's control. Names are
numbered across the campaign as in tournaments ("Thug", "Thug 2").

**8. The loop (`src/fights/ui/fight/campaign.py`).** As `run_tournament()`: a `CampaignApp` shows the campaign screen
and returns the next thing to do; a step plays as a `StepApp` (a `MatchApp`-like fight screen on the step's
scenario, sides locked, ending at its outcome); then the campaign screen again. Before the first step the
`PartyScreen` picks the party (`party.size` fighters, from the roster or the fighters folder and creatures, as the start
menu's new-fight list); before each step the slot screen, restricted to the living party, fills the scenario's
party-side slots (party order by default, nobody twice; slots left empty when the party is short). The campaign screen:
the story so far (each step played with its result and text), the party (HP, wounds, held object, pack, dead struck
through), the next step's briefing; Enter plays it, `a` toggles a fighter's AI, ctrl+q quits (the state is saved).
At an ending it shows the ending's text and result.

**9. Command line and menu.** `uv run fight --campaign NAME|PATH` (`--campaigns DIR`, default `data/campaigns/`)
starts one; `--resume <folder>` on a folder with `campaign.json` goes back to the campaign screen, or reopens the step in
progress (its fight folder resumed as a step). The start menu's New list gains "New campaign" (a list like "New
tournament", unusable campaigns dimmed with their first lint error); Resume lists campaign folders (kind "campaign",
the campaign's name, the next step's scenario or the ending).

**10. Editor.** A Campaigns section (`--campaigns`) and a form: name, briefing, party size and roster (added from the
fighters folder and creatures), start, and the steps as an ordered list, each with its scenario (picked from the
scenarios folder), side, briefing, texts, `sets` rows (flag, when), `joins` rows and `next` rows (result, flags,
not_flags, go); endings as rows (id, result, text). Saving runs the lint; errors block. New, Copy and Delete as for
tournaments.

## Risks / Trade-offs

- [A campaign that can't end] → the lint's fallback-per-result rule guarantees a way on from every step; cycles are
  allowed (a loss can send the party back), and the party running out of fighters ends it.
- [Sharing code with tournaments] → a small base class for the fighter records, `sheet_for()`, control and saving;
  the tournament's tests must stay green unchanged.
- [Preset fates on a fight that was resumed] → read from the saved `ScenarioState` (`refs`, `fled`) and the state's
  statuses, both saved per turn.
- [Packs grow without bound] → capacity is the inventory's hard limit.

## Migration Plan

New files and folders only; `campaign.json` starts at version 1. Tournaments' state files are unchanged.

## Open Questions

None blocking. Later: flags that switch a scenario's presets or waves on and off; a campaign seed for unattended runs.

## What changed in practice

- **The shared base is `RunState` in `tournament.py`** (fighter records through `fighter_records()`, `sheet_for()`,
  `set_control()`, `find()`, the atomic `save()` writing the subclass's `STATE_FILE`). `TournamentState` moved onto it
  unchanged; the tournament tests didn't move.
- **The lint is `balance.campaign_lint()`** returning (errors, warnings); `campaign_errors()` is its errors, for the
  loader. Its hooks are the tournament lint's plus `scenario_for(path) -> (record, errors)`, so the editor lints the
  scenarios it holds in memory. A duplicate id says "id 'x' is used twice (steps and endings share their ids)".
- **`party_lost`** is built in unless the campaign has its own ending of that id; a `go` may name it. A step whose
  `next` matches nothing (only an old or hand-broken file can have one) also ends there.
- **A step's fight that stops with no outcome** (the fight screen's own "fight over") and with nobody of the party
  able to act again is recorded as a loss for the party ("the party is out of the fight"), instead of staying the step
  in progress: otherwise a campaign could be stuck on a finished fight with nothing to do (Up on the Mezzanine, for
  one, has no objective for the thugs). With someone of the party still able, it stays as the design says.
- **The slot screen is the scenario's own `SlotScreen`**, pushed on the campaign screen with the living party as its
  sheets and the party side's slots cut to the living party's size, the first ones filled in party order. Its Enter
  hands back sheet paths, mapped to fighter ids by `sheet_for()`.
- **The party picker is its own app** (`PartyApp`, run before the state exists): nothing is written until the party
  is full, and Esc leaves no folder behind. Space adds, minus takes the last one off, Enter starts.
- **`--auto NAME`** works for campaigns too (a party fighter on the AI), as for tournaments.
- **Shipped data**: Night Shift is the alley (Dogs in the Alley, Zoie Ross joins on a win), the park (Wolves in the
  Park, whose alpha preset got the id `alpha`; `alpha_alive` set when it lives) and, when the alpha got away, the
  mezzanine (Up on the Mezzanine); four endings. The fixture campaign (`Fixture Night`) names the fixtures' scenarios
  by name (a renamed file in the shipped-data checks would break a stem).
- **Tests**: the fixtures have no thug creature, so the spec's "a thug" is a wolf in the tests ("Wolf", "Wolf 2"),
  and "Hurt and loaded" gives Aida Grassi a 28 max HP status directly (the fixture sheet has 30). The editor tests
  copy the fixtures' campaigns like the other folders (`test_editor.data`, `make_app(campaigns=)`).
- **The editor form** shows one step at a time (a step list and its buttons) with its rows rebuilt on structural
  edits; a `when` is typed as text ("alive: boss", "flag: name"), a join's default `win` is left unwritten. Changing
  a step's id renames the `start` and every `go` that named it (when the new id is free). Scenarios are written by
  file stem, as a tournament's rounds are.
