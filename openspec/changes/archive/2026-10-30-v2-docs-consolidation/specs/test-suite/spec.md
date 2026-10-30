## MODIFIED Requirements

### Requirement: Scripted dice name their rolls

Tests SHALL script dice by roll name, never by draw order, through `dice.Scripted` (`ScriptedDice` in
`tests/conftest.py`), a `Dice` whose script maps a name of `dice.ROLLS` to a value (one roll: a die's face, or a
damage or heal roll's total, checked against the range of the spec asked), a list (consumed in the order that name
is drawn) or `always(v)` (never used up). A key `"name:who"` SHALL match only rolls about the fighter named `who`, and
SHALL be used before the plain key. A key outside `dice.ROLLS` SHALL be refused when the script is built. A roll the
script doesn't cover SHALL fail the test with `UnscriptedRoll`, naming the roll, the fighter, the spec and the
scripted names, unless the script was given `otherwise=` (a `Dice` the uncovered rolls come from, or a face every
uncovered die shows, clamped to the die). Tie-breaks SHALL come from `ties=`, else be 0.5. The script SHALL record
every roll it served (`asked`: name, who, spec, value) and report whether every scripted value was used
(`exhausted()`). A script with a value or list entry never rolled SHALL fail the test at its end with `LeftoverRolls`
naming them, unless the script was built with `spare=True`; `always()` and `otherwise=` SHALL never count as left over. The order in which `resolve()` draws its dice SHALL NOT be something a test depends on.

#### Scenario: A jab that hits for 3

- **WHEN** A jabs B (every stat 5) with `ScriptedDice({"attack": 6, "defense": 5, "damage": 3})`
- **THEN** the attack total is 12 against 10, the jab hits for 3, and `exhausted()` is true

#### Scenario: A die scripted and never rolled

- **WHEN** a test jabs with `ScriptedDice({"attack": 2, "defense": 9, "damage": 3})` and the jab misses
- **THEN** the test fails at its end with "never rolled: damage 3"

#### Scenario: Two defenders told apart

- **WHEN** B, prone and clinched with A and C (every stat 5), scrambles up with
  `ScriptedDice({"attack": [7, 7], "defense:C": 6, "defense:A": 5})`
- **THEN** B beats A (11 against 10), C keeps B down (11 against 11), and `kept_down_by` is ["C"], whichever
  clincher is contested first

#### Scenario: A die nobody scripted

- **WHEN** a jab with `ScriptedDice({"attack": 6, "defense": 5, "damage": 4})` leaves B at or below 30% of max HP,
  so a nerve d10 is asked
- **THEN** the test fails with `UnscriptedRoll` saying `nerve for B (1d10)` and listing attack, defense, damage

#### Scenario: The rest of the fight on a seed

- **WHEN** a fight screen test sets `app.dice = ScriptedDice({"initiative:A": 9, "initiative:B": 3},
  otherwise=Dice(1))`
- **THEN** A acts first, and every later roll comes from `Dice(1)`

#### Scenario: A typo in a script

- **WHEN** a test builds `ScriptedDice({"atack": 6})`
- **THEN** it fails at once, naming `atack`

#### Scenario: Reordering draws breaks nothing

- **WHEN** a refactor makes `resolve()` roll a hit's nerve d10 before a fall's AGI d10 instead of after, with the
  rules unchanged
- **THEN** every test that scripts those rolls by name still passes
