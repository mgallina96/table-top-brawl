## Why

Everything a fighter does today is an action they choose on their turn, or a condition someone gave them. Nothing
reacts by itself to what happens around them. The ghouls are a pack, and the user wants them to behave like one:
when an alpha falls near them they lose heart (a malus to attack), and when someone who isn't a ghoul is killed near
them they are seized by bloodlust (a stronger `bolstered`). That needs a new mechanic: **traits**, passive features
on a sheet or a creature that listen to the fight's events and give their bearer a condition when one matches.

## What Changes

- **Traits on sheets and creatures**: an optional list `traits`, each `{id, name, description, on, who, within, gives,
  text?}`:
  - `on`: `died` (a fighter dies) or `down` (a fighter goes down without dying: passes out, or yields);
  - `who`: a filter on the fighter it happened to: `side` (`ally`, `foe`, `any`; default `any`), `tags` (has any of),
    `not_tags` (has none of), `creature_type`, and `self` never counts;
  - `within`: cells from the bearer to where it happened (default 5);
  - `gives`: `{cond, turns?}`, a condition on the bearer (through `apply()`, so immunities and gear hold);
  - `text`: optional words for the narrator.
- **When they fire**: at the end of every turn (played or skipped), for every `Died` and `Down` of that turn, every
  bearer alive and able to act, in join order. A trait fires once per subject per turn; giving a condition the bearer
  has refreshes its timer (no stacking). A trait never draws a die, so fights without traits play exactly as before.
- **Two new conditions**: `bloodlust` (attack +3, defense +1, 3 turns: a stronger `bolstered`) and `demoralized`
  (attack -2, 3 turns).
- **Events and words**: a `TraitFired` event (bearer, trait, subject), told as a beat ("Ghoul 2 howls, mad with
  bloodlust", or the trait's `text`), with the condition's own beat.
- **Seen and edited**: the fight's fighter details list a fighter's traits (name and description); the editor's sheet
  and creature forms edit them; the skill can give a sheet traits.
- **Data**: every ghoul gets the tag `ghoul`; `ghoul_alpha` and `ghoul_omega` also `pack_leader`; every ghoul gets
  two traits: `leader_falls` (`on: died`, `who: {tags: [pack_leader], side: ally}`, `gives: demoralized`) and
  `bloodlust` (`on: died`, `who: {not_tags: [ghoul]}`, `gives: bloodlust`).

## Capabilities

### New Capabilities
- `traits`: passive features that react to the fight's events.

### Modified Capabilities
(none: the conditions table and the sheet's fields are extended by the new capability's requirements)

## Impact

- Engine: `schema.py` (the trait model on sheets and creature templates), `vocab.py` (the two conditions, their
  `BEAT_COND`), `ai.py` (`HARM` for them), `resolve.py` (the end-of-turn pass in `_resolve()` and `upkeep_scene()`),
  `events.py` (`TraitFired`), `narration.py`, `balance.py` (the lint: a trait's condition must exist).
- Present / web: the fighter details in the fight; the editor's sheet and creature forms.
- Data: `data/settings/base/common/creatures/monsters.json` (tags and traits on the four ghouls).
- Skill: `.claude/skills/brawl-character/` (the sheet's `traits`, its reference).
- Docs: the manual (the generated field and event references, the conditions list, the creatures and sheets pages),
  `docs/dev/engine.md`.
