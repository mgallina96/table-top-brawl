## Why

- **The log lives outside its fight.** Every fight has its own folder (`data/logs/<date>_<time>/`, holding
  `fight.state`, `fight.settings` and the spawned creatures), but its log is still written next to it, as
  `data/logs/<date>_<time>.txt`. The logs folder ends up with a `.txt` beside every folder, and a fight isn't
  self-contained.
- **There is no prose-only record.** The log mixes everything a turn produces: initiative rolls, AI reasoning, the
  `[ACT]` line, roll breakdowns and the narrator line. To write a scene from a fight, the narrator lines have to be
  picked out by hand, together with every "does nothing" turn (traps with nothing in reach, fighters waiting).
- **Long descriptions swamp the narrator line.** The narrator line shows an action's `narration`, else its
  `description`, in parentheses after the action's name. Some of those texts run to 120–164 characters, and nothing
  warns about it.

## What Changes

- **The log moves into the fight's folder.** A new fight writes `data/logs/<date>_<time>/log.txt`. `--resume DIR`
  continues `DIR/log.txt`. If an older fight still has its log as `DIR.txt`, resuming moves it into the folder as
  `DIR/log.txt` first. `--no-log` and `--logs DIR` keep their meaning.
- **A narration-only log.** Beside it, `DIR/narration.txt` holds only the narrator lines, grouped by round: a
  `Round N` heading, then that round's lines joined into one paragraph in turn order. It leaves out:
  - turns that do nothing: the `wait` action ("do nothing") and skipped turns ("Blade trap does nothing.");
  - from a turn that moves and then waits, only the do-nothing part. The movement sentence is kept.

  Everything else a narrator line carries stays: bleeding, holds, waking up, waves arriving. A round is written when it
  ends, and the round in progress when the fight finishes or the app quits. A resumed fight goes on appending.
- **A warning on long parenthesised text.** The lint warns when the text the narrator line shows in parentheses (an
  action's `narration`, else its `description`) is longer than 100 characters. It is a warning only, so nothing is
  blocked. The editor shows it, and the character builder skill's checks pick it up. The builder's guidelines say to
  add a short `narration` when a description is long.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-screen`: where the log is written, the narration-only log, and moving an old log on resume.
- `balance-analysis`: a guideline warning on the length of the parenthesised narrator text.

## Impact

- `src/fights/fight.py`:
  - `main()`'s log path (new fights and `--resume`);
  - moving the old log;
  - the narration log writer, and where the turn and round hooks call it (the log controller in
    `src/fights/ui/fight_log.py` if it fits there).
- `src/fights/engine/resolve.py` or `balance.py`: the narrator line without its do-nothing part, and the length
  warning (`balance.lint()`).
- Tests: the log paths (new, resumed, old log moved), the narration log (round grouping, do-nothing turns left out,
  movement kept, resume appending), and the lint warning at 100 and 101 characters.
- Docs: `docs/manual/playing.md` (where a fight's files are), the creator pages that describe `narration` /
  `description`, `docs/dev/fight-screen.md`, `docs/dev/balance.md`, and the `brawl-character` skill's `SKILL.md`.
