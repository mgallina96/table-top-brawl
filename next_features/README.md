# Next features

Notes for future sessions: what could come next, why, and how to go about it. One file per feature. Each one
covers the current state (with file and function names), a proposed approach, the pitfalls, and the tests to
write. Read the project's `CLAUDE.md` first; these notes assume it.

When a feature is done, delete its file (or move what's still useful into `CLAUDE.md`) and update this list.

## Suggested order

| # | Feature | Size | Depends on |
|---|---|---|---|
| 1 | [Save per-fight settings](01_persist_fight_settings.md): sides, lethality, auto | small | none |
| 2 | [AI plays a fighter on its own](02_ai_autoplay.md) (auto turns) | medium | 1 helps |
| 3 | [Smarter AI choices](03_ai_smarter_choices.md): objects, compel targets, a short simulation | medium | none |
| 4 | [AI personalities](04_ai_personalities.md) from the sheet's `style` | small–medium | 3 helps |
| 5 | [Tag negation](05_tag_negation.md): `self_tags_not` / `target_tags_not` | small | none |
| 6 | [Create and delete fighters/creatures in the editor](06_editor_create_delete.md) | medium | none |
| 7 | [Better strength ratings](07_rating_improvements.md): packs, scene tags, a fairer ladder | medium–large | 3 |
| 8 | [Balance review of the data](08_balance_review.md): fear, tier mismatches | design work | none |
| 9 | [Small editor and test polish](09_polish.md) | small | none |
| 10 | [One schema for the data](10_schema_validation.md) (pydantic) | medium | none |
| 11 | [Property-based fight tests](11_property_tests.md) (hypothesis) | medium | none |
| 12 | [Linting and formatting](12_lint_and_format.md) (ruff) | small | none |
| 13 | [Faster simulations](13_faster_simulations.md): profile, then parallel duels | medium | none |

## Where things live (quick map)

- `resolve.py`: the engine. Legality is `why_not()`, one action is `resolve()`, then `cleanup()`.
- `ai.py`: the AI (sides, lethality, `value()`, `suggest()`, `choose()`). Used by `rating.py` and `fight.py`.
- `rating.py`: strength rating through duels against a ladder of every-stat-N baselines.
- `balance.py`: lint (errors block editor saves; warnings are builder guidelines) and per-action figures.
- `fight.py`: the Textual fight screen (`FightApp`). `i` gives an AI suggestion, `g` opens the sides screen.
- `editor.py`: the Textual editor for actions, fighters and creatures (`EditorApp`).
- `.claude/skills/brawl-character/`: the character builder skill. Its `references/common_actions/` must mirror
  `common_actions/` (the editor's save does it; `tests/test_data.py` checks).

## House rules every feature must keep

- Third-party packages are fine when they make things better (add them with `uv add`). Keep the engine and the AI
  (`resolve.py`, `ai.py`, `rating.py`, `balance.py`) free of Textual and of anything UI: Textual is only for
  `fight.py` / `editor.py`.
- Tests never write to `fighters/*.json`, `common_*` or `objects.json`; use `tmp_path` copies and
  `make_char` (`tests/conftest.py`).
- The narrator `summary` has no digits and no "turn" (the simulation test checks it).
- Run `uv run pytest` (about 2–3 minutes). If you touch `ai.value()`, rerun
  `python rating.py fighters/*.json --creature wolf --level 5 -n 30` and check the frail sheets stay below the
  elite ones (see `tests/test_rating.py`).
