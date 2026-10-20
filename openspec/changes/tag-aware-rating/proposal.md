## Why

The ladder's reference opponents carry no tags, so every action that asks for a defender tag
(`requires.target_tags` / `target_tags_any`, e.g. the common `hold_creature` needs a small or medium target) is
never usable in rated duels. The editor only lists them as "Not used here"; the rating itself neither measures them
nor says how much of the character's move list it ignored.

## What Changes

- Every rating reports the actions that can never be used against the reference opponents because of tags, and
  their share of the character's own actions (both renderers: `rating.describe()` and the editor's panel).
- An optional tagged ladder: the reference opponents get the tags the character's actions ask for (the first entry
  of each `*_tags_any`, every `target_tags`), never a tag some action excludes (`target_tags_not`), and the rating
  reports that level next to the plain one.
- The plain ladder (untagged opponents) stays the default and its numbers don't change.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `strength-rating`: reports tag-gated actions, and can rate against reference opponents tagged for the character.

## Impact

- `src/fights/engine/rating.py`: `tag_gated(char, pool)`, `wanted_tags(char, pool)`, a `tags` option for `rung()` / `rate()` that tags
  the baseline; `describe()`.
- `src/fights/engine/balance.py`: the tag-picking logic of `scenario()` is reused (moved into a helper both call).
- `editor.py`: `render_rating()` replaces the ad-hoc "Not used here" list with the rating's own report.
- `tests/test_rating.py`, `tests/test_balance.py`, `CLAUDE.md`.
