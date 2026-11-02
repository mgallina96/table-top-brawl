## ADDED Requirements

### Requirement: Shop prices in the panel

Trading with a shopkeeper SHALL show each of the shop's items at its selling price and each of the fighter's items at
the shop's buying price (as haggled, for the visit). With anyone who isn't a shopkeeper, prices SHALL be `value` as
`trade` sets them.

#### Scenario: Price tags

- **WHEN** Aida Grassi trades with Vince (markup 1.5, discount 0.5) and both have painkillers (value 5)
- **THEN** Vince's are listed at 8 and Aida's at 2

### Requirement: Settling on the net exchange

At Enter, the payment SHALL be computed once, on the net exchange: for each object (the same record but for
`count`), the count that ended on the other side; a net from the shopkeeper SHALL cost the fighter that count times
the selling price, a net to the shopkeeper SHALL pay them that count times the buying price, all summed into one
transfer of money. While the panel is open, greying out SHALL use the running net, so an item moved and moved back
costs nothing and never counts against what the fighter can afford.

#### Scenario: Changed her mind

- **WHEN** Aida (12 dollars) moves Vince's painkillers to her side, back to his, and to her side again, then confirms
- **THEN** she paid 8 once and has 4 dollars

#### Scenario: Back and forth is free

- **WHEN** Aida carries 8 dollars, moves Vince's painkillers to her side and back, then a hip flask (price 5) to her
  side
- **THEN** the hip flask isn't greyed out, and at Enter she pays 5
