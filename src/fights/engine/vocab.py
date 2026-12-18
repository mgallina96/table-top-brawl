"""The data vocabulary shared by the engine (resolve.py) and the data schema (schema.py).

stats, ranges, creature types, conditions, categories. A leaf module: it imports nothing from the project, so schema.py
can use it without importing resolve.py (which is __main__ when run with python -m fights.engine.resolve).

If you add a condition, update CONDITIONS here (and SPEED, if it changes speed) and BEAT_COND in resolve.py (and
possibly STANCES) together. The tables STACKING (the damage-over-time kinds), CANCELS (the pairs that undo each
other), SPREAD_DC and SLIPPERY (what `wet` does) are the elemental conditions' rules (docs/dev/engine.md).
"""

STATS = ("STR", "AGI", "END", "TEC", "WIT", "NRV")
DARK = "dark"  # the scene tag of a world's fight that starts at night (no rule reads it but `requires.env_tag`)
SCENE_TAGS = ("wall", "blinding", DARK)  # the scene tags the program and the shipped content know
STAT_MIN, STAT_MAX = 0, 20  # the generator stays within 1-10; above 10 is custom on purpose
RANGES = ("apart", "striking", "clinch")
NERVE_DC = 8  # the default DC of a nerve check: the yield check, a compulsion's resist
CREATURE_TYPES = ("humanoid", "beast", "construct")  # a sheet without creature_type is humanoid
GORE_MATERIALS = ("blood", "ichor", "oil", "bone", "ash")  # what a fighter is made of (gore-effects), drawn only
# the damage types, with the narrator's word for each: a new type is an entry here (its `resist_` condition comes free)
DAMAGE_WORDS = {
    "blunt": "blow",
    "slashing": "cut",
    "piercing": "puncture",
    "fire": "fire",
    "poison": "poison",
    "bleed": "bleeding",
    "acid": "acid",
}
DAMAGE_TYPES = tuple(DAMAGE_WORDS)
PHYSICAL_DAMAGE = ("blunt", "slashing", "piercing")  # what soft ground takes the sting out of
# fighter-soil: the look each damage type leaves on a fighter (the browser draws it); a new damage type adds its look
SOIL_LOOKS = {
    "blunt": "blood",
    "slashing": "blood",
    "piercing": "blood",
    "bleed": "blood",
    "fire": "burnt",
    "acid": "acid",
    "poison": "poison",
}
RESIST_PREFIX = "resist_"  # resist_<type>: the condition that makes its bearer resistant to that damage type
RESIST_TURNS = 3

# name: (attack_mod, defense_mod, default duration in owner's turns; None = until removed)
CONDITIONS = {
    "dazed": (-2, -2, 2),
    "winded": (-1, 0, 2),
    "off_balance": (0, -2, 1),
    "blinded": (-3, -2, 2),
    "rattled": (-1, 0, 2),
    "cornered": (0, -2, None),  # defense mod only vs AGI-based defense
    "prone": (-1, -2, None),
    "bleeding": (0, 0, 5),
    "burning": (0, 0, 4),  # bleeding that can be put out and spreads in a clinch; `wet` cancels it (CANCELS)
    "poisoned": (0, 0, 5),  # bleeding under its own name
    "wet": (0, 0, 3),  # soaked: cancels `burning`, slippery (SLIPPERY)
    "pinned": (0, -3, None),
    "down": (0, -10, None),  # hp <= 0: can't act, anyone hits easily; counts as prone
    "unconscious": (
        0,
        -10,
        3,
    ),  # choked out: like down but HP stays above 0; wears off by itself (the action sets the turns)
    "wounded": (0, 0, None),  # permanent scar of a knockdown; the penalty scales with s["knockdowns"]
    "compelled": (
        0,
        0,
        None,
    ),  # must use a given kind of action (current_status["compelled"]); the action sets the turns
    "guarding": (0, 0, None),
    "bracing": (0, 0, None),
    "bolstered": (2, 1, 2),  # egged on by the pack (e.g. a rat's swarm_bolstering)
    "slowed": (0, 0, 2),  # hobbled (a leg kick): speed x0.5 (SPEED)
    "rooted": (0, 0, 1),  # held to the spot (a stamp on the foot): speed x0, no movement of one's own (SPEED)
    "hastened": (0, 0, 2),  # a burst of speed (a sprint): speed x1.5 (SPEED)
    "bloodlust": (3, 1, 3),  # a stronger bolstered: seized by the kill (a trait, traits)
    "demoralized": (-2, 0, 3),  # lost heart: the pack's leader fell (a trait, traits)
    **{f"{RESIST_PREFIX}{kind}": (0, 0, RESIST_TURNS) for kind in DAMAGE_TYPES},
}
# a condition's speed factor: a fighter's speed is multiplied by the factors of their conditions (none = x1);
# a factor of 0 roots them (resolve.speed(), resolve._held_still())
SPEED = {"slowed": 0.5, "rooted": 0.0, "hastened": 1.5}
# the damage-over-time kinds: the stored value is a list of remaining turns, one per instance, each costing 1 HP at the
# end of the bearer's turn (the order here is the order they tick in)
STACKING = ("bleeding", "burning", "poisoned")
DOT_DAMAGE = {"bleeding": "bleed", "burning": "fire", "poisoned": "poison"}  # the damage type each of them deals
CANCELS = {"wet": "burning", "burning": "wet"}  # giving either removes the other (resolve.apply())
SPREAD_DC = 9  # a burning fighter's clinch partner rolls d10 + AGI against this at the end of their turn
SLIPPERY = {
    "footing": -1,
    "grip": 1,
}  # a wet defender: against a trip or a shove / against a grab (resolve.slippery_term())
CATEGORIES = ("strike", "grapple", "movement", "defense", "dirty", "improvised", "recovery")
# traits: what a trait listens to, the sides its `who` may ask for, and how far it hears (cells; default and most)
TRAIT_ON = ("died", "down")
TRAIT_SIDES = ("ally", "foe", "any")
TRAIT_WITHIN, TRAIT_WITHIN_MAX = 5, 30
# creature-split: how many pieces of one template a split makes (default, most)
SPLIT_COUNT, SPLIT_MAX = 1, 9
LETHALITY = ("unconscious", "down", "dead")  # how far an AI-played fighter takes an enemy (ai.py)
# how the AI plays a fighter (ai.attitude_of()): aggressive is the default, the others hold back (ai-attitudes)
ATTITUDES = ("aggressive", "defensive", "passive", "avoiding", "follow")
DEFAULT_ATTITUDE = "aggressive"
STYLES = ("brawler", "grappler", "dodger", "trickster", "tank")  # a sheet's `style` / `ai_style` (ai.STYLE_WEIGHTS)
COMPEL_TARGETS = ("free", "actor", "choose")
COMPEL_FALLBACKS = ("free", "skip")
MOVES = ("dash", "disengage")  # an action's `move`: the action is the turn's movement (grid-movement)
# the 8 directions, clockwise from north; (0, 0) is the top-left cell, x grows to the right and y downward
DIRECTIONS = {
    "N": (0, -1),
    "NE": (1, -1),
    "E": (1, 0),
    "SE": (1, 1),
    "S": (0, 1),
    "SW": (-1, 1),
    "W": (-1, 0),
    "NW": (-1, -1),
}
COND_LISTS = ("on_hit", "on_crit", "on_miss_self", "self_conditions")  # entries: name or {cond, min_margin, turns}
PUSH_DIRS = {k.lower(): v for k, v in DIRECTIONS.items()}  # a cell effect's `push` direction: n, ne, ... nw
EFFECT_WHEN = ("enter", "stay", "shoved")  # when a map cell's effect applies (grid-movement: cell effects)
TERRAIN_WHEN = (*EFFECT_WHEN, "start")  # a TerrainEffect's `when`: "start" only for a spill under them (spills)
SPILL_KINDS = ("acid",)  # what a `spill` step lays on the floor (spills); a kind is also its TerrainEffect feature
SPILL_TURNS_MAX = 20  # a spill lasts 1 to this many of its layer's turns
SIZES = ("small", "medium", "large", "huge")  # a sheet's `size`, smallest first (absent: medium)
FOOTPRINT = {"small": 1, "medium": 1, "large": 2, "huge": 3}  # the side of the square of cells a size takes
TARGET_VS_SELF = ("smaller", "not_larger", "same", "not_smaller", "larger")  # requires.target_vs_self
# equipment (an object's `wear`): the slots and how many pieces each takes (absent: 1), what its roll mods may key on
# besides the categories, and the conditions no immunity can stop (states and relations)
SLOTS = ("head", "body", "hands", "feet", "accessory")
SLOT_PIECES = {"accessory": 2}
GEAR_MOD_KEYS = ("shot", "all")
GEAR_UNSTOPPABLE = ("down", "wounded", "pinned", "compelled")


SPOTS = (  # where a blow may be aimed, as the fight screen offers it (an action's `hit_spot`); any other words do too
    "the face",
    "the jaw",
    "the nose",
    "the mouth",
    "the eye",
    "the temple",
    "the ear",
    "the back of the head",
    "the throat",
    "the shoulder",
    "the arm",
    "the hand",
    "the chest",
    "the ribs",
    "the belly",
    "the side",
    "the back",
    "the hip",
    "the groin",
    "the thigh",
    "the knee",
    "the shin",
    "the foot",
)
SPOT_MAX = 80  # characters of the player's own words for it

SEVERITY = (  # damage as a share of the target's max HP -> how the narrator should hear it
    (0.1, "a glancing blow"),
    (0.2, "a solid hit"),
    (0.35, "a heavy hit"),
    (None, "a brutal hit"),
)


def severity(dmg: int, max_hp: int) -> str:
    """How the narrator should hear `dmg` damage to a fighter of `max_hp` (SEVERITY)."""
    share = dmg / max(1, max_hp)
    return next(w for limit, w in SEVERITY if limit is None or share < limit)
