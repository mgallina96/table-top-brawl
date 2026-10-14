# 4. AI personalities

## Why

Every AI fighter currently plays the same way. Sheets already carry `style` (brawler, grappler, dodger,
trickster, tank), which the engine ignores. Making the AI read it would make AI-played characters feel like
themselves.

## Approach

1. In `ai.py`, add `STYLE_WEIGHTS = {style: {knob: factor}}` with knobs that scale parts of `value()`:

   | knob | scales | e.g. |
   |---|---|---|
   | `damage` | the damage part | brawler 1.2 |
   | `grapple` | holds, pins, set_range clinch | grappler 1.5 |
   | `debuff` | conditions inflicted | trickster 1.4 |
   | `defense` | guard/brace, backing off, own conditions avoided | dodger/tank 1.5 |
   | `risk` | on_miss_self and self_damage penalties | brawler 0.7, dodger 1.5 |
   | `stamina` | `STAMINA_WEIGHT` | tank 0.7 |

2. `value()` takes a `style` (or reads it from the actor's sheet) and multiplies the matching parts. The `why`
   labels let you tag each part with its knob.
3. Optional sheet field `ai_style` overriding `style` (validate it, and add it to the editor forms like `side`).
4. Show the style in the suggestion's explanation ("as a grappler").

## Pitfalls

- Ratings must stay comparable. Either rate everyone with the neutral style (simplest: `rating.duel` passes
  `style=None`), or accept that the style is part of the character's strength and say so in the rating panel.
  Decide explicitly.
- Keep the factors mild (0.7–1.5), or a "grappler" will try to clinch from across the room. Legality still
  filters impossible moves, but not silly ones.

## Tests

- Same position, grappler vs brawler: the grappler's top move is a grapple, the brawler's a strike.
- Neutral style gives exactly today's `value()` (so the ratings don't move if rating uses neutral).
