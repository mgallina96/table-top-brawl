# traits Specification

## Purpose
TBD - created by archiving change passive-traits. Update Purpose after archive.
## Requirements
### Requirement: Traits on sheets and creatures

A sheet and a creature template SHALL accept an optional `traits` list of `{id, name, description, on, who, within,
gives, text}`: `on` one of `died`, `down`; `who` an optional filter `{side, tags, not_tags, creature_type}` with
`side` one of `ally`, `foe`, `any` (default `any`); `within` an integer from 1 to 30 (default 5); `gives`
`{cond, turns}` with `cond` a known condition and `turns` optional (absent: the condition's own duration); `text`
optional. A trait with an unknown `on`, an unknown condition or an unknown key SHALL be rejected, naming it. Ids SHALL
be unique within one fighter's traits.

#### Scenario: A valid trait

- **WHEN** a creature has `"traits": [{"id": "bloodlust", "name": "bloodlust", "description": "...", "on": "died",
  "who": {"not_tags": ["ghoul"]}, "gives": {"cond": "bloodlust"}}]`
- **THEN** it validates, with `within` 5 and `side` any

#### Scenario: An unknown condition

- **WHEN** a trait gives `{"cond": "frenzied"}`
- **THEN** it is rejected, naming the condition

#### Scenario: An unknown trigger

- **WHEN** a trait has `"on": "hurt"`
- **THEN** it is rejected, naming the accepted triggers

### Requirement: Traits fire on deaths and downs nearby

At the end of every turn, played or skipped, the rules SHALL go through that turn's `Died` and `Down` events (a
fighter who went down and died in one turn counting as `died` only) and, for each bearer alive and able to act, in
join order, for each of their traits in order, SHALL fire the trait when its `on` matches, the subject is not the
bearer, the subject matches `who` (side judged from the bearer's side with the fight's overrides, tags and creature
type from the subject's sheet), and the subject's place (their cell, or `died_at` for the dead) is within `within`
cells of the bearer. A firing SHALL give the bearer `gives` through `apply()` and emit `TraitFired(who, trait,
subject)` and the `ConditionApplied` (cause `trait`). A trait SHALL fire at most once per subject per turn. A
condition the bearer already has SHALL have its timer set to the new one's, not stacked. Traits SHALL roll no dice of
their own.

#### Scenario: The alpha falls

- **WHEN** a ghoul with the `leader_falls` trait stands 3 cells from an allied `ghoul_alpha` that is killed
- **THEN** the ghoul gets `demoralized` for 3 turns and a `TraitFired` names the ghoul, the trait and the alpha

#### Scenario: Too far

- **WHEN** the same alpha is killed 7 cells from the ghoul
- **THEN** the ghoul gets nothing

#### Scenario: A foe's leader doesn't count

- **WHEN** a `pack_leader` on the other side is killed next to the ghoul
- **THEN** `leader_falls` (`side: ally`) does not fire

#### Scenario: Bloodlust

- **WHEN** a human is killed 2 cells from a ghoul with the `bloodlust` trait
- **THEN** the ghoul gets `bloodlust`, attack +3 and defense +1, for 3 turns

#### Scenario: Not for a ghoul's death

- **WHEN** a ghoul is killed next to another ghoul with the `bloodlust` trait
- **THEN** `bloodlust` does not fire

#### Scenario: Refreshed, not stacked

- **WHEN** a ghoul with 1 turn of `bloodlust` left sees a second human killed nearby
- **THEN** its `bloodlust` has 3 turns left and gives +3 attack, not +6

#### Scenario: A down

- **WHEN** a trait with `"on": "down"` and a fighter nearby passes out without dying
- **THEN** it fires; and when a fighter goes down and dies in the same turn, a `down` trait does not fire for them

#### Scenario: Out cold doesn't react

- **WHEN** an unconscious ghoul is next to a human who is killed
- **THEN** its `bloodlust` trait does not fire

#### Scenario: Nothing changes without traits

- **WHEN** a seeded fight whose fighters have no traits is played
- **THEN** it draws the same dice and reaches the same states as before this change

### Requirement: The new conditions

The conditions table SHALL have `bloodlust` (attack +3, defense +1, 3 turns) and `demoralized` (attack -2, defense
0, 3 turns), each with its beat words and its price to the AI (`bloodlust` a gain, `demoralized` a loss).

#### Scenario: Demoralized attacks worse

- **WHEN** a demoralized fighter attacks
- **THEN** the attack roll carries -2 from `demoralized`

### Requirement: Traits in words and on screen

The narrator SHALL tell a `TraitFired` as a beat on the bearer: the trait's `text` when it has one, else the
condition's beat words, with the subject named ("Ghoul 2 loses heart as the Ghoul Alpha falls"); no digits, no
"turn". The fight's fighter details SHALL list a fighter's traits by name and description. The editor's sheet and
creature forms SHALL show, edit and save `traits`, and a record saved without touching them SHALL keep them as they
were.

#### Scenario: A beat

- **WHEN** a ghoul's `leader_falls` fires on the alpha's death
- **THEN** the log has a line naming the ghoul and the alpha, with no digits

#### Scenario: Shown

- **WHEN** the fighter details of a ghoul are open in the fight
- **THEN** they list "leader falls" and "bloodlust" with their descriptions

#### Scenario: Kept by the editor

- **WHEN** a creature with traits is opened in the editor, its name changed and saved
- **THEN** the saved record has the same traits

