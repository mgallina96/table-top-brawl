## 1. Shared tag picking

- [ ] 1.1 Move the tag-picking part of `balance.scenario()` into a helper (`balance.asked_tags(req, who)`) and use it
  there; `test_scenarios_make_every_shipped_action_legal` still passes
- [ ] 1.2 Add `rating.tag_gated(char, pool)`: own actions whose defender-tag requirements an untagged baseline can't
  meet
- [ ] 1.3 Add `rating.wanted_tags(char, pool)`: the defender tags asked for, minus every `target_tags_not` entry

## 2. Rating

- [ ] 2.1 Save the current roster ratings as before-numbers
- [ ] 2.2 `rate()` always returns `gated: [ids]` and `gated_share`
- [ ] 2.3 `rung()` / `rate()` take `opponent_tags`; `rate(..., match_tags=True)` adds `tagged_level` with the same seeds
- [ ] 2.4 `describe()` prints the gated list and share, and the tagged level when present; CLI `--match-tags`

## 3. Editor

- [ ] 3.1 `render_rating()` shows the rating's `gated` report instead of its own "Not used here" list
- [ ] 3.2 A tagged level in the panel when `match_tags` is on (cache key includes it)

## 4. Tests

- [ ] 4.1 A synthetic character with a `target_tags: ["female"]` own action: listed as gated, share = 1/own actions
- [ ] 4.2 With `match_tags`, that action shows up in the breakdown's used actions
- [ ] 4.3 An action asking for `small` and another excluding it: the baseline doesn't get `small`
- [ ] 4.4 Ratings without the option identical to 2.1; `test_rating.py` still passes

## 5. Docs

- [ ] 5.1 `CLAUDE.md` strength rating section: gated report, tagged ladder, shared helper
