# 9. Small editor and test polish

Small items noticed along the way, each self-contained.

## Editor

- **Margin box where it means nothing:** the condition rows (`editor.CondRow`) always offer a "margin" input, but
  `min_margin` has no effect in `submission.hold.conditions`, `on_miss_self`, or `self_conditions` of self
  actions. `balance.lint` already warns about it. Better: hide or disable the margin input for those fields.
  Give `Field` a flag like `rolled=False` and have `CondList` / `CondRow` pass it through.
- **New action in a category:** highlighting a category node only sets `new_owner`; New could also preset that
  category (store `new_category` in `on_tree_node_highlighted`, use it in `action_new`).
- **Matchup selects** (`EditorApp.matchup_options`) are built once. If fighters or creatures get renamed, the
  labels go stale. Rebuild them on rename (`char_field_changed` for `name`).
- **The JSON tab for a sheet** hides `actions` and `current_status`. A read-only view of `current_status` (the
  fight state) could help when deciding to reset it.

## Fight screen

- `fight.py` has no free-text object field on purpose (objects come from `common_objects/`). Fine as is; noted
  so nobody adds one by accident.
- The detail panel prints `Requires: {json}`. A readable rendering ("needs: defender prone; actor tagged cop")
  would help; tags and conditions are the common cases.

## Tests

- **The suite takes about 2–3 minutes.** The heavy files are `test_editor.py` (Textual app per test),
  `test_rating.py`, `test_simulation.py` and `test_fight.py`. Options:
  - `pytest-xdist` (`-n auto`), a dev dependency; the tests already use `tmp_path` and monkeypatch, so they
    should parallelize, but check `R.POOL` / `_COMMON` globals are per-process;
  - a `slow` marker for the roster rating and the browsing-every-action editor test.
- **Some editor tests wait on timing** (`until()` in `tests/test_editor.py`, a 0.2 s start-up pause in
  `drive()`): the tree cursor moves after a refresh. If flakes appear, raise the `tries`, don't add sleeps
  elsewhere.
- Line endings: some files are CRLF in the working tree (git autocrlf). Patch scripts must keep the file's own
  newline (read bytes, detect `\r\n`).
