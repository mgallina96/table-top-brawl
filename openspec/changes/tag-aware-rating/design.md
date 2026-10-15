## Context

Characters carry `tags`; actions ask for them with `requires.self_tags` / `target_tags` (all), `*_tags_any` (one
entry, an entry may be an AND group) and `*_tags_not` (none). `balance.fighter()` keeps a sheet's tags (since
2026-10-15), so the rated character's own tags already count in duels; `balance.baseline(N)` has none, so
defender-tag actions never fire. `balance.scenario()` already solves the same problem for one action: it adds the
tags `self_tags` / `target_tags` and the first `*_tags_any` entry ask for, and removes excluded ones. The editor's
`render_rating()` has its own "Not used here" list (only `target_tags` / `target_tags_any` of own actions).

## Goals / Non-Goals

**Goals:**

- Always say which actions the ladder can't exercise because of tags, and what share of the own actions that is.
- Optionally measure the character against opponents that have those tags.

**Non-Goals:**

- Changing the default ladder or `ai.value()`.
- Covering scene tags (`env_tag`): that is the separate `rate-with-scene-tags` change.

## Decisions

- **Report first, tagged ladder as an option.** The report is cheap (no duels) and always useful; the tagged ladder
  doubles the cost, so it is opt-in (`--match-tags` on the CLI, a toggle or second line in the editor).
- **Which tags the opponent gets:** the union over the character's actions (own and common) of `target_tags` and
  the first entry of `target_tags_any`, minus any tag in some action's `target_tags_not`. One reference opponent per
  rung, tagged once, so every gated action becomes usable at least for the first `*_any` choice. Alternative: one
  ladder per action's tag set — exact but far too slow.
- **Share the picking with `balance.scenario()`** through one helper, so the action figures and the rating agree on
  what "the tags an action asks for" means.
- **Gated = never usable against the plain opponents:** an action whose target-tag requirements the untagged
  baseline can't meet. Self-tag requirements are about the character itself and are not counted.
- **Same seeds** for the plain and tagged ladders, so the difference comes from the tags.

## Risks / Trade-offs

- [Tags also unlock the opponent's common actions against the character, e.g. tag-gated grapples] → that is what a
  tagged opponent would do; the report says which tags were given.
- [Conflicting needs: one action wants `small`, another excludes it] → exclusions win; the action left out is still
  listed as gated.

## Open Questions

- Should the tagged ladder also give the opponent tags the character's actions exclude only for the attacker side
  (`self_tags_not`)? Probably not: those are about the character.
