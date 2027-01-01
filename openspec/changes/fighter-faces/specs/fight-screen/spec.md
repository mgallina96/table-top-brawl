## MODIFIED Requirements

### Requirement: The fighters' bar

The fighters' bar SHALL show a card per fighter, 10 columns wide, and wider by their face for one who has it (fighter-faces), which
is at the card's left: the map label in the side's colour, "AI" for an
AI-played fighter, two thin bars (HP over stamina, the HP bar's colour by thirds) and a row of icons, one for each thing
that affects them (each condition, wounds, a submission hold, a compulsion, what they hold). An icon whose thing counts
more than one (the instances of bleeding, burning and poison, wounds) SHALL carry the count. At most three icons SHALL
show, then "+N" for the rest. The actor's and the target's cards SHALL each have their own background and a line on top;
the down SHALL be dimmed, the dead dimmed with their label struck through and one icon. The bar SHALL show no distances.

Hovering a card SHALL show a tooltip with the full name, HP and stamina as numbers, the creature type (not humanoid),
the side, the level, "fixed", every condition in full (timers, the instances of bleeding, burning and poison), wounds, a
hold's progress, a compulsion's order, what they hold, carry and wear, and their traits. A click on an opponent's card
SHALL make them the target. The replay viewer SHALL draw the same bar.

#### Scenario: A card with a face

- **WHEN** Aida Grassi's portrait has a face and Zoie Ross has no portrait
- **THEN** Aida's card has the face left of her label and bars, Zoie's is 10 columns wide as before, and the bar is 5 rows tall
