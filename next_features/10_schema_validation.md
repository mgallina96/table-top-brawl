# 10. One schema for actions, sheets, objects and creatures (pydantic)

## Current state

Data validation is written by hand, and the list of allowed fields lives in several places that must agree:

- `resolve.py`: `load()` (sheet shape), `check_action_conditions()` (condition entries, `narration`, tag
  requirements), `check_creature()`, `check_object()`, `tags_error()`, `side_error()`.
- `balance.py`: `ACTION_FIELDS`, `REQUIRES_FIELDS`, `SUBMISSION_FIELDS`, `HOLD_FIELDS`, `PASS_OUT_FIELDS`,
  `INTERRUPT_FIELDS`, `COMPEL_FIELDS`, and `engine_errors()` (id format, unknown keys, target, ranges...).
- `tests/test_data.py`: the same sets again as `KNOWN_*`, plus per-field asserts.
- `tests/test_balance.py` checks the two copies of the sets are equal; `tests/test_editor.py`
  (`test_form_covers_every_field`) checks the editor's `FIELDS` cover them.

Adding a field means touching all of these. Error messages differ between the engine, the lint and the tests.

## Approach

Add `pydantic` (v2) as a runtime dependency and a new module, e.g. `schema.py`, with models for `Action` (and
its nested `Requires`, `Submission`, `Hold`, `PassOut`, `Interrupt`, `Compel`, `Resist`, condition entries),
`Object`, `CreatureTemplate`, `Sheet` and `Status`.

- `model_config = ConfigDict(extra="forbid")` replaces the unknown-key checks.
- Literals / enums for `target`, `range`, `category`, stats, `CREATURE_TYPES`, `LETHALITY`; validators for the
  rules that cross fields (stat specs like `"STR|AGI"`, dice strings, `target_has_any` AND groups, a creature
  action's `self_type`).
- **Validate only, keep dicts.** The engine works on plain dicts everywhere (`resolve()` mutates
  `current_status`, the editor keeps raw JSON with its formatting). Use the models at load time
  (`model_validate(d)` and discard the result, or `TypeAdapter`), not as the engine's data structures. A full
  move to model objects is a much bigger change and not needed.
- Derive the field sets from the models (`Action.model_fields`, recursively) so `balance.ACTION_FIELDS` and
  friends become computed, and `tests/test_data.py` imports them instead of keeping its own copy. The editor's
  `test_form_covers_every_field` then follows automatically.
- Turn pydantic's `ValidationError` into the existing one-line messages (`"<file>: <id>: <loc>: <msg>"`), since
  the CLI, the editor's lint panel and `SystemExit` on load all show a single string.
- Optional: `Action.model_json_schema()` written to a `schema/` file gives editor-agnostic autocompletion
  (VS Code / Obsidian JSON plugins) for hand-edited sheets.

## Pitfalls

- `source` is injected by `R.common_actions()`; allow it (or strip it before validating).
- `submission: true` is shorthand for `{lock_at: 2}`; the model must accept `bool | Submission`.
- `conditions` in a status are `name -> turns | null`, but `bleeding` is a list of timers.
- Status keys added later (`submission_hold`, `submission_by`, `compelled`, ...) are optional; real sheets miss
  them. Keep them optional with defaults of `None` and don't write defaults back into sheets.
- Errors vs warnings: only what `engine_errors()` / `lint_sheet()` / `lint_creature()` call errors belongs in
  the models. The builder's guidelines (tier budget, cost > 6, ...) stay as warnings in `balance.py`.
- The skill's `scripts/build_character.py` has its own checks; decide whether it imports `schema.py` or keeps
  its own (it lives outside the repo, in the skill folder).

## Tests

- Every shipped action, object, creature and sheet validates (replaces most of `tests/test_data.py`).
- For each current error message in `engine_errors()` / `check_*`, a bad example still fails, with a readable
  message.
- `test_shipped_data_lints_clean_in_its_scope` and the editor tests keep passing unchanged.
