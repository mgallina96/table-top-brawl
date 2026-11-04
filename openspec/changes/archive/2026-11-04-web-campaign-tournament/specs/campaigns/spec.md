## ADDED Requirements

### Requirement: The party picker, the campaign screen and a step run on presenters, as before

The party picker, the campaign screen and a campaign's step SHALL run on presenters (`Party`, `Campaign`,
`StepFight`) through the Textual adapter, with every key, message, sub-title, file written and result of the campaign
and fight-screen requirements unchanged: the party picker's `space`, `minus`, Enter, Esc and its panel keys `f` and
`p`; the campaign screen's Enter (the slot screen for the living party), `a`, its panel keys `s`, `p` and `n`, ctrl+q
and `?`; a step's outcome recorded at once, a stalled party's loss, `K` refused, undo refused once recorded, Enter
back to the campaign, and control saved at once with the party's sides locked. `PartyApp`, `CampaignApp` and
`StepApp` SHALL keep their constructors, `run()`, `ready` and the attributes other modules and the tests read, and
`StepApp` SHALL stay the base the world's place and peaceful place build on. The manual's `campaign-screen`
screenshot, shot again, SHALL be the same as before the change, its generated ids aside.

#### Scenario: The party must be full

- **WHEN** Fixture Night's party picker (party size 2) is in the harness, Aida Grassi is added with `space` and Enter
  is pressed
- **THEN** the message line says "pick 1 more for the party (space adds the highlighted one)" and the picker is still
  shown

#### Scenario: A sheet once, a creature twice

- **WHEN** on that picker Aida Grassi is added twice
- **THEN** the message line says "Aida Grassi is in the party already" and the party reads "1 of 2"; adding Wolf twice
  instead gives the party Wolf and Wolf 2

#### Scenario: Back from a step, as before

- **WHEN** Fixture Night's first step (Dogs in the Alley) is won in the harness and Enter is pressed after its outcome
- **THEN** the campaign screen shows "1. Dogs in the Alley  won" in the story with its `win_text`, Zoie Ross in the
  party, and "Next: Wolves in the Park"

#### Scenario: The campaign's picture

- **WHEN** `docs/manual/screenshots.py --only campaign-screen` runs after the change
- **THEN** the SVG equals the committed one once its generated ids are normalised
