## REMOVED Requirements

### Requirement: The world's screens run on presenters, as before

**Reason**: It held the Textual `WorldApp`, `DMApp`, `PlaceApp`, `PeaceApp` and their screens, run on presenters
through the adapter, to this capability's requirements and the world shots; the cut-over deletes those apps.

**Migration**: This capability's requirements and those of `peace-mode`, `trade`, `dialogue`, `save-games`,
`dm-tools`, `world-rest`, `world-roads` and `world-encounters` hold for the world in the browser (`web-world`); the
world's presenters and `play()`'s loop (`next_screen()`) stay; the world shots are taken from the browser
(`user-docs`).
