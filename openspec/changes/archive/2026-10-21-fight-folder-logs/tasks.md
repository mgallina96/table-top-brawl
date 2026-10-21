## 1. Tests from the specs

- [x] 1.1 Log paths:
  - a new fight writes `<folder>/log.txt` and no `<stamp>.txt`;
  - `--resume` of a folder with only `DIR.txt` moves it to `DIR/log.txt` and appends;
  - with both files, it appends to `DIR/log.txt`, leaves `DIR.txt` alone and notes it;
  - `--no-log` writes neither file.
- [x] 1.2 Narration log, from the scenarios in the fight-screen delta:
  - waiting turns are left out;
  - a turn that moves then waits keeps its movement sentence;
  - a quiet round writes no heading;
  - bleeding or waking narrator lines are kept;
  - a finished fight writes its last round;
  - a resumed fight appends.

  Use `tests/tui.py` waits.
- [x] 1.3 The lint warning: 164 characters without narration warns (naming the field and the length), a short
  `narration` silences it, and exactly 100 doesn't warn. The editor still saves an action that warns.

## 2. Logs

- [x] 2.1 `main()`: `LOG_FILE` in the stamped folder for new fights, and the `--resume` path with the move from
  `DIR.txt` (decision 2).
- [x] 2.2 `R.narration_line(e)` and the skipped-turn equivalent (decision 3).
- [x] 2.3 The per-round writer and its hooks: round change, finish and quit (decision 4).

## 3. Lint

- [x] 3.1 `balance.lint()`: the `NARRATION_MAX` warning (decision 5).
- [x] 3.2 `.claude/skills/brawl-character/SKILL.md`: the guideline.

## 4. Docs and manual

- [x] 4.1 `docs/manual/playing.md`: a fight's folder holds `log.txt` and `narration.txt`, what the narration log is
  for, and the old logs moving on resume. The creators' page that describes `description` / `narration`: the
  100-character guideline. Run `uv run python docs/manual/generate.py` (field references). No screenshot changes.
- [x] 4.2 `docs/dev/fight-screen.md` (logs, the narration writer and the partial-round heading), `docs/dev/balance.md`
  (the warning), and `src/fights/fight.py`'s module docstring and `--logs` help.

## 5. Checks

- [x] 5.1 `uv run pytest -n auto` green; `tests/stress.sh 5` if TUI tests changed.
- [x] 5.2 `uv run ruff format --check .` and `uv run ruff check .` clean; `uv run pyscn analyze src` grade B or better.
