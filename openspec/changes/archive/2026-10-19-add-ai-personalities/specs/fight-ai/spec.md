## ADDED Requirements

### Requirement: Fighting style shapes the AI's move scores

The AI SHALL scale the parts of a move's score by the actor's fighting style: damage, grappling (holds, pins,
clinching), debuffs (conditions inflicted, compulsions), defense (stances, backing off, conditions avoided on self),
risk (penalties for missing and self-damage) and stamina cost. The factors SHALL stay within 0.7 to 1.5. A part with no
style factor SHALL count as it does today.

#### Scenario: Grappler and brawler in the same position

- **WHEN** a grappler and a brawler with the same stats stand in a clinch with the same opponent, with both a strike and
  a grapple legal
- **THEN** the grappler's top-scored move is a grapple and the brawler's is a strike

#### Scenario: A careful dodger

- **WHEN** a dodger compares a wild swing (a condition on the attacker on a miss) with a safer strike of similar damage
- **THEN** the safer strike scores higher for the dodger than for a brawler

### Requirement: Where the style comes from

The AI SHALL read the style from the sheet's optional `ai_style`, else from its `style`; a sheet with neither, or with a
value that isn't one of the styles (brawler, grappler, dodger, trickster, tank), SHALL play neutral. Neutral SHALL give
exactly the scores the AI gives without styles.

#### Scenario: Override

- **WHEN** a sheet has `style: tank` and `ai_style: trickster`
- **THEN** the AI plays it as a trickster

#### Scenario: Neutral is unchanged

- **WHEN** a sheet has no style
- **THEN** every move's score equals the score without the style feature

### Requirement: Suggestions keep their judgement neutral

The suggestion's lookahead SHALL judge played-out outcomes without the style, and SHALL add to each played-out move the
difference its style makes to the heuristic score, so the style still shows in the ranking.

#### Scenario: Style survives the lookahead

- **WHEN** a grappler's suggestion plays out a grapple and a strike whose outcomes are judged equal
- **THEN** the grapple ranks first

### Requirement: Suggestions name the style

The explanation of a suggestion SHALL say which style the actor played as, when it isn't neutral.

#### Scenario: Explained

- **WHEN** a grappler asks for a suggestion
- **THEN** the explanation line says "as a grappler"

### Requirement: Ratings ignore style

The strength rating's duels SHALL score moves with the neutral style, so a sheet's rating doesn't depend on its style.

#### Scenario: Same rating

- **WHEN** the same sheet is rated with `style: grappler` and with no style
- **THEN** both ratings are identical

### Requirement: The style override is validated and editable

`ai_style` SHALL be optional; when present it SHALL be one of the styles, else loading and the editor's lint SHALL
reject the sheet. The editor's sheet form SHALL offer it.

#### Scenario: Bad value

- **WHEN** a sheet has `ai_style: ninja`
- **THEN** loading it fails with a message saying `ai_style` must be one of the styles
