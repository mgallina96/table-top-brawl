## REMOVED Requirements

### Requirement: The party picker, the campaign screen and a step run on presenters, as before

**Reason**: It held the Textual party picker, `CampaignApp` and `StepApp`, run on presenters through the adapter, to
this capability's requirements and the campaign shots; the cut-over deletes those apps.

**Migration**: This capability's requirements hold for the campaign in the browser (`web-campaign-tournament`); the
presenters (`Party`, `Campaign`, `StepFight`, `CampaignFlow`) stay; the campaign shots are taken from the browser
(`user-docs`).
