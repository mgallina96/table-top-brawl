## ADDED Requirements

### Requirement: Talking to an NPC

In peace, an NPC with a `dialogue` SHALL be talked to like a preset with a greeting (up, at striking or clinch
distance), and the talk SHALL open its dialogue instead of a greeting. An NPC without a dialogue SHALL not be offered
to talk. Each choice taken SHALL write one `talk` entry.

#### Scenario: Two choices, two entries

- **WHEN** Aida Grassi talks to Vince, takes "Seen anything odd?" (it goes to a node), then "Thanks." (it ends)
- **THEN** the chronicle has two `talk` entries, one per choice
