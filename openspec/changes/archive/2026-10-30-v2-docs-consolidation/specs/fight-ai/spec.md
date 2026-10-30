## MODIFIED Requirements

### Requirement: The heuristic and the evaluation share one scale

The system SHALL value each event a move is expected to cause as the change it makes to the `trouble()` of whoever it
happens to (HP, the `HARM` of conditions, 6 for a pin, 8 for a hold, `STAMINA_WEIGHT` per stamina point, half a held
weapon's worth), added for an enemy and subtracted for the actor and allies, except for a closed list of strategy
overrides that replace it: a submission hit's share of the payoff (8 for the lock, plus 10 when it can choke them
out), a compulsion's worth (the compel step's gain times the expected obeyed turns, `TURNED` per turn for a named
character), a pick-up's full `weapon_worth()`, getting up (8), catching breath when low (5, else 0.3), off balance in
reach (−1), the range intents (into a clinch 0.5, out of their grip, backing off −2, going to help 2) and fleeing (6
for one who wants out, −20 otherwise). The lethality parts, "can finish them" (6 times the chance the damage reaches
the goal HP), focus, rescue, ally readiness, the `LATER` parts and the style knobs SHALL be added as before.

#### Scenario: A condition is worth its trouble

- **WHEN** a move is expected to leave an enemy `dazed` with chance 0.28
- **THEN** its `dazed` part is 0.28 × 2.5 = 0.7, and adding `dazed` to that enemy raises their `trouble()` by 2.5

#### Scenario: Every default event matches trouble

- **WHEN** each event type without an override is applied to a `make_char` scene
- **THEN** its worth equals the change of `trouble()` it causes

#### Scenario: Finishing is a chance

- **WHEN** an enemy has 3 HP and a strike (STR against AGI between baselines: 45% to hit, 15% to crit) does `1d8`, `+2`
  on a crit, lethality `down`
- **THEN** "can finish them" is 6 × the chance the damage of the class it lands in reaches 3: 0.30 × 6/8 for a hit (rolls
  of 3 or more) plus 0.15 × 1 for a crit (every roll is enough)
