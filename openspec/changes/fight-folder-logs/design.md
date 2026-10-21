## Context

- **Log path.** `src/fights/fight.py` `main()`:
  - for a new fight, `log_path = Path(args.logs) / f"{stamp}.txt"` (line ~3995), beside the fight's folder
    `Path(args.logs) / stamp` (`creature_dir`);
  - on `--resume DIR`, the log goes on in `DIR.txt` (line ~4402).

  `--logs DIR` sets the parent folder and `--no-log` turns the file off; the folder exists either way, since it is the
  fight. `docs/dev/fight-screen.md` describes it ("Every log line is also appended to `data/logs/<date>_<time>.txt`").
- **Narrator lines.** Each played turn's outcome carries `summary` (`R.summary(e)`, the narrator line). It is built from
  sentences:
  - the movement beat ("Lola Corredor moves over near a spiked pit.");
  - the action ("Lola Corredor: do nothing (too spent or stunned to act, and lets the moment pass).");
  - the result and its flags.

  Skipped turns write their own narrator line, "<name> does nothing." or upkeep news (bleeding, a hold's effects,
  waking). The fight screen shows narrator lines in their own colour and writes them to the log as `[<line>]`. `s`
  copies them.
- **"Do nothing"** is the common action `wait` (name "do nothing"). Its description is the "(too spent or stunned to
  act, ...)" text.
- **The parenthesis.** `R.summary` / the action sentence appends ` ({narration or description})` after the action's
  name (`resolve.py` ~5605). Shipped texts (102 measured): median 74 characters, longest 164 (`red_zone_flurry`);
  about a fifth are over 100.
- **Lint.** `balance.lint()` returns errors (which block editor saves) and warnings (guidelines). The editor shows both.
  The builder skill's checks run through it.

## Goals / Non-Goals

**Goals:**

- A fight's files all live in its folder, including old fights once resumed.
- A prose-only, round-grouped log to write scenes from.
- A warning when the narrator's parenthesis is too long.

**Non-Goals:**

- Changing the narrator line itself, or the main log's content.
- Shortening the shipped texts, which stays a warning.
- Moving old logs of fights that are never resumed.

## Decisions

1. **File names: `log.txt` and `narration.txt` in the fight folder.** These are fixed names inside the stamped folder.
   They don't end in `.json` and they aren't `fight.*`, so the roster and the creature-name scan, which look at
   `*.json`, never pick them up. `paths.py` doesn't change, because the folder already comes from it. A module constant
   (`LOG_FILE`, `NARRATION_FILE`) names them once.

2. **Moving an old log on resume.** `main()` with `--resume DIR`:
   - when `DIR.txt` exists and `DIR/log.txt` doesn't, it moves the file with `Path.replace`, and the log then goes on
     there;
   - when both exist, nothing is moved, the log goes on in `DIR/log.txt`, and its first new line notes that the older
     log is at `DIR.txt`.

   It does this before the app starts, so the move happens even when the app later exits on an error.

3. **The narration entry comes from the outcome, not from parsing text.** A helper in `resolve.py`,
   `narration_line(e) -> str | None`, uses the same parts as `summary()`:
   - for an outcome whose action is `wait`, only the movement beat, or None when nobody moved;
   - otherwise, the summary as it is.

   Skipped turns get None when their line is just "does nothing", and their line otherwise. The fight screen collects
   the kept lines per round.

4. **Writing per round.** The log controller keeps `round_lines` (`ui/fight_log.py`'s `LogStrip`, or a small
   `NarrationLog` beside it, whichever keeps the coupling bound). Writes happen:
   - at the round change (`start_round()`), when it writes `Round N`, the paragraph and a blank line for the round
     that just ended, if any line was kept;
   - at `finish()` and on unmount (quit), for the round in progress.

   It appends, so a resume continues the file. The round number comes from the fight's own count (`round_no()`), which
   the state already carries across a resume. A round resumed partway through writes its own heading again on its
   next write. That is acceptable: a narrator reading it sees "Round 3" twice, with the halves in order. The
   alternative, holding a partial round in the state, isn't worth the extra state.

5. **The lint warning.** In `balance.lint()`, for every action linted (common, sheet, creature), the text is
   `a.get("narration") or a.get("description") or ""`. If it is longer than `NARRATION_MAX` (100), the lint warns
   "<id>: the narrator's text (<field>) is <n> characters; keep it to 100 or add a shorter narration". It never
   errors. `--no-log` doesn't touch it.

6. **The builder skill.** `.claude/skills/brawl-character/SKILL.md`: the guideline that a `description` over 100
   characters gets a short `narration`, since the narrator line shows it in parentheses. Its checks come through the
   lint.

## Risks / Trade-offs

- **A partial round on resume** gets its heading twice (decision 4). It's documented in `docs/dev/fight-screen.md`.
- **Tests that look for the old `.txt` path** (`tests/test_fight.py` and `tests/test_tui.py` resume tests) move to the
  new path. That is a spec change, so a call-site or path update in those tests is expected.
- **Many shipped texts warn.** About a fifth of them are over 100. That is intended: it's a guideline, and the editor
  shows it, but nothing blocks.

## Open Questions

None.

## What changed in practice

- **The round is saved for every fight.** Decision 4 counted on the state carrying the round across a resume, but
  only a scenario fight saved it (`scenario_state`). `fight.settings` now has a `round` key for every fight, written
  at each round change (`start_round()` saves the settings for a fight without a scenario too); `load_settings()`
  reads it (1 when missing), and `main()` passes `scenario_state or {"round": round}`, so a resumed fight without a
  scenario goes on with its round and the narration log's headings continue. `scenario_state` stays None without a
  scenario.
- **`narration_line()` drops only the do-nothing part.** For a `wait`, and for a skip whose reason is "does nothing",
  it leaves out the action's sentence and the closing ones (the exhaustion and range lines), and keeps everything
  else: the move, terrain, and flags such as bleeding or a hold. Decision 3 said "only the movement beat" for a wait
  and "the line otherwise" for a skip; this follows the spec's rule that other narrator content stays, and a skip
  with news reads "B keeps bleeding." rather than "B does nothing. B keeps bleeding.". Skips for being down, out cold
  or compelled keep their whole line.
- **Where the writer lives.** `NarrationLog` in `src/fights/ui/fight_log.py`, held by `LogStrip` (`log_strip.narration`),
  so `FightApp`'s coupling doesn't grow. A wave's message goes in through `LogStrip.log_news()`, and
  `finish_scenario()` writes the round as `finish()` does.
- **`--resume` with `--no-log`** moves no old log: the move only happens when the log is written.
- **The old-log note** is written by `open_log()` whenever `<folder>.txt` still exists beside the folder, so each
  resume notes it once.
