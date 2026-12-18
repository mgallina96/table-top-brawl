## REMOVED Requirements

### Requirement: The bracket and a match run on presenters, as before

**Reason**: It held the Textual `TournamentApp` and `MatchApp`, run on presenters through the adapter, to this
capability's requirements and the tournament shots; the cut-over deletes those apps.

**Migration**: This capability's requirements hold for the tournament in the browser (`web-campaign-tournament`); the
presenters (`Bracket`, `MatchFight`, `TournamentFlow`) stay; the tournament shots are taken from the browser
(`user-docs`).
