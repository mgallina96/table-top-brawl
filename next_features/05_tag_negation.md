# 5. Tag negation (`self_tags_not` / `target_tags_not`)

## Why

Tags can be required (all of them, or any group), but not excluded: "poison doesn't work on the undead",
"won't hit a child". Conditions already have `self_not` / `target_not`; tags should match.

## Current state

- `resolve.tags_problem(req, c, who, prefix)` checks `<prefix>_tags` (all) and `<prefix>_tags_any`
  (OR of AND groups); `why_not_free` calls it for `self` and `target`.
- Requires keys and their shapes are declared once in `schema.Requires` (tag shapes also in
  `schema.LooseRequires`, the load-time check); `REQUIRES_FIELDS` comes from it. Other lists that must follow:
  - the builder's `REQ_KEYS` (`.claude/skills/brawl-character/scripts/build_character.py`),
  - the editor's action form (`editor.SECTIONS`, Requirements); `test_form_covers_every_field` checks it.

## Approach

1. **Engine:** in `tags_problem`, `<prefix>_tags_not` (a list) fails if the character has any of them:
   "defender is tagged undead".
2. **Schema:** add `self_tags_not` / `target_tags_not` (type `Tags`) to `schema.Requires` and `LooseRequires`; then
   the builder's `REQ_KEYS` and tag check.
3. **Editor:** two `csv` fields after `target_tags_any`.
4. **Balance scenario** (`balance.scenario`): make sure the scenario doesn't give the excluded tags. It only adds
   tags, so this is fine as long as it never adds an excluded one.
5. **Lint:** an excluded tag nobody has is pointless; warn like the "no fighter or creature is tagged" warning
   (`known_tags` in `balance.lint`).
6. **Docs:** the skill's `references/action_schema.md` (requires keys), `CLAUDE.md` (action schema list), README.

## Tests (`tests/test_tags.py`)

- Allowed when the tag is absent, blocked when present; the message names the tag.
- Malformed (a string instead of a list) is rejected at load.
- Combined with `target_tags_any`.
