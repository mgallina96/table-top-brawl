"""The data schema: pydantic models for actions, objects, creature templates and fighter sheets.

Validation only. The engine keeps working on plain dicts (resolve() mutates them, the editor keeps raw JSON with
its formatting), so the models are used to check data and to list the fields, never as the engine's data.

Two strictness levels for actions:
- `Action`: everything the engine and the data tests require. `action_errors()` is what balance.engine_errors()
  reports (the editor refuses to save with any of them).
- `LooseAction`: what loading a sheet, a creature template or the common pool rejects (condition entries,
  narration, tag requirements); the rest is ignored. `action_condition_error()` is resolve.check_action_conditions().

The other records (`check_*` / `*_errors()` at the end):
- `GameObject`: common objects, the ground pool, `--object` JSON and held objects (resolve.check_object()).
- `CreatureTemplate`: an entry of <setting>/common/creatures/ (resolve.check_creature()); its actions get the loose
  check.
- `Map`: a map file (<setting>/maps/*.json): ASCII rows plus a legend naming each glyph (resolve.load_map()).
- `LoadSheet`: what resolve.load() rejects in a fighter sheet. `Sheet` adds what the editor and the data tests
  require (balance.lint_sheet()): exact stats, the status shape (`Status`), a fresh starting status, unique
  action ids. It doesn't look inside the actions: the editor lints each action on its own.

Errors come out as the project's one-line messages ("cost must be an integer >= 0", "on_hit: unknown condition
'x'"), not pydantic's: see `messages()`.

The field sets (`ACTION_FIELDS`, `REQUIRES_FIELDS`, ...) are read from the models; the editor's form, balance.py
and the tests use them, so a new field is added here once.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Annotated, Any, Literal, NoReturn, Self, Union

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainValidator,
    ValidationError,
    create_model,
    model_validator,
)
from pydantic_core import PydanticCustomError
from wcwidth import wcwidth

if TYPE_CHECKING:
    from collections.abc import Callable

from fights.engine.vocab import (
    CATEGORIES,
    COMPEL_FALLBACKS,
    COMPEL_TARGETS,
    CONDITIONS,
    CREATURE_TYPES,
    DAMAGE_TYPES,
    EFFECT_WHEN,
    PUSH_DIRS,
    GEAR_MOD_KEYS,
    GORE_MATERIALS,
    GEAR_UNSTOPPABLE,
    ATTITUDES,
    LETHALITY,
    RANGES,
    SIZES,
    SLOTS,
    SPILL_KINDS,
    SPILL_TURNS_MAX,
    STATS,
    STAT_MAX,
    STAT_MIN,
    STYLES,
    TARGET_VS_SELF,
    TRAIT_ON,
    TRAIT_SIDES,
    TRAIT_WITHIN,
    TRAIT_WITHIN_MAX,
    SPLIT_COUNT,
    SPLIT_MAX,
)

COND_HELP = (
    "One entry per condition. 'min_margin' asks for a better roll before it applies; 'turns' overrides how "
    "many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; "
    "for bleeding, burning and poison it sets that instance). List one twice for two instances."
)
SNAKE = re.compile(r"[a-z0-9_]+")
DICE = re.compile(r"^\d*d\d+$")
OBJ_DICE = re.compile(r"^\d*d(4|6|8|10|12)$")  # an object's own damage: the ladder thrown objects step down
COND_ENTRY_KEYS = {"cond", "min_margin", "turns"}
XY = 2  # a cell: [x, y]
XYZ = 3  # a cell on a level: [x, y, z]
RECT = 4  # a zone: [x1, y1, x2, y2]
RECT_Z = 5  # a zone on a level: [x1, y1, x2, y2, z]
CELL_WIDTH = 2  # a cell glyph's characters: a cell is two columns
OBJ_STAT_MIN, OBJ_STAT_MAX = 1, 10  # an object's stat requirement
RANGE_MOD_MIN, RANGE_MOD_MAX = -10, 3  # a ranged object's to-hit modifier at a range


def fail(text: str, *, whole: bool = False) -> NoReturn:
    """A validation error with the project's own wording.

    `text` follows the field name ("must be ..."), or is the whole message when `whole`.
    """
    raise PydanticCustomError("whole" if whole else "house", text)


# --------------------------------------------------------------------------- value types


def _at_least(n: int) -> BeforeValidator:
    """An integer of at least `n` (a string or a boolean is not one)."""
    return BeforeValidator(lambda v: v if type(v) is int and v >= n else fail(f"must be an integer >= {n}"))


HITS_MIN, HITS_MAX = 2, 6  # an action's `hits`: absent is one
PRECISION_MIN, PRECISION_MAX = -5, 5  # an action's or an object's `precision`: absent is 0
_precision = BeforeValidator(
    lambda v: (
        v
        if type(v) is int and PRECISION_MIN <= v <= PRECISION_MAX
        else fail(f"must be an integer from {PRECISION_MIN} to {PRECISION_MAX}")
    )
)
_hits_count = BeforeValidator(
    lambda v: v if type(v) is int and HITS_MIN <= v <= HITS_MAX else fail(f"must be {HITS_MIN} to {HITS_MAX}")
)


def _not_empty(v: object) -> object:
    return v or fail("must not be empty")


def _snake(v: str) -> str:
    if not SNAKE.fullmatch(v):
        fail("must be snake_case (a-z, 0-9, _)")
    return v


def _text(v: str) -> str:
    if not v.strip():
        kind = "missing"  # the error type, and its message
        raise PydanticCustomError(kind, kind)
    return v


def _narration(v: object) -> str:
    if not isinstance(v, str) or not v.strip():
        fail("must be a non-empty string")
    return v


def _stat(v: object) -> str:
    if v not in STATS:
        fail("must be a single stat")
    return v


def _stat_spec(v: object) -> str:
    if not isinstance(v, str) or not v or any(p not in STATS for p in v.split("|")):
        fail("must be a stat or 'A|B'")
    return v


def _dice(v: object) -> str:
    if not isinstance(v, str) or not DICE.match(v.lower()) or int(v.lower().split("d")[1]) < 1:
        fail("must look like 1d6")
    return v


def _cond(v: object) -> str:
    if not isinstance(v, str) or v not in CONDITIONS:
        fail(f"unknown condition {v!r}")
    return v


def _cond_entry(v: object) -> object:
    """A condition name, or {cond, min_margin, turns}."""
    if isinstance(v, dict):
        if set(v) - COND_ENTRY_KEYS or "cond" not in v:
            fail("entries are a condition name or {cond, min_margin, turns}")
        if type(v.get("min_margin", 0)) is not int:
            fail("min_margin must be an integer")
        if "turns" in v and (type(v["turns"]) is not int or v["turns"] < 1):
            fail("turns must be an integer >= 1")
        _cond(v["cond"])
    else:
        _cond(v)
    return v


def _cond_groups(v: object) -> object:
    """requires.target_has_any: conditions, or [cond, cond] groups that must all be there."""
    if not isinstance(v, list):
        fail("must be a list")
    for g in v:
        for c in [g] if isinstance(g, str) else g if isinstance(g, list) else [g]:
            _cond(c)
    return v


def _tags(v: object) -> object:
    if not isinstance(v, list) or not all(isinstance(t, str) and SNAKE.fullmatch(t) for t in v):
        fail("must be a list of snake_case words")
    return v


def _tag_groups(v: object) -> object:
    """`*_tags_any`: tags, or [tag, tag] groups that must all be there."""
    if not isinstance(v, list) or any(not g or _bad_tags([g] if isinstance(g, str) else g) for g in v):
        fail("must be a list of tags or [tag, tag] groups (snake_case)")
    return v


def _bad_tags(v: object) -> bool:
    try:
        _tags(v)
    except PydanticCustomError:
        return True
    return False


def _min_stat(v: object) -> object:
    if not isinstance(v, dict) or any(k not in STATS or type(n) is not int for k, n in v.items()):
        fail("must map stats to integers")
    return v


def _listify(v: object) -> object:
    return [v] if isinstance(v, str) else v


def _position(v: object) -> object:
    if not (isinstance(v, list) and len(v) in {XY, XYZ} and all(type(n) is int and n >= 0 for n in v)):
        fail("must be [x, y] or [x, y, level], integers >= 0")
    return v


def _near(v: object) -> object:
    """requires.self_near / target_near: a non-empty list of feature tags (snake_case)."""
    if not isinstance(v, list) or not v or not all(isinstance(t, str) and SNAKE.fullmatch(t) for t in v):
        fail("must be a list of tags")
    return v


Snake = Annotated[str, AfterValidator(_snake)]
Text = Annotated[str, AfterValidator(_text)]
Narration = Annotated[str, PlainValidator(_narration)]

Stat = Annotated[str, PlainValidator(_stat)]
StatSpec = Annotated[str, PlainValidator(_stat_spec)]
Dice = Annotated[str, PlainValidator(_dice)]


def _damage_type(v: object) -> str:
    """A damage type of the table."""
    if v not in DAMAGE_TYPES:
        fail(f"must be a damage type: {', '.join(DAMAGE_TYPES)}")
    return v


DamageType = Annotated[str, PlainValidator(_damage_type)]
Cond = Annotated[str, PlainValidator(_cond)]
CondEntry = Annotated[Any, PlainValidator(_cond_entry)]
CondGroups = Annotated[list, PlainValidator(_cond_groups)]
Tags = Annotated[list, PlainValidator(_tags)]
TagGroups = Annotated[list, PlainValidator(_tag_groups)]
MinStat = Annotated[dict, PlainValidator(_min_stat)]
Range = Literal[RANGES]
CreatureType = Literal[CREATURE_TYPES]
GoreMaterial = Literal[GORE_MATERIALS]
Category = Literal[CATEGORIES]
Size = Literal[SIZES]


class Strict(BaseModel):
    """Every field checked strictly, and unknown keys rejected."""

    model_config = ConfigDict(strict=True, extra="forbid")


class Loose(BaseModel):
    """Only the declared fields are checked; anything else passes."""

    model_config = ConfigDict(strict=True, extra="ignore")


def _finisher_text(v: object) -> str:
    if not isinstance(v, str) or not v.strip():
        fail("must be a non-empty string")
    if any(ch.isdigit() for ch in v):
        fail("must have no digits (the narrator's words have no numbers)")
    return v


class FinisherIdea(Strict):
    """A finisher idea for the prose narrator (llm-narration): `text`, how the
    killer finishes a victim the action has broken, and `chance`, the percent it is the idea given (absent:
    narrator.IDEA_CHANCE). The model varies it, never copies it.
    """  # noqa: D205  the summary is one sentence over two lines

    text: Annotated[str, PlainValidator(_finisher_text)]
    chance: Annotated[float, _number(0, 100, above=True)] = None


class FinisherEntry(Strict):
    """An entry of an action's, a sheet's or a creature's `finishers`: an idea of its own (FinisherIdea), or the `id`
    of a common one (CommonFinisher), taken whatever its tags, with the `chance` given here, else its own.
    """  # noqa: D205  the summary is one sentence over two lines

    text: Annotated[str, PlainValidator(_finisher_text)] = None
    id: Snake = None
    chance: Annotated[float, _number(0, 100, above=True)] = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.text is None) == (self.id is None):
            fail("needs a text or the id of a common finisher, not both")
        return self


Finishers = list[FinisherEntry]


class CommonFinisher(FinisherIdea):
    """A finisher idea of <setting>/common/finishers/: an idea any killer with the tags may take (no tag key: anyone).

    The three keys must all hold, as an action's `requires.self_tags`, `self_tags_any` and `self_tags_not` do.
    """

    id: Snake
    tags: Tags = []  # all of these
    tags_any: TagGroups = []  # one of these: a tag, or a [tag, tag] group that must all be there
    tags_not: Tags = []  # none of these


# --------------------------------------------------------------------------- actions


class SizeSpan(Strict):
    """`requires.self_size` / `target_size`: the smallest and largest size allowed, both inclusive, either optional."""

    min: Size | None = None
    max: Size | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min is None and self.max is None:
            fail("needs min or max", whole=True)
        if self.min is not None and self.max is not None and SIZES.index(self.min) > SIZES.index(self.max):
            fail("min is larger than max", whole=True)
        return self


class Requires(Strict):
    """An action's `requires`: what must hold for the actor and the target before it can be used."""

    min_stat: MinStat = {}
    self_has: list[Cond] = []
    self_not: list[Cond] = []
    target_has: list[Cond] = []
    target_has_any: CondGroups = []
    target_not: list[Cond] = []
    env_tag: str | None = None
    holding_tag: str | None = None
    not_holding: bool = False
    pack_tag: str | None = None
    pack_not_empty: bool = False
    not_clinched: bool = False
    target_pinned_by_self: bool = False
    target_holding: bool = False
    target_pins_someone: bool = False
    not_in_reach: bool = False
    clinched: bool = False
    self_type: Annotated[list[CreatureType], AfterValidator(_not_empty)] | None = None
    target_type: Annotated[list[CreatureType], AfterValidator(_not_empty)] | None = None
    self_tags: Tags = []
    self_tags_any: TagGroups = []
    self_tags_not: Tags = []
    target_tags: Tags = []
    target_tags_any: TagGroups = []
    target_tags_not: Tags = []
    self_near: Annotated[list, PlainValidator(_near)] = None  # map features: tags of the cell or its neighbours
    target_near: Annotated[list, PlainValidator(_near)] = None
    self_size: SizeSpan = None  # {min, max} on the size scale (fighter-size)
    target_size: SizeSpan = None
    target_vs_self: Literal[TARGET_VS_SELF] | None = None  # the defender's size against the actor's


class DamagePart(Strict):
    """An extra part of a source of damage: its own dice, of its own type, with no bonus."""

    dice: Dice = Field(description="Its dice, 'NdS'; nothing is added to them.")
    type: DamageType = Field(description="Its damage type.")


TYPE_HELP = "The damage type: blunt, slashing, piercing, fire, poison, bleed or acid"
ALSO_HELP = "Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first."


class Hold(Strict):
    """A submission's `hold`: what keeping the hold does each turn (stamina, damage, conditions)."""

    stamina: int = Field(0, description="Stamina the locked defender loses at the end of each of their turns.")
    damage: Dice | None = Field(
        None, description="Damage the locked defender takes at the end of each of their turns (can down them)."
    )
    damage_type: DamageType | None = Field(None, description=TYPE_HELP + " (empty: blunt).")
    damage_also: list[DamagePart] = Field([], description=ALSO_HELP)
    conditions: list[CondEntry] = Field(
        [], description="Conditions the locked defender gets at the end of each of their turns. " + COND_HELP
    )


class PassOut(Strict):
    """A submission's `pass_out`: from `at` progress, a failed `check` vs `dc` knocks them out for `turns`."""

    at: int = Field(
        description="From this hit on (at least lock_at), each hit forces a check: d10 + the check stat against "
        "dc + (progress - at). A fail knocks them unconscious."
    )
    turns: Annotated[int, _at_least(1)] = Field(
        3, description="How many of their own turns they stay unconscious (default 3)."
    )
    check: Stat = Field("END", description="Stat for the pass-out check (default END).")
    dc: int = Field(10, description="Difficulty of the pass-out check (default 10).")


class Resist(Strict):
    """How a compelled fighter shakes it off: d10 + `stat` meeting `dc`."""

    stat: StatSpec = Field(
        "NRV",
        description="End of each compelled turn but the last: d10 + this stat against dc shakes it off (default NRV).",
    )
    dc: int = Field(8, description="Difficulty to shake it off (default 8). A low dc makes a long duration fair.")


# --------------------------------------------------------------------------- effect steps

STEP_LISTS = ("before", "always", "on_hit", "on_crit", "on_miss")
ON_WHOM = ("target", "self")  # who a condition or a removal is for: the defender, or the actor


class StepParams(Strict):
    """What every step may carry: `min_margin`, the outcome tier (on_hit and on_crit only)."""

    min_margin: int = Field(
        0, description="The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies."
    )


class DamageStep(StepParams):
    """Damage to the defender: the action's dice, or the held object's, plus a stat bonus (+2 on a crit)."""

    step: Literal["damage"]
    dice: Dice | None = Field(
        None,
        description="Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a crit. With held: the "
        "dice used when nothing is held.",
    )
    stat: Stat | None = Field(
        None, description="Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, -1 at 2-3. A single stat."
    )
    held: bool = Field(
        default=False,
        description="Damage comes from the held object (its own damage, else its requirements, else light 1d6 / heavy "
        "1d10). Heavy and margin 3 dazes, sharp makes them bleed. Needs requires.holding_tag.",
    )
    type: DamageType | None = Field(
        None,
        description=TYPE_HELP + " (empty: piercing for a ranged object, slashing for a sharp one or a hit that makes "
        "them bleed, else blunt). A held object's own type replaces it.",
    )
    also: list[DamagePart] = Field([], description=ALSO_HELP + " A held object's own extra parts replace these.")


class KillStep(StepParams):
    """The defender dies outright, with no wound: no dice, no damage type, nothing resists it, no blood on the map.

    The prose narrator tells it as the action's description has it, the body left whole.
    """

    step: Literal["kill"]


class HealStep(StepParams):
    """Hit points back for the targeted character (an ally), up to their maximum."""

    step: Literal["heal"]
    dice: Dice = Field(
        description="Restores HP on a hit. Capped at max HP; a downed target pushed above 0 gets up but stays "
        "wounded. Keep it small (common help: 1d4)."
    )


class MendCheck(Strict):
    """A mend's check: d10 + the actor's `stat` meeting `dc` mends."""

    stat: Stat = Field(description="The actor's stat (d10 + stat, the roll 'mend_check').")
    dc: int = Field(description="Meeting it mends; below it nothing is mended.")


class MendStep(StepParams):
    """Wounds (knockdowns) taken off the targeted character, `wounded` dropped at none; once between two sleeps."""

    step: Literal["mend"]
    wounds: Annotated[int, _at_least(1)] = Field(
        1,
        description="Knockdowns taken off (never below 0); `wounded` goes when none is left. Refused on someone with "
        "no knockdown, or mended since their last full sleep (the status key `mended`).",
    )
    check: MendCheck | None = Field(
        None, description="{stat, dc}: the actor rolls d10 + stat ('mend_check'); below the dc nothing is mended."
    )


class SelfDamageStep(StepParams):
    """The actor loses hit points (never below 1)."""

    step: Literal["self_damage"]
    hp: Annotated[int, _at_least(1)] = Field(description="The HP the actor loses (never below 1).")


class CatchBreathStep(StepParams):
    """A self action: regain stamina."""

    step: Literal["catch_breath"]
    stamina: Annotated[int, _at_least(1)] = Field(
        description="Regain this + END // 4 stamina. Leaves them off balance if an opponent is in reach."
    )


class ConditionStep(StepParams):
    """A condition on the defender, or on the actor."""

    step: Literal["condition"]
    cond: Cond = Field(description="The condition (dazed, prone, pinned, bleeding, ...).")
    on: Literal[ON_WHOM] = Field(
        "target", description="Who gets it: the defender (target), or the actor (self: the price of a miss, a stance)."
    )
    turns: Annotated[int, _at_least(1)] | None = Field(
        None,
        description="Overrides how many of the owner's turns it lasts (ignored by conditions that last until "
        "removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for "
        "two instances.",
    )


class RemoveStep(StepParams):
    """Conditions taken off the defender or the actor."""

    step: Literal["remove"]
    conds: Annotated[list[Cond], AfterValidator(_not_empty)] = Field(
        description="The conditions taken off. unconscious wakes the defender (dazed); compelled ends a compulsion; "
        "pinned on the actor releases the pin."
    )
    on: Literal[ON_WHOM] = Field("target", description="From whom: the defender (target) or the actor (self).")


class ClinchStep(StepParams):
    """The pair ends up in a clinch."""

    step: Literal["clinch"]


class UnclinchStep(StepParams):
    """Every grapple between the pair ends: they stand at striking range."""

    step: Literal["unclinch"]


class SlipAwayStep(StepParams):
    """The actor steps one cell out of reach (or stays put, out of the grip, when there is no room)."""

    step: Literal["slip_away"]


class ThrowStep(StepParams):
    """A throw: the grapple ends and the defender lands next to the thrower."""

    step: Literal["throw"]


class CloseInStep(StepParams):
    """From 2 cells away the actor steps next to the defender before the roll."""

    step: Literal["close_in"]


class DashStep(StepParams):
    """The action is the turn's movement: up to twice the speed, zone of control applies."""

    step: Literal["dash"]


class DisengageStep(StepParams):
    """On a hit the actor gets away: up to the speed, free of the enemies next to them."""

    step: Literal["disengage"]


class PushStep(StepParams):
    """The defender is pushed straight away from the actor, stopping before a wall or someone else."""

    step: Literal["push"]
    cells: Annotated[int, _at_least(1)] = Field(description="How many cells the defender is pushed (shove: 1).")


class DragStep(StepParams):
    """A clinch action: the actor moves ahead and the defender follows into the cell behind, still clinched."""

    step: Literal["drag"]
    cells: Annotated[int, _at_least(1)] = Field(
        description="How many cells the actor moves, to the chosen cell (drag: 2)."
    )


class FleeStep(StepParams):
    """On a hit the actor gets away and leaves the fight."""

    step: Literal["flee"]


class JumpStep(StepParams):
    """A self action: the actor jumps to the aimed cell (the command's `aim`), spending the turn's movement.

    On their level, within the speed left and agility's reach; two AGI checks (distance against 4 x length + 1,
    precision against 2 + 2 x length) say where they come down. The cells flown over apply nothing; open air under the
    landing falls. Aimed at open air it is a drop: no checks, a fall from there.
    """

    step: Literal["jump"]


class DisarmStep(StepParams):
    """The defender drops what they hold (pair with requires.target_holding)."""

    step: Literal["disarm"]


class PickUpStep(StepParams):
    """A self action: the actor picks up an object from the ground pool (or a new scene object)."""

    step: Literal["pick_up"]
    into: Literal["hand", "pack"] = Field(
        "hand",
        description="hand: the hands must be free (the default). pack: it goes into the pack whatever they hold, if "
        "it fits (not bulky, within 2 x STR + 2).",
    )


class StowStep(StepParams):
    """A self action: what the actor holds goes into their pack, if it fits."""

    step: Literal["stow"]


class DrawStep(StepParams):
    """A self action: the pack item the command names goes into the hand; what was held goes into the pack first."""

    step: Literal["draw"]


class WearStep(StepParams):
    """A self action: the pack item the command names, a piece of equipment, is put on (its slot must be free)."""

    step: Literal["wear"]


class TakeOffStep(StepParams):
    """A self action: the worn piece the command names goes into the pack."""

    step: Literal["take_off"]


class UnlockStep(StepParams):
    """A self action: the actor tries the lock of the container the command names (lock_check against its dc).

    Met: the lock is gone for good. Missed: the actor can't open that lock (each fighter gets one try).
    """

    step: Literal["unlock"]


class LootStep(StepParams):
    """A self action: the content the command names goes from an open container into the pack (as much as fits)."""

    step: Literal["loot"]


class PutInStep(StepParams):
    """A self action: what the actor holds goes into the open container the command names (no capacity)."""

    step: Literal["put_in"]


class ThrowHeldStep(StepParams):
    """What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell."""

    step: Literal["throw_held"]


class BreakHeldStep(StepParams):
    """What the actor holds breaks on a hit when it is breakable."""

    step: Literal["break_held"]


UseHeldStep = create_model(  # a model built by hand: its field `from` is a Python keyword
    "UseHeldStep",
    __base__=StepParams,
    __doc__="The held consumable is used (its `use`): on the actor in a self action, on the defender otherwise.",
    step=(Literal["use_held"], ...),
    **{
        "from": (
            Literal["hand", "pack"],
            Field(
                "hand",
                description="hand: the held object (the default). pack: the pack item the command names (`item`), "
                "the hand untouched.",
            ),
        )
    },
)


class SubmissionStep(StepParams):
    """A hold: each hit adds 1 to the defender's progress; at lock_at they are locked."""

    step: Literal["submission"]
    lock_at: Annotated[int, _at_least(1)] = Field(2, description="Hits needed to lock it (default 2).")
    escape_penalty: int = Field(
        0,
        description="To-hit penalty (0-6) on the defender's escape moves (any action that removes pinned) while "
        "locked.",
    )
    hold: Hold | None = Field(None, description="What the locked hold does at the end of each of their turns.")
    pass_out: PassOut | None = Field(None, description="From this hit on a check can knock them out cold.")
    yield_check: bool = Field(
        default=False,
        description="One nerve check (d10 + NRV against 8) the moment the lock closes; a fail makes them want to "
        "yield.",
    )

    @model_validator(mode="after")
    def _pass_out_after_lock(self) -> Self:
        if self.pass_out and self.pass_out.at < self.lock_at:
            fail("pass_out.at can't come before lock_at")
        return self


class BreakHoldsStep(StepParams):
    """The defender is holding someone down: everyone they hold is released."""

    step: Literal["break_holds"]
    range: Range = Field(
        "striking",
        description="Distance between the holder and each released character (clinch breaks the hold but keeps the "
        "grapple).",
    )


class CompelStep(StepParams):
    """A mind game: the defender may only use the given kind of action on their next turns."""

    step: Literal["compel"]
    category: Annotated[list[Category], BeforeValidator(_listify)] = Field(
        [], description="Categories the defender may use."
    )
    actions: list[str] = Field([], description="Action ids the defender may use (close_in, back_off).")
    target: Literal[COMPEL_TARGETS] = Field(
        "free",
        description="free: any target. actor: must go after the compeller (provoking). choose: the compeller names "
        "who, when acting (never the defender).",
    )
    turns: Annotated[int, _at_least(1)] = Field(
        1,
        description="How many of the defender's turns it lasts (1-5). The first is always obeyed, so N turns give "
        "N-1 resist checks.",
    )
    fallback: Literal[COMPEL_FALLBACKS] = Field(
        "free",
        description="When nothing they are compelled to do is legal: free = act normally that turn, skip = lose it.",
    )
    resist: Resist = Field(description="How they shake it off.")
    broken_by_damage: Annotated[int, _at_least(1)] | None = Field(
        None, description="A hit of this much damage snaps them out of it (empty = never)."
    )

    @model_validator(mode="after")
    def _what(self) -> Self:
        if not self.category and not self.actions:
            fail("needs a category and/or action ids")
        return self


SPILL_CHECK = {"stat": "END", "dc": 11}  # a spill's check when the step names none


class SpillCheck(Strict):
    """A spill's check: d10 + the fighter's `stat` meeting `dc` avoids it."""

    stat: StatSpec = Field(description="The stat of whoever enters the spill (d10 + stat, the roll 'cell_check').")
    dc: int = Field(description="Meeting it avoids the spill's damage; below it the damage is rolled.")


_spill_turns = BeforeValidator(
    lambda v: (
        v if type(v) is int and 1 <= v <= SPILL_TURNS_MAX else fail(f"must be an integer from 1 to {SPILL_TURNS_MAX}")
    )
)


class SpillStep(StepParams):
    """A spill (spills): every floor cell of the area coated, hit or miss, hurting whoever enters it for a while."""

    step: Literal["spill"]
    kind: Literal[SPILL_KINDS] = Field(description="What is spilled: acid (eats at whoever steps in it).")
    turns: Annotated[int, _spill_turns] = Field(
        description="How many of the actor's own turns it lasts (1-20); once they are gone or dead, it dries a turn "
        "at the end of everyone's turn. Dried acid leaves an etch on the floor."
    )
    check: SpillCheck | None = Field(
        None,
        description="d10 + stat meeting dc avoids it, rolled on every spill cell entered, shoved onto or where a turn "
        "starts, once a cell a turn (empty: END against 11).",
    )
    damage: Dice = Field(description="The damage of a failed check, 'NdS', through immunity and resistance.")
    damage_type: DamageType | None = Field(None, description=TYPE_HELP + " (empty: acid).")
    damage_also: list[DamagePart] = Field([], description=ALSO_HELP)


STEP_MODELS: dict[str, type[StepParams]] = {
    m.model_fields["step"].annotation.__args__[0]: m
    for m in (
        DamageStep,
        KillStep,
        HealStep,
        MendStep,
        SelfDamageStep,
        CatchBreathStep,
        ConditionStep,
        RemoveStep,
        ClinchStep,
        UnclinchStep,
        SlipAwayStep,
        ThrowStep,
        CloseInStep,
        DashStep,
        DisengageStep,
        PushStep,
        DragStep,
        FleeStep,
        JumpStep,
        DisarmStep,
        PickUpStep,
        StowStep,
        DrawStep,
        WearStep,
        TakeOffStep,
        UnlockStep,
        LootStep,
        PutInStep,
        ThrowHeldStep,
        BreakHeldStep,
        UseHeldStep,
        SubmissionStep,
        BreakHoldsStep,
        CompelStep,
        SpillStep,
    )
}
Step = Annotated[Union[tuple(STEP_MODELS.values())], Field(discriminator="step")]  # noqa: UP007  built from the registry


class RollParams(Strict):
    """An action's `roll`: what the contest needs. No roll means the action just works."""

    attack: StatSpec = Field(
        description="Attacker's stat: d10 + stat + to_hit + modifiers. 'A|B' uses the better of the two."
    )
    defense: StatSpec = Field(
        description="Defender's stat: d10 + stat + modifiers. Ties go to the defender; a margin of 5+ is a crit "
        "(+2 damage and the on_crit steps). AGI defense is 2 lower when cornered."
    )
    to_hit: int = Field(
        0, description="Attacker modifier, -3..3 for new actions. Each point is about 10% hit chance at even stats."
    )
    charge: bool = Field(
        default=False,
        description="+1 attack and +1 damage when this turn's move covered 2 or more cells in a straight line and "
        "ended next to the defender (tackle, lunge, ram).",
    )
    against: Literal["target", "clinchers"] = Field(
        "target",
        description="target: the defender. clinchers: a self action rolling against every opponent clinched with "
        "the actor (scramble up); it works only if it beats them all. Needs requires.clinched.",
    )


AREA_SHAPES = ("burst", "around", "line", "cone")
ACTOR_STEPS = ("self_damage", "throw_held", "break_held")  # what an area does to its actor (and conditions on self)
TRIGGERS = ("death",)  # an action's `trigger`: what fires it by itself (death-actions)
# what an area action can't carry: the requirements on one defender (the steps say their own, steps.action_problem())
AREA_REFUSED_REQUIRES = (
    "target_has",
    "target_has_any",
    "target_not",
    "target_pinned_by_self",
    "target_holding",
    "target_pins_someone",
    "not_in_reach",
    "clinched",
    "target_type",
    "target_tags",
    "target_tags_any",
    "target_tags_not",
    "target_near",
    "target_size",
    "target_vs_self",
)


class Area(Strict):
    """An area action's `area`: the shape of the cells it catches and how big it is."""

    shape: Literal[AREA_SHAPES] = Field(
        description="burst: every cell within size of an aimed cell (thrown). around: every cell within size of the "
        "actor (no aim). line: size cells straight from the actor toward the aimed cell, stopped by a wall. cone: "
        "the cells within size of the actor in a quarter turn toward the aimed cell."
    )
    size: Annotated[int, _at_least(0)] = Field(
        description="How far the area reaches, in cells: the burst's radius, the ring around the actor, the line's "
        "length, the cone's depth. 1 or more; 0 only for a death action (its own cells alone)."
    )
    aim_range: Annotated[int, _at_least(1)] | None = Field(
        None, description="A burst only (and needed there): how many cells from the actor the aimed cell may be."
    )

    @model_validator(mode="after")
    def _aim(self) -> Self:
        if self.shape == "burst" and self.aim_range is None:
            fail("a burst needs aim_range", whole=True)
        if self.shape != "burst" and self.aim_range is not None:
            fail("aim_range is for a burst", whole=True)
        return self


HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
BRIGHTNESS_MAX = 100  # an effect light's brightness: a factor on its flames' peak, 1 the shipped look
EFFECT_RADIUS_MAX = 20  # an effect light's reach, in cells (its flame cells' radius)
EXPOSURE_MAX = 100  # the eye's widest opening a lighting.json may ask for
EYE_TIME_MAX = 10  # the eye's time constants, in seconds


def _number(lo: float, hi: float, *, above: bool = False, below: bool = False) -> PlainValidator:
    """A number (not a boolean) from `lo` to `hi`, `lo` itself left out when `above`, `hi` when `below`."""
    words = f"{'above' if above else 'from'} {lo}{' and below' if below else (', at most' if above else ' to')} {hi}"

    def check(v: object) -> object:
        if type(v) not in (int, float):
            fail(f"must be a number {words}")
        low_ok = v > lo if above else v >= lo  # type: ignore[operator]
        high_ok = v < hi if below else v <= hi  # type: ignore[operator]
        if not (low_ok and high_ok):
            fail(f"must be a number {words}")
        return v

    return PlainValidator(check)


def _hex_colour(v: object) -> str:
    if not isinstance(v, str) or not HEX_COLOUR.fullmatch(v):
        fail("must be a colour '#rrggbb'")
    return v


class EffectLight(Strict):
    """How an action's fiery areas light the web map (lighting-config): an action's `light`, a lighting's `effects`.

    A key left out takes the setting's `effects` (lighting.json), then the built-in default.
    """

    brightness: Annotated[float, _number(0, BRIGHTNESS_MAX)] = Field(
        None,
        description="How bright the flames are: their peak times it and their reach times its square root (a light b "
        f"times brighter carries sqrt(b) times as far); 1 the shipped look, 0 no light (0 to {BRIGHTNESS_MAX}).",
    )
    color: Annotated[str, PlainValidator(_hex_colour)] = Field(None, description="The flames' light, '#rrggbb'.")
    radius: Annotated[float, _number(0, EFFECT_RADIUS_MAX, above=True)] = Field(
        None,
        description="Each flame cell's light radius, like a map light's N: at brightness 1 it reaches 3.5 times it "
        f"(above 0, at most {EFFECT_RADIUS_MAX}).",
    )


class Action(Strict):
    """An action as the engine reads it (common pool, creature template or sheet).

    `source` is added by the engine when loading and is stripped before validating.
    """

    id: Snake
    name: Text
    description: str | None = None
    narration: Narration = None  # explicit null is an error
    narration_hit: Narration = None  # the summary's words when it lands
    narration_crit: Narration = None  # ... on a crit (else narration_hit)
    finishers: Finishers = []  # finisher ideas for the prose narrator when it kills (llm-narration)
    hit_spot: bool = Field(
        False,  # noqa: FBT003  a field's default
        description="The player may say where on the body it is aimed (the jaw, the ribs) when they take it. Only the "
        "narrator's words and the torn clothes follow it: the roll and the damage are the same. For a blow that "
        "doesn't say where it goes "
        "(a punch, a kick). Opponent actions only.",
    )
    category: Category
    target: Literal["self", "opponent", "area"]
    area: Area = None  # target "area" only (and needed there); an explicit null is an error
    range: list[Range] = []
    cost: Annotated[int, _at_least(0)] = 0
    charges: Annotated[int, _at_least(1)] | None = None  # plays between two recharges (a sleep, a new fight)
    roll: RollParams = None  # absent = automatic; an explicit null is an error
    requires: Requires = Requires()
    allow_prone: bool = False
    allow_pinned: bool = False
    before: list[Step] = []
    always: list[Step] = []
    on_hit: list[Step] = []
    on_crit: list[Step] = []
    on_miss: list[Step] = []
    light: EffectLight = None  # how its fiery areas light the web map; an explicit null is an error
    hits: Annotated[int, _hits_count] | None = Field(
        None,
        description="Several hits in one action (2 to 6): each its own attack, defense and damage, the cost and the "
        "actor's own steps once. An area plays its whole area that many times (shells). Empty: one hit.",
    )
    spread: bool = Field(
        False,  # noqa: FBT003  a field's default
        description="With hits: each hit may go to a fighter of its own (an area: each shell to a cell of its own), "
        "chosen when the action is taken; the ones not chosen go to the first.",
    )
    precision: Annotated[int, _precision] = Field(
        0,
        description="Added to the precision check of an area aimed at a cell (-5 to 5): d10 + the attack stat + this "
        "+ the held weapon's precision, against a DC that grows with the distance. Empty: 0.",
    )
    trigger: Literal[TRIGGERS] | None = Field(
        None,
        description="death: a death action, never taken in play; it fires by itself when its fighter dies (not when "
        "they go down, pass out or want to yield), as an `around` area from the cells they died on, those cells "
        "included (size 0: only them). It costs nothing, ignores requires and charges, and rolls on its attack stat "
        "and to_hit alone. Empty: an ordinary action.",
    )

    @model_validator(mode="after")
    def _shape(self) -> Self:
        from fights.engine import steps  # noqa: PLC0415  the step classes import this module

        opp = self.target in ("opponent", "area")
        roll = self.roll
        if why := self._area_problem():
            fail(why, whole=True)
        if why := self._hits_problem():
            fail(why, whole=True)
        if self.hit_spot and self.target != "opponent":
            fail("hit_spot is for an opponent action", whole=True)
        if why := self._death_problem():
            fail(why, whole=True)
        if roll is not None:
            if opp and roll.against != "target":
                fail("roll.against: clinchers is for a self action", whole=True)
            if not opp and not (roll.against == "clinchers" and self.requires.clinched):
                fail("a self action rolls only against clinchers, with requires.clinched", whole=True)
            if roll.charge and not opp:
                fail("roll.charge is for an opponent action", whole=True)
        if problem := steps.action_problem(self.model_dump(exclude_defaults=False)):
            fail(problem, whole=True)
        return self

    def _hits_problem(self) -> str | None:
        """What several hits refuse: an action on oneself; `spread` needs them."""
        if self.spread and self.hits is None:
            return "spread needs hits"
        if self.hits is not None and self.target == "self":
            return "hits is for an action on an opponent or an area"
        return None

    def _death_problem(self) -> str | None:
        """What a death action needs (an `around` area, once, nothing on the actor); a size 0 needs a death action."""
        if self.area is not None and self.area.size == 0 and self.trigger != "death":
            return "area.size: 0 is only for a death action (trigger: death)"
        if self.trigger != "death":
            return None
        shape = self.area.shape if self.area is not None else None
        problems = (
            (self.target != "area" or shape is None, "trigger: a death action has target: area (an around area)"),
            (shape not in (None, "around"), f"trigger: a death action's area is around, not {shape}"),
            (self.spread or self.hits is not None, "trigger: a death action plays once (no hits, no spread)"),
        )
        if why := next((why for found, why in problems if found), None):
            return why
        dumped = self.model_dump(include={"before", "always", "on_hit", "on_crit", "on_miss"})
        for name in ("before", "always", "on_hit", "on_crit", "on_miss"):
            for i, p in enumerate(dumped[name]):
                if p.get("step") in ACTOR_STEPS or p.get("on") == "self":
                    return f"{name}[{i}] {p.get('step')}: a death action does nothing to the dead"
        return None

    def _area_problem(self) -> str | None:
        """What an area action needs (an `area`, a roll) and refuses (a range, a requirement on one defender)."""
        if self.target != "area":
            return "area is for an action with target: area" if self.area is not None else None
        req = self.requires.model_dump(exclude_defaults=True)
        bad = next((k for k in AREA_REFUSED_REQUIRES if k in req), None)
        problems = (
            (self.area is None, "an area action needs an area"),
            (self.roll is None, "an area action needs a roll"),
            (self.roll is not None and self.roll.charge, "roll.charge has no effect in an area action"),
            (bool(self.range), "an area action has no range (its area says where it reaches)"),
            (bad is not None, f"requires.{bad}: an area action has no one defender"),
        )
        return next((why for found, why in problems if found), None)


def _loose_steps(name: str) -> Callable[[object], object]:
    """The load-time check of a step list: a condition step's `cond`, a removal's, a hold's conditions."""

    def check(v: object) -> object:
        if not isinstance(v, list):
            return v
        for i, s in enumerate(v):
            if not isinstance(s, dict):
                continue
            where_ = f"{name}[{i}] {s.get('step')}: "
            conds = (
                [s.get("cond")] if s.get("step") == "condition" else s.get("conds") if s.get("step") == "remove" else []
            )
            for c in conds if isinstance(conds, list) else []:
                if not isinstance(c, str) or c not in CONDITIONS:
                    fail(f"{where_}unknown condition {c!r}", whole=True)
            hold = s.get("hold") if s.get("step") == "submission" else None
            if isinstance(hold, dict):
                for e in hold.get("conditions") or []:
                    try:
                        _cond_entry(e)
                    except PydanticCustomError as err:
                        fail(f"{where_}hold.conditions: {err.message()}", whole=True)
        return v

    return check


class LooseRequires(Loose):
    """An action's `requires` as loading checks it: only the tag requirements."""

    self_tags: Tags = []
    self_tags_any: TagGroups = []
    self_tags_not: Tags = []
    target_tags: Tags = []
    target_tags_any: TagGroups = []
    target_tags_not: Tags = []


def _loose(model: type[BaseModel]) -> Callable[[object], object]:
    """Validate with `model` when the value is an object; anything else is the strict schema's business."""

    def check(v: object) -> object:
        return model.model_validate(v) if isinstance(v, dict) else v

    return check


class LooseAction(Loose):
    """What loading rejects: narration, the condition steps and the tag requirements (in this order)."""

    narration: Narration = None
    narration_hit: Narration = None
    narration_crit: Narration = None
    finishers: Finishers = []
    before: Annotated[Any, PlainValidator(_loose_steps("before"))] = None
    always: Annotated[Any, PlainValidator(_loose_steps("always"))] = None
    on_hit: Annotated[Any, PlainValidator(_loose_steps("on_hit"))] = None
    on_crit: Annotated[Any, PlainValidator(_loose_steps("on_crit"))] = None
    on_miss: Annotated[Any, PlainValidator(_loose_steps("on_miss"))] = None
    requires: Annotated[Any, PlainValidator(_loose(LooseRequires))] = None


# --------------------------------------------------------------------------- objects


def _obj_requires(v: object) -> object:
    if not isinstance(v, dict) or any(
        k not in STATS or type(n) is not int or not OBJ_STAT_MIN <= n <= OBJ_STAT_MAX for k, n in v.items()
    ):
        fail(f"must map stats ({', '.join(STATS)}) to 1-10")
    return v


def _obj_dice(v: object) -> object:
    if not isinstance(v, str) or not OBJ_DICE.match(v):
        fail("must look like 1d8 (d4, d6, d8, d10 or d12)")
    return v


def _range_mod(v: object) -> object:
    if not isinstance(v, dict) or any(
        k not in (*RANGES, "far") or type(n) is not int or not RANGE_MOD_MIN <= n <= RANGE_MOD_MAX for k, n in v.items()
    ):
        fail(f"must map {'/'.join(RANGES)} or far to a to-hit modifier -10..3")
    return v


CONSUMABLE = "consumable"  # the tag of an object with a `use`
USE_KEYS = ("heal", "stamina", "remove", "gives", "hurt", "mend")


class UseCheck(Strict):
    """A downside's `check` (the shape of a cell effect's): d10 + `stat` meeting `dc` avoids it."""

    stat: StatSpec = Field(description="The stat the person rolls with (d10 + stat); 'A|B' takes the higher.")
    dc: int = Field(description="Meeting it avoids the downside.")


class UseGives(Strict):
    """A condition a `use` gives: {cond, turns, check}."""

    cond: Cond = Field(description="The condition given (slowed, hastened, poisoned, ...).")
    turns: Annotated[int, _at_least(1)] | None = Field(None, description="Overrides how long it lasts.")
    check: UseCheck | None = Field(None, description="A check that avoids it.")


class UseHurt(Strict):
    """The HP a `use` costs, with a check: {hp, check}."""

    hp: Annotated[int, _at_least(1)] = Field(description="The HP lost (never below 1).")
    check: UseCheck | None = Field(None, description="A check that avoids it.")


def _use_gives(v: object) -> object:
    """`use.gives`: a list of condition names or {cond, turns, check} entries."""
    if not isinstance(v, list):
        fail("must be a list of conditions")
    for e in v:
        if isinstance(e, dict):
            if err := first(UseGives, e):
                fail(f"entries are a condition or {{cond, turns, check}}: {err}")
        else:
            _cond(e)
    return v


def _use_hurt(v: object) -> object:
    """`use.hurt`: HP of at least 1, or {hp, check}."""
    if isinstance(v, dict):
        if err := first(UseHurt, v):
            fail(f"must be HP >= 1 or {{hp, check}}: {err}")
    elif type(v) is not int or v < 1:
        fail("must be HP >= 1 or {hp, check}")
    return v


def _stamina_change(v: object) -> object:
    """`use.stamina`: a non-zero integer."""
    if type(v) is not int or v == 0:
        fail("must be a non-zero integer (negative takes stamina)")
    return v


class UseEffect(Strict):
    """What using a consumable does to whoever it is used on: benefits first, then downsides."""

    heal: Dice | None = Field(
        None, description="Dice of HP back (the roll 'use'), capped at max HP; lifts a downed person back up."
    )
    stamina: Annotated[int, PlainValidator(_stamina_change)] | None = Field(
        None, description="Stamina back, capped at the maximum; a negative number takes stamina (to 0 at the least)."
    )
    remove: list[Cond] = Field([], description="Conditions it ends (bleeding, poisoned, dazed, unconscious, ...).")
    gives: Annotated[list, PlainValidator(_use_gives)] = Field(
        [],
        description="Conditions it gives, good or bad: a name or {cond, turns, check}; a check (d10 + stat meeting "
        "dc) avoids that one.",
    )
    hurt: Annotated[Any, PlainValidator(_use_hurt)] = Field(
        None, description="HP it costs (never below 1): a number, or {hp, check} with a check that avoids it."
    )
    mend: Annotated[int, _at_least(1)] | None = Field(
        None,
        description="Wounds (knockdowns) it takes off, `wounded` dropped at none, as the mend step: once per person "
        "between two sleeps (`mended`).",
    )

    @model_validator(mode="after")
    def _does_something(self) -> Self:
        if (
            self.heal is None
            and self.stamina is None
            and not self.remove
            and not self.gives
            and self.hurt is None
            and self.mend is None
        ):
            fail("a use needs at least one of heal, stamina, remove, gives, hurt or mend", whole=True)
        return self


EQUIPMENT = "equipment"  # the tag of an object with a `wear`
GEAR_STAT_MAX = 3  # a piece's stat bonus or penalty, and a roll mod: -3..+3, not 0


def _gear_cond(v: object) -> str:
    """A condition gear can stop: one an action, an object or a cell gives (not a state or a relation)."""
    _cond(v)
    if v in GEAR_UNSTOPPABLE:
        fail(f"{v} is a condition gear can't stop (not {', '.join(GEAR_UNSTOPPABLE)})")
    return v


GearCond = Annotated[str, PlainValidator(_gear_cond)]


def _immunity(v: object) -> str:
    """What an `immune` list may name: a damage type, or a condition that can be stopped."""
    return v if v in DAMAGE_TYPES else _gear_cond(v)


Immunity = Annotated[str, PlainValidator(_immunity)]


def _gear_bonus(v: object) -> bool:
    return type(v) is int and v != 0 and -GEAR_STAT_MAX <= v <= GEAR_STAT_MAX


def _gear_stats(v: object) -> object:
    """`wear.stats`: {STAT: n}, n from -3 to +3, not 0."""
    if not isinstance(v, dict) or any(k not in STATS or not _gear_bonus(n) for k, n in v.items()):
        fail(f"must map stats ({', '.join(STATS)}) to a bonus -3..3, not 0")
    return v


def _gear_mods(v: object) -> object:
    """`wear.mods`: {attack?: {key: n}, defense?: {key: n}}, keys a category, shot or all, n from -3 to +3."""
    keys = (*CATEGORIES, *GEAR_MOD_KEYS)
    if not isinstance(v, dict) or set(v) - {"attack", "defense"}:
        fail("must have attack and/or defense")
    for side, terms in v.items():
        if not isinstance(terms, dict) or any(k not in keys or not _gear_bonus(n) for k, n in terms.items()):
            fail(f"{side} must map a category, shot or all to a modifier -3..3, not 0")
    return v


class GearResist(Strict):
    """A condition a piece lets its wearer resist: {cond, check}."""

    cond: GearCond = Field(description="The condition resisted (dazed, slowed, poisoned, ...).")
    check: UseCheck = Field(description="The check (the roll gear_check: d10 + stat) that keeps it off.")


class Wear(Strict):
    """What wearing a piece of equipment does: its slot and at least one effect."""

    slot: Literal[SLOTS] = Field(  # type: ignore[valid-type]
        description="Where it is worn: head, body, hands, feet (one piece each) or accessory (two)."
    )
    stats: Annotated[dict, PlainValidator(_gear_stats)] = Field(
        {}, description='Bonuses or penalties to the wearer\'s stats ({"AGI": -1}), -3 to +3.'
    )
    resistant: list[DamageType] = Field(
        [], description="Damage types it halves (rounded down, at least 1); more than one source doesn't halve twice."
    )
    mods: Annotated[dict, PlainValidator(_gear_mods)] = Field(
        {},
        description="To-hit (attack) and defense terms by action category, shot (from 2 or more cells) or all, -3 "
        "to +3, named after the piece in the roll.",
    )
    immune: list[Immunity] = Field(
        [], description="Conditions it stops outright (Resisted) and damage types it reduces to nothing."
    )
    resist: list[GearResist] = Field(
        [], description="Conditions it lets the wearer resist with a check {stat, dc} (the roll gear_check)."
    )

    @model_validator(mode="after")
    def _does_something(self) -> Self:
        if not (self.stats or self.resistant or self.mods or self.immune or self.resist):
            fail("a wear needs at least one of stats, resistant, mods, immune or resist", whole=True)
        return self


STACKABLE = "stackable"  # the tag of an object that carries a count (count, bundle)
CONTAINER = "container"  # the tag of an object that holds others (contents)
MONEY = "money"  # the tag of money: what values are counted in, so it has no value of its own


class Lock(Strict):
    """A container's lock: d10 + `stat` meeting `dc` opens it (the roll lock_check)."""

    stat: StatSpec = Field(description="The stat the fighter rolls with (d10 + stat); 'A|B' takes the higher.")
    dc: Annotated[int, _at_least(1)] = Field(description="Meeting it opens the lock for good.")


def _contents(v: object) -> object:
    """A container's contents: a list of objects, none with a cell."""
    if not isinstance(v, list):
        fail("must be a list of objects")
    for i, o in enumerate(v):
        if not isinstance(o, dict):
            fail(f"contents[{i}] must be an object", whole=True)
        if "at" in o:
            fail(f"contents[{i}] can't have 'at'", whole=True)
        if err := first(GameObject, o):
            fail(f"contents[{i}]: {err}", whole=True)
    return v


class GameObject(Strict):
    """An object: {name, tags} plus optional requires, damage, damage_stat, bleeds, inflicts, range_mod, use, uses.

    An object: {name, tags} plus optional requires (stats needed to pick it up), damage, damage_stat, bleeds,
    inflicts (the conditions a hit with it gives: a name or {cond, min_margin, turns} each), range_mod (to-hit by
    distance, for ranged objects), use (what using it does: a consumable, tagged so), uses (how many times),
    weight (in a pack) and wear (what wearing it does: equipment, tagged so); a stack's count and bundle (tagged
    stackable); a container's contents, lock and tried (tagged container).
    """

    name: Text
    tags: list[str] = []
    requires: Annotated[dict, PlainValidator(_obj_requires)] = {}
    damage: Annotated[str, PlainValidator(_obj_dice)] | None = None
    damage_type: DamageType | None = None  # replaces a held step's `type`; absent: judged from its tags
    damage_also: list[DamagePart] = []  # replaces a held step's `also`
    damage_stat: StatSpec | None = None
    bleeds: bool = False
    inflicts: list[CondEntry] = []
    range_mod: Annotated[dict, PlainValidator(_range_mod)] = {}
    use: UseEffect | None = Field(
        None, description="What using it does (use_item, use_item_on): needs the tag consumable."
    )
    uses: Annotated[int, _at_least(1)] | None = Field(
        None, description="How many times it can be used (absent: once); the last use leaves the hand empty."
    )
    weight: Annotated[int, _at_least(1)] | None = Field(
        None,
        description="How much it weighs in a pack (absent: 1 if light, 8 if heavy, else 1 + its STR requirement, at "
        "least 2).",
    )
    wear: Wear | None = Field(
        None, description="What wearing it does (wear, take_off): its slot and effects; needs the tag equipment."
    )
    count: Annotated[int, _at_least(1)] | None = Field(
        None,
        description="How many there are in this stack (absent: 1); needs the tag stackable. Equal stacks merge in a "
        "pack, on a cell and in a container.",
    )
    bundle: Annotated[int, _at_least(1)] | None = Field(
        None,
        description="How many of the stack weigh as one (absent: 1): a stack weighs its weight times count / bundle, "
        "rounded up; needs the tag stackable.",
    )
    contents: Annotated[list, PlainValidator(_contents)] | None = Field(
        None,
        description="What the container holds, a list of objects (possibly empty); needs the tag container, and the "
        "tag needs it. A container lies on the ground and is never picked up.",
    )
    lock: Lock | None = Field(
        None,
        description="A container's lock: {stat, dc}; try the lock (unlock) rolls d10 + the stat ('A|B': the higher) "
        "against the dc, and meeting it removes the lock for good.",
    )
    tried: list[Text] = Field(
        [], description="The fighters (ids) who failed this container's lock: each gets one try (kept with the place)."
    )
    value: Annotated[int, _at_least(0)] | None = Field(
        None,
        description="What it is worth in the setting's currency, per unit of a stack (absent: worthless; it can be "
        "given, and on someone else's side it is not for sale). Money has none: it is the measure.",
    )
    precision: Annotated[int, _precision] = Field(
        0,
        description="Added to the precision check of an area aimed at a cell made with it in hand (-5 to 5): a "
        "scoped rifle +2, a crude tube -1. Empty: 0.",
    )
    debris: LightColour | None = Field(
        None,
        description="The colour of the bits it leaves on the floor when it breaks (absent: grey-green); drawn "
        "only in the browser, with gore on.",
    )
    at: Annotated[list, PlainValidator(_position)] = None  # [x, y]: where it lies (ground objects only)

    @model_validator(mode="after")
    def _consumable(self) -> Self:
        consumable = CONSUMABLE in self.tags
        if self.use is not None and not consumable:
            fail("a use needs the tag consumable", whole=True)
        if consumable and self.use is None:
            fail("the tag consumable needs a use", whole=True)
        if self.uses is not None and self.use is None:
            fail("uses needs a use", whole=True)
        return self

    @model_validator(mode="after")
    def _equipment(self) -> Self:
        if self.wear is not None and EQUIPMENT not in self.tags:
            fail("a wear needs the tag equipment", whole=True)
        if EQUIPMENT in self.tags and self.wear is None:
            fail("the tag equipment needs a wear", whole=True)
        if self.wear is not None and self.use is not None:
            fail("an object has a use or a wear, not both (a consumable is not worn)", whole=True)
        return self

    @model_validator(mode="after")
    def _stack_and_container(self) -> Self:
        stackable, container = STACKABLE in self.tags, CONTAINER in self.tags
        for key in ("count", "bundle"):
            if getattr(self, key) is not None and not stackable:
                fail(f"{key} needs the tag stackable", whole=True)
        if self.contents is not None and not container:
            fail("contents needs the tag container", whole=True)
        if self.value is not None and MONEY in self.tags:
            fail(f"{self.name}: money has no value: it is what values are counted in", whole=True)
        if container and self.contents is None:
            fail("the tag container needs contents (an empty list for none)", whole=True)
        if (self.lock is not None or self.tried) and not container:
            fail(f"{'lock' if self.lock is not None else 'tried'} needs the tag container", whole=True)
        if container:
            if bad := [t for t in ("breakable", "throwable") if t in self.tags]:
                fail(f"a container is never {bad[0]}", whole=True)
            if self.use is not None or self.wear is not None:
                fail(f"a container has no {'use' if self.use is not None else 'wear'}", whole=True)
            if stackable:
                fail("a container is never stackable", whole=True)
        return self


# --------------------------------------------------------------------------- creatures and sheets


def _stats(*, exact: bool) -> Callable[[object], object]:
    """The six stats, integers STAT_MIN-STAT_MAX. `exact` (creatures, the editor): no other keys."""

    def check(v: object) -> object:
        if not isinstance(v, dict):
            fail("stats must be an object", whole=True)
        if exact and set(v) != set(STATS):
            if extra := sorted(set(v) - set(STATS)):
                fail(f"unknown stats {extra}", whole=True)
            fail(f"stats must have exactly {', '.join(STATS)}", whole=True)
        for k in STATS:
            if k not in v:
                fail(f"stats missing {k}", whole=True)
            if type(v[k]) is not int or not STAT_MIN <= v[k] <= STAT_MAX:
                fail(f"stat {k} must be an integer {STAT_MIN}-{STAT_MAX}, got {v[k]!r}", whole=True)
        return v

    return check


def _own_actions(*, unique: bool, loose: bool = True) -> Callable[[object], object]:
    """A character's own actions: a list of objects.

    `unique`: string ids, no two alike. `loose`: each passes the load check (LooseAction), reported as "action 'id':
    ...".
    """

    def check(v: object) -> object:
        if not isinstance(v, list) or not all(isinstance(a, dict) for a in v):
            fail("must be a list of objects")
        ids = [a.get("id") for a in v]
        if unique and not all(isinstance(i, str) for i in ids):
            fail("actions need string ids", whole=True)
        if unique and (dup := sorted({i for i in ids if ids.count(i) > 1})):
            fail(f"duplicate action id {dup[0]!r}", whole=True)
        for a in v if loose else ():
            if err := action_condition_error(a):
                fail(f"action {a.get('id')!r}: {err}", whole=True)
        return v

    return check


def _side(v: object) -> object:
    if not isinstance(v, str) or not v.strip():
        fail("must be a non-empty name")
    return v


Side = Annotated[str, PlainValidator(_side)]
Lethality = Literal[LETHALITY]
Attitude = Literal[ATTITUDES]  # how the AI plays a fighter (ai.attitude_of())
AiStyle = Literal[STYLES]  # how the AI plays a sheet (ai.style_of()); overrides `style`


FIXED_NEEDS_ACTIONS = "a fixed creature needs its own actions"


def _fixed_needs_actions(m: CreatureTemplate | Sheet) -> CreatureTemplate | Sheet:
    """A fixture has no common pool: with no own actions it could do nothing."""
    if m.fixed and not m.actions:
        fail(FIXED_NEEDS_ACTIONS, whole=True)
    return m


def _pack(v: object) -> object:
    """A creature template's starting pack: a list of objects, none with a cell."""
    if not isinstance(v, list):
        fail("must be a list of objects")
    for i, o in enumerate(v):
        if not isinstance(o, dict) or "at" in o:
            fail(f"pack[{i}] must be an object with no 'at'", whole=True)
        if err := first(GameObject, o):
            fail(f"pack[{i}]: {err}", whole=True)
    return v


def _holding(v: object) -> object:
    """A scenario fighter's `holding`: one object, with no cell; a null is refused (absent means "their own")."""
    if not isinstance(v, dict) or "at" in v:
        fail("holding must be an object with no 'at'", whole=True)
    if err := first(GameObject, v):
        fail(f"holding: {err}", whole=True)
    return v


def _trait_cond(v: object) -> str:
    """A trait's condition: one of the conditions table's."""
    if not isinstance(v, str) or v not in CONDITIONS:
        fail(f"unknown condition {v!r}")
    return v


def _trait_text(v: object) -> str:
    """A trait's words for the narrator: some text, with no digits."""
    if not isinstance(v, str) or not v.strip():
        fail("must be a non-empty string")
    if any(ch.isdigit() for ch in v):
        fail("must have no digits (the narrator's words carry no numbers)")
    return v


_trait_within = BeforeValidator(
    lambda v: (
        v if type(v) is int and 1 <= v <= TRAIT_WITHIN_MAX else fail(f"must be an integer from 1 to {TRAIT_WITHIN_MAX}")
    )
)


class TraitWho(Strict):
    """A trait's `who`: whom what happened must have happened to (every key it has must hold)."""

    side: Literal[TRAIT_SIDES] = Field(
        "any", description="ally, foe or any (the default): their side as the bearer sees it, the fight's sides first."
    )
    tags: Tags = Field([], description="They have at least one of these tags (empty: any).")
    not_tags: Tags = Field([], description="They have none of these tags.")
    creature_type: CreatureType | None = Field(None, description="Their creature type (empty: any).")


class TraitGives(Strict):
    """A trait's `gives`: the condition the bearer gets."""

    cond: Annotated[str, PlainValidator(_trait_cond)] = Field(description="A condition of the conditions table.")
    turns: Annotated[int, _at_least(1)] | None = Field(
        None, description="How many of the bearer's turns it lasts (empty: the condition's own)."
    )


class Trait(Strict):
    """A passive feature (traits): when `on` happens to someone `who` matches within `within` cells, `gives`."""

    id: Snake = Field(description="Unique snake_case id among the fighter's traits.")
    name: Text = Field(description="Its name, shown in the fight.")
    description: Text = Field(description="What it is, shown in the fight beside its name.")
    on: Literal[TRAIT_ON] = Field(
        description="What it listens to: died (someone dies) or down (someone goes down, passes out or wants to "
        "yield, without dying)."
    )
    who: TraitWho = Field(default_factory=TraitWho, description="Whom it must happen to; the bearer never counts.")
    within: Annotated[int, _trait_within] = Field(
        TRAIT_WITHIN, description=f"Cells from the bearer to where it happened (1 to {TRAIT_WITHIN_MAX}, default 5)."
    )
    gives: TraitGives = Field(description="The condition the bearer gets; one they have already is refreshed.")
    text: Annotated[str, PlainValidator(_trait_text)] | None = Field(
        None, description="The narrator's words after the bearer's name (no digits); empty: the condition's own."
    )


TRAIT_FIELDS = tuple(Trait.model_fields)


def _unique_traits(v: list) -> list:
    """A fighter's traits have unique ids."""
    ids = [t.id for t in v]
    if dup := sorted({i for i in ids if ids.count(i) > 1}):
        fail(f"duplicate trait ids {dup}")
    return v


Traits = Annotated[list[Trait], AfterValidator(_unique_traits)]


_split_count = BeforeValidator(
    lambda v: v if type(v) is int and 1 <= v <= SPLIT_MAX else fail(f"must be an integer from 1 to {SPLIT_MAX}")
)


class SplitPiece(Strict):
    """One kind of piece of a split: `count` fresh creatures of the template `creature`."""

    creature: Snake = Field(description="The id of the creature template the pieces are (a common creature).")
    count: Annotated[int, _split_count] = Field(
        SPLIT_COUNT, description=f"How many pieces of it (1 to {SPLIT_MAX}, default 1)."
    )


def _some_pieces(v: list) -> list:
    """A split has at least one piece."""
    if not v:
        fail("must list at least one piece")
    return v


class Split(Strict):
    """What a creature becomes when it goes down or dies (creature-split): its pieces, inside its footprint."""

    into: Annotated[list[SplitPiece], AfterValidator(_some_pieces)] = Field(
        description="The pieces, each {creature, count}; they stand inside its footprint, the largest first."
    )
    text: Annotated[str, PlainValidator(_trait_text)] | None = Field(
        None, description="The narrator's words after its name when it splits (no digits); empty: the plain line."
    )


SPLIT_FIELDS = tuple(Split.model_fields)
SPLIT_PIECE_FIELDS = tuple(SplitPiece.model_fields)


class CreatureTemplate(Strict):
    """A generic creature (<setting>/common/creatures/); spawn_creature() turns it into ordinary sheets."""

    id: Snake
    name: Text
    creature_type: CreatureType = "humanoid"
    description: str | None = None
    stats: Annotated[dict, PlainValidator(_stats(exact=True))]
    actions: Annotated[list, PlainValidator(_own_actions(unique=True))] = []
    initiative: Annotated[int, _at_least(0)] = None
    willing_to_yield: bool = True
    hp: Annotated[int, _at_least(1)] = None
    stamina: Annotated[int, _at_least(1)] = None
    speed: Annotated[int, _at_least(1)] = None
    notes: str | None = None
    size: Size = "medium"  # the room it takes on the map (vocab.FOOTPRINT); absent: medium
    tags: Tags = []
    side: Side = None
    lethality: Lethality = None
    attitude: Attitude = None
    fixed: bool = False  # a fixture (a trap, a turret): own actions only, never moves, no grapples (R.fixed())
    pack: Annotated[list, PlainValidator(_pack)] = []  # what each one spawned carries (money, a bandage)
    blood: LightColour = None  # the colour of the blood they leave on the ground (a sheet's `blood`)
    gore: GoreMaterial | None = None  # what each one spawned is made of (a sheet's `gore`; gore-effects)
    icon: Snake | None = None  # the setting's icon drawn for them in the browser (a sheet's `icon`; creature-icons)
    resistant: list[DamageType] = []  # the damage types each one spawned halves (a sheet's `resistant`)
    immune: list[Immunity] = []  # the damage types and conditions that do nothing to them (a sheet's `immune`)
    traits: Traits = []  # passive reactions to the fight's events, each spawned one's (a sheet's `traits`; traits)
    split: Split | None = None  # what it becomes when it goes down or dies (a sheet's `split`; creature-split)
    finishers: Finishers = []  # finisher ideas for the prose narrator (a sheet's `finishers`; llm-narration)

    @model_validator(mode="after")
    def _fixed_acts(self) -> Self:
        return _fixed_needs_actions(self)


def _conditions(v: object) -> object:
    if not isinstance(v, dict):
        fail("must be an object")
    if unknown := sorted(set(v) - set(CONDITIONS)):
        fail(f"unknown conditions {unknown}")
    return v


class Status(BaseModel):
    """starting_status / current_status.

    Keys the engine adds during a fight (knockdowns, compelled, ...) are allowed; real sheets don't all have them. A
    starting status holds no grapple: `range`, `pinned_by` and `submission_progress` of older sheets are allowed and
    dropped when a fighter joins (resolve.fresh_status()).
    """

    model_config = ConfigDict(strict=True, extra="allow")

    hp: int
    max_hp: int
    stamina: int
    max_stamina: int
    conditions: Annotated[dict, PlainValidator(_conditions)]
    holding: GameObject | None
    low_hp_checked: bool
    pack: list[GameObject] = []  # carried, not held (absent: empty)
    worn: list[GameObject] = []  # equipment worn (absent: none); it weighs in the pack's load
    position: Annotated[list, PlainValidator(_position)] = None  # [x, y] on the map; absent = not placed

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if not 0 <= self.stamina <= self.max_stamina:
            fail("stamina must be between 0 and max_stamina")
        if self.hp > self.max_hp:
            fail("hp above max_hp")
        return self


PRONOUNS = ("he", "she", "it", "they")  # a fighter's or an NPC's pronoun, for the words about them


class LoadSheet(BaseModel):
    """What resolve.load() rejects. Prose keys (reasons, notes, tier, style, ...) are free."""

    model_config = ConfigDict(strict=True, extra="allow")

    name: str
    stats: Annotated[dict, PlainValidator(_stats(exact=False))]
    actions: Annotated[list, PlainValidator(_own_actions(unique=False))]
    starting_status: Any
    current_status: Any = None  # optional: a leftover from before fight states (the state lives in fight.state)
    creature_type: CreatureType = "humanoid"
    size: Size = "medium"  # the room it takes on the map (vocab.FOOTPRINT); absent: medium
    tags: Tags = []
    pronoun: Literal[PRONOUNS] | None = None  # what the narrator calls them (absent: their name, else "they")
    side: Side = None
    lethality: Lethality = None
    attitude: Attitude = None
    ai_style: AiStyle = None
    speed: Annotated[int, _at_least(1)] = None
    fixed: bool = False
    blood: LightColour = None  # the colour of the blood they leave on the ground (map-effects); absent: the tileset's
    gore: GoreMaterial | None = None  # what they are made of, drawn in the browser (gore-effects); absent: blood
    icon: Snake | None = (
        None  # an icon of the setting (icons/<name>.svg), drawn over them in the browser (creature-icons)
    )
    portrait: Snake | None = None  # a portrait of the setting, their card in the 3D view (fighter-portraits)
    resistant: list[DamageType] = []  # damage types they halve (absent: none), on top of what they wear
    immune: list[Immunity] = []  # damage types and conditions that do nothing to them (absent: none)
    traits: Traits = []  # passive reactions to the fight's events (traits); absent: none
    split: Split | None = None  # what they become when they go down or die (creature-split); absent: nothing
    finishers: Finishers = []  # finisher ideas for the prose narrator when they kill (llm-narration)


class Sheet(LoadSheet):
    """What the editor and the data tests require of a sheet (balance.lint_sheet()), the actions' content aside."""

    name: Text
    stats: Annotated[dict, PlainValidator(_stats(exact=True))]
    actions: Annotated[list, PlainValidator(_own_actions(unique=True, loose=False))]
    starting_status: Status
    current_status: Status = None  # a leftover, still checked for shape when present
    initiative: int = None
    willing_to_yield: bool = True

    @model_validator(mode="after")
    def _fresh_start(self) -> Self:
        s = self.starting_status
        if s.hp != s.max_hp or s.conditions:
            fail("starting_status must be fresh (full HP, no conditions)", whole=True)
        return _fixed_needs_actions(self)


# --------------------------------------------------------------------------- maps


def _effect_text(v: object) -> str:
    if not isinstance(v, str) or not v.strip():
        fail("must be a non-empty string")
    if any(ch.isdigit() for ch in v):
        fail("must have no digits (the narrator's words carry no numbers)")
    return v


class EffectCheck(Strict):
    """A cell effect's `check`: d10 + `stat` meeting `dc` avoids it."""

    stat: StatSpec
    dc: int


class PushSpec(Strict):
    """A cell effect's `push`: `cells` (1 or more) in the fixed direction `dir` (n, ne, e, se, s, sw, w, nw)."""

    cells: Annotated[int, _at_least(1)]
    dir: Literal[tuple(PUSH_DIRS)]


NO_CHAINED_PUSH = "a shoved effect can't push (pushes would chain)"


class CellEffect(Strict):
    """What a cell does to a fighter (a legend entry's `effects`).

    `when` they enter it on their own turn, `stay` on it at the end of their own turn, or are `shoved` onto it; an
    optional `check` (d10 + stat meeting dc avoids it); `conditions` (on_hit's entries) and/or `damage`, and/or `push`
    (a fixed direction; not on a `shoved` effect); `text` for the narrator. `once`: a trap, spent on a cell the first
    time it triggers there (check met or not); `avoid_text`: what the narrator hears when the check is met on a trap
    ("jumps clear").
    """

    when: Literal[EFFECT_WHEN]
    check: EffectCheck | None = None
    conditions: list[CondEntry] = []
    damage: Dice | None = None
    damage_type: DamageType | None = None  # absent: blunt
    damage_also: list[DamagePart] = []
    text: Annotated[str, PlainValidator(_effect_text)] = None
    once: bool = False
    avoid_text: Annotated[str, PlainValidator(_effect_text)] = None
    push: PushSpec | None = None

    @model_validator(mode="after")
    def _does_something(self) -> Self:
        if not self.conditions and not self.damage and not self.push:
            fail("an effect needs conditions or damage (or a push)")
        if self.push and self.when == "shoved":
            fail(NO_CHAINED_PUSH)
        return self


LIGHT_MAX = 20  # a legend or tile light's largest N (it reaches light.LIGHT_REACH x N cells)


def _light_radius(v: object) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= LIGHT_MAX:
        fail(f"must be an integer from 1 to {LIGHT_MAX}")
    return v


def _light_colour(v: object) -> str:
    if not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        fail("must be a colour '#rrggbb'")
    return v


LightRadius = Annotated[int, PlainValidator(_light_radius)]
LightColour = Annotated[str, PlainValidator(_light_colour)]


def _fog_density(v: object) -> float:
    if type(v) not in (int, float) or not 0 < v <= 1:
        fail("must be a number over 0, at most 1")
    return float(v)


class Fog(Strict):
    """A map's or a scenario's fog (display only): its `density` in (0, 1] and its `color` (default #b8c2ca)."""

    density: Annotated[float, PlainValidator(_fog_density)]
    color: LightColour | None = None


def _scenario_fog(v: object) -> object:
    """A scenario's `fog`: a Fog, or false (no fog, whatever its map has)."""
    if v is False:
        return v
    if not isinstance(v, dict):
        fail('must be a fog ({"density": ...}) or false')
    return Fog.model_validate(v).model_dump(exclude_none=True)


class LegendEntry(Strict):
    """A map legend entry: a cell kind's name, tags, blocking, cost, sight, effects and look."""

    name: Text
    tags: Tags = []
    blocks: bool = False
    cost: Annotated[int, _at_least(1)] | None = None  # steps to enter (default 1); on a blocking cell: crossable
    opaque: bool | None = None  # blocks sight (default: blocks)
    effects: list[CellEffect] = []
    hidden: bool = False  # drawn and named as the floor until one of its effects triggers on the cell
    spent_name: Text | None = None  # the cell's name once every `once` effect of it is spent ("a sprung trap")
    tile: Annotated[str, AfterValidator(_snake)] | None = None  # how it is drawn (a tileset's tile; display only)
    under: Annotated[str, AfterValidator(_snake)] | None = None  # a wet tile's floor (wet-surfaces; display only)
    light: LightRadius | None = None  # it lights the cells it sees within this many cells (drawn only, no rule)
    light_color: LightColour | None = None  # the light's colour (default: the map drawing's LIGHT_COLOR)
    cover: Literal[1, 2] | None = None  # low (1) or high (2) cover: + to the defense against a shot or throw over it
    slide: bool = False  # a pushed fighter keeps skidding across it (resolve.push_way(), at most SLIDE_MAX cells)
    soft: Literal[1, 2] | None = None  # padding: thrown, pushed or knocked down onto it hurts this much less
    open: bool = False  # open air: nothing to stand on (a level above the ground only); a fighter put there falls
    up: bool = False  # a stair top, ladder or hatch: linked to the cell directly above it, on the next level

    @model_validator(mode="after")
    def _open_or_up(self) -> Self:
        if self.open and (self.up or self.blocks or self.cost or self.effects or self.hidden or self.cover):
            fail("open air is only open air (no up, blocks, cost, effects, hidden or cover)", whole=True)
        if self.open and (self.slide or self.soft):
            fail("open air is only open air (no slide or soft)", whole=True)
        if self.up and (self.blocks or self.hidden):
            fail("a stair (up) must be a cell to stand on (no blocks or hidden)", whole=True)
        return self

    @model_validator(mode="after")
    def _hidden_looks_like_floor(self) -> Self:
        if self.hidden:
            if self.blocks or (self.cost or 1) > 1 or self.opaque:
                fail("a hidden entry must look like floor (no blocks, cost or opaque)", whole=True)
            if self.cover:
                fail("a hidden entry must look like floor (no cover)", whole=True)
            if self.slide or self.soft:
                fail("a hidden entry must look like floor (no slide or soft)", whole=True)
            if not self.effects:
                fail("a hidden entry needs an effect (else it is only floor)", whole=True)
            if self.light:
                fail("a hidden entry can't give light (it would give itself away)", whole=True)
        if self.light_color and not self.light:
            fail("light_color needs a light", whole=True)
        return self


def _glyph_legend(v: object) -> object:
    if not isinstance(v, dict):
        fail("must be an object")
    if bad := [k for k in v if not isinstance(k, str) or len(k) != 1]:
        fail(f"keys must be single characters, got {bad[0]!r}")
    for k, e in v.items():
        try:
            LegendEntry.model_validate(e)
        except ValidationError as err:
            fail(f"legend {k!r}: {messages(err)[0]}", whole=True)
    return v


class Level(Strict):
    """A floor above a map's ground level: its name (said as written: "on the mezzanine") and its rows."""

    name: Text
    rows: Annotated[list[str], AfterValidator(_not_empty)]
    ceiling: list[str] | None = None  # its ceiling lights (ceiling-lights): the map's ceiling legend's glyphs, or `.`


def _level_errors(m: Map) -> None:
    """Map._grid()'s rules for `levels`: their size and glyphs, open air and stairs (the first one broken fails)."""
    h, w = len(m.rows), len(m.rows[0])
    stack = [m.rows, *(lv.rows for lv in m.levels)]
    for z, lv in enumerate(m.levels, 1):
        if len(lv.rows) != h or any(len(r) != w for r in lv.rows):
            fail(f"levels[{z - 1}] ({lv.name}): must be {h} rows of {w} cells, like the ground level", whole=True)
        if bad := next((g for r in lv.rows for g in r if g != "." and g not in m.legend), None):
            fail(f"levels[{z - 1}] ({lv.name}): unknown glyph {bad!r}", whole=True)

    def entry(z: int, x: int, y: int) -> dict:
        return m.legend.get(stack[z][y][x], {}) if stack[z][y][x] in m.legend else {}

    for z, rows in enumerate(stack):
        for y in range(len(rows)):
            for x in range(w):
                e = entry(z, x, y)
                if e.get("open") and z == 0:
                    fail(f"cell {x},{y}: open air on the ground level (nothing below it)", whole=True)
                if e.get("up") and z == len(stack) - 1:
                    fail(f"cell {x},{y}{f',{z}' if z else ''}: a stair (up) on the top level", whole=True)
                if e.get("up") and (entry(z + 1, x, y).get("blocks") or entry(z + 1, x, y).get("open")):
                    fail(
                        f"cell {x},{y}{f',{z}' if z else ''}: a stair (up) under a cell nobody can stand on", whole=True
                    )


WHEN = ("day", "night")  # an encounter entry's `when`
RISK_EMPTY = "."  # a risk or area cell with nothing (risk 0, no area)


class EncounterEntry(Strict):
    """One entry of an encounter table: a scenario, its weight and an optional time (day or night)."""

    scenario: Text
    weight: Annotated[int, _at_least(1)] = 1
    when: Literal["day", "night"] | None = None


class MapArea(Strict):
    """A painted area of an overworld map: its name and its own encounter table."""

    name: Text
    encounters: list[EncounterEntry] = []


class MapAreas(Strict):
    """An overworld map's areas: `rows` of the map's size (`.` for none) and a `legend` of glyph -> area."""

    rows: Annotated[list[str], AfterValidator(_not_empty)]
    legend: dict[str, MapArea] = {}

    @model_validator(mode="after")
    def _glyphs(self) -> Self:
        if bad := next((k for k in self.legend if len(k) != 1 or k == RISK_EMPTY), None):
            fail(f"areas.legend: {bad!r} must be one character other than '.'", whole=True)
        return self


def _layer_rows(name: str, rows: list[str], w: int, h: int) -> None:
    """A painted layer's size: `h` rows of `w` cells (the first wrong row fails, naming it)."""
    if len(rows) != h:
        fail(f"{name}: must be {h} rows, like the map", whole=True)
    for y, r in enumerate(rows):
        if len(r) != w:
            fail(f"{name} row {y}: must be {w} cells, like the map", whole=True)


def _overworld_layers(m: Map) -> None:
    """Map._grid()'s rules for `risk` and `areas`: the map's size, digits or `.`, glyphs of the area legend."""
    h, w = len(m.rows), len(m.rows[0])
    if m.risk is not None:
        _layer_rows("risk", m.risk, w, h)
        for y, r in enumerate(m.risk):
            if bad := next((g for g in r if g != RISK_EMPTY and not g.isdigit()), None):
                fail(f"risk row {y}: {bad!r} is not a digit", whole=True)
    if m.areas is not None:
        _layer_rows("areas", m.areas.rows, w, h)


CEILING_KINDS = ("fire", "lamp")  # a ceiling light's kind: a flame (it flickers in the browser) or a lamp


class CeilingLight(Strict):
    """A ceiling light (ceiling-lights): its kind, its radius, its colour and, for a lamp, whether it blinks."""

    kind: Literal["fire", "lamp"]
    light: LightRadius
    color: LightColour | None = None  # default: the map drawing's LIGHT_COLOR
    blink: bool = False  # a lamp that fails at random in the browser (always on for the rules)

    @model_validator(mode="after")
    def _blink_on_a_lamp(self) -> Self:
        if self.blink and self.kind != "lamp":
            fail("blink is a lamp's only (a fire flickers of itself)", whole=True)
        return self


class MapCeiling(Strict):
    """A map's ceiling lights: `rows` of the map's size (`.` for none) and a `legend` of glyph -> CeilingLight."""

    rows: Annotated[list[str], AfterValidator(_not_empty)]
    legend: dict[str, CeilingLight] = {}

    @model_validator(mode="after")
    def _glyphs(self) -> Self:
        if bad := next((k for k in self.legend if len(k) != 1 or k == RISK_EMPTY), None):
            fail(f"ceiling.legend: {bad!r} must be one character other than '.'", whole=True)
        return self


def _ceiling_errors(m: Map) -> None:
    """Map._grid()'s rules for `ceiling`: each layer the map's size, of the ceiling legend's glyphs or `.`."""
    h, w = len(m.rows), len(m.rows[0])
    layers = [("ceiling", m.ceiling.rows if m.ceiling is not None else None)]
    layers += [(f"levels[{z}] ({lv.name}) ceiling", lv.ceiling) for z, lv in enumerate(m.levels)]
    for name, rows in layers:
        if rows is None:
            continue
        if m.ceiling is None:
            fail(f"{name}: a level's ceiling needs the map's ceiling (its legend)", whole=True)
        _layer_rows(name, rows, w, h)
        for y, r in enumerate(rows):
            if bad := next((g for g in r if g != RISK_EMPTY and g not in m.ceiling.legend), None):  # type: ignore[union-attr]
                fail(f"{name} row {y}: unknown glyph {bad!r} (not in the ceiling legend)", whole=True)


class Map(Strict):
    """A map: `rows` of ASCII cells, every glyph named in `legend`.

    A map: `rows` of ASCII cells, every glyph named in `legend` ({name, tags, blocks, cost, opaque, effects}); `.` is
    floor when the legend doesn't say otherwise. (0, 0) is the top-left cell.
    """

    name: Text
    description: Text | None = None  # the place in a line or two, for the prose narrator (llm-narration)
    rows: Annotated[list[str], AfterValidator(_not_empty)]
    legend: Annotated[dict, PlainValidator(_glyph_legend)]
    tags: Tags = []  # scene tags of the whole map (merged with --env)
    dark: bool = False  # only the legend's lights light it: a shot at someone on an unlit cell is harder (resolve)
    levels: list[Level] = []  # the floors above `rows` (the ground level, 0), level 1 first, each the same size
    ground_name: Text | None = None  # the ground level's name when the map has levels (default "the ground floor")
    risk: list[str] | None = None  # an overworld map's chance of an encounter per cell: a digit (x 10%) or `.`
    areas: MapAreas | None = None  # an overworld map's painted areas, each with its encounter table
    encounters: list[EncounterEntry] = []  # an overworld map's default encounter table
    fog: Fog | None = None  # drawn over the map, drifting (map-effects); no rule reads it
    ceiling: MapCeiling | None = None  # lights over the cells, blocking nothing (ceiling-lights)

    @model_validator(mode="after")
    def _grid(self) -> Self:
        if len({len(r) for r in self.rows}) != 1 or not self.rows[0]:
            fail("rows must all have the same length", whole=True)
        for row in self.rows:
            for g in row:
                if g != "." and g not in self.legend:
                    fail(f"rows: unknown glyph {g!r}", whole=True)
        blocks = {g: bool(e.get("blocks", False)) for g, e in self.legend.items()}
        if all(blocks.get(g, False) for row in self.rows for g in row):  # `.` is floor unless the legend says so
            fail("the map has no cell to stand on", whole=True)
        _level_errors(self)
        _overworld_layers(self)
        _ceiling_errors(self)
        floor_tags = set(self.legend.get(".", {}).get("tags", []))
        for g, e in self.legend.items():
            if e.get("hidden") and set(e.get("tags", [])) != floor_tags:  # near() reads tags: others would show
                fail(f"legend {g!r}: a hidden entry must have the floor's tags (others give it away)", whole=True)
        return self


# --------------------------------------------------------------------------- tilesets (display only)

COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


def _colour(v: object) -> str:
    if not isinstance(v, str) or not (v == "default" or COLOUR.fullmatch(v)):
        fail("must be a colour '#rrggbb' or 'default'")
    return v


def _cell_glyph(v: object) -> str:
    """Exactly two characters, each single-width in a terminal (wcwidth): a cell is two columns."""
    if not isinstance(v, str) or len(v) != CELL_WIDTH:
        fail("must be exactly 2 characters")
    for ch in v:
        if wcwidth(ch) != 1:
            fail(f"glyph {ch!r} is not single-width", whole=True)
    return v


Colour = Annotated[str, PlainValidator(_colour)]
CellGlyph = Annotated[str, PlainValidator(_cell_glyph)]
TileName = Annotated[str, AfterValidator(_snake)]


FACES = ("brick", "stone", "plank", "rib", "cone", "felt", "plain")  # the 3D view's side patterns (map3d/faces.ts)
TILE_HEIGHT_MAX = 3  # cells: the tallest a tile stands in the 3D view
TILE_INSET_MAX = 0.45  # cells: the most a tile's 3D sides stand in from its edges


def _tile_height(v: object) -> float:
    if type(v) not in (int, float) or not 0 <= v <= TILE_HEIGHT_MAX:
        fail(f"must be a number from 0 to {TILE_HEIGHT_MAX}")
    return float(v)


def _tile_inset(v: object) -> float:
    if type(v) not in (int, float) or not 0 <= v <= TILE_INSET_MAX:
        fail(f"must be a number from 0 to {TILE_INSET_MAX}")
    return float(v)


class Tile(Strict):
    """How a cell is drawn: its glyph, colours, floor variants, checker background and box-drawing join.

    How a cell is drawn: `glyph` (2 characters; absent: the map file's glyph doubled, the ascii look), its colours,
    floor `variants` (picked per cell by a stable hash), a `checker` background on cells where x + y is odd, and `join`
    (a group: box-drawing lines towards the neighbours of the same group, in `lines` style). `liquid` (`water` or
    `lava`, liquid-surfaces) is display only, never read by the rules: the web client draws the cells as a looping
    mosaic of that liquid, and no ground mark is drawn on them. `flames` (`fire`, standing-flames) is display only too:
    the web client draws flames licking over the tile's cells. `cold` (gore-effects, display only): snow or ice, where
    the web client's blood dries ten times slower with gore on. `wet` (`water` or `oil`, wet-surfaces, display only):
    a shallow wet floor, drawn by the web client as a still film over the floor its legend entry names in `under`;
    a tile is not both `liquid` and `wet`. `height`, `inset` and `face` (web-map-3d, display only) are its shape in
    the web client's 3D view: how tall it stands (cells, 0 to 3; 0 flat), how far its sides stand in from the cell's
    edges (0 to 0.45) and the pattern on its sides (`FACES`); `inset` and `face` need a `height`. A tile without a
    `height` stands as the rules say (a wall, a low block, flat).
    """

    glyph: CellGlyph | None = None
    fg: Colour | None = None
    bg: Colour | None = None
    variants: Annotated[list[CellGlyph], AfterValidator(_not_empty)] | None = None
    checker: Colour | None = None
    join: TileName | None = None
    lines: Literal["double", "single", "heavy"] | None = None  # a joined tile's line style (default double)
    light: LightRadius | None = None  # a cell drawn with it lights what it sees within this many cells
    light_color: LightColour | None = None
    liquid: Literal["water", "lava"] | None = None  # display only: the web client's moving water or lava, no marks
    flames: Literal["fire"] | None = None  # display only: the web client's flames over the cell
    cold: bool | None = None  # display only: snow or ice, where the web client's blood dries slowly (gore-effects)
    wet: Literal["water", "oil"] | None = None  # display only: a shallow puddle's still film (wet-surfaces)
    height: Annotated[float, PlainValidator(_tile_height)] | None = None  # display only: the 3D view's height
    inset: Annotated[float, PlainValidator(_tile_inset)] | None = None  # display only: the 3D sides' inset
    face: Literal[FACES] | None = None  # display only: the pattern on the 3D view's sides

    @model_validator(mode="after")
    def _light(self) -> Self:
        if self.light_color and not self.light:
            fail("light_color needs a light", whole=True)
        if self.liquid and self.wet:
            fail("a tile is a deep liquid or a shallow wet floor, not both (liquid or wet)", whole=True)
        if self.height is None and (self.inset is not None or self.face is not None):
            fail("inset and face need a height (the tile's 3D shape)", whole=True)
        return self


class TileRule(Strict):
    """A default: the first rule whose `tags` the legend entry all has (and whose `blocks`, if given, matches)."""

    tags: Tags = []
    blocks: bool | None = None
    tile: TileName


class ObjectRule(Strict):
    """How a ground object is drawn: the first rule whose `tags` the object all has."""

    tags: Tags = []
    glyph: CellGlyph
    fg: Colour | None = None


class OverviewColours(Strict):
    """The old overview map's colours: accepted in a file, read by nothing (the whole map is the map zoomed out)."""

    floor: Colour | None = None
    block: Colour | None = None
    feature: Colour | None = None


MARK_KINDS = ("drip", "blood", "spray", "pool", "scorch", "singe")  # marks.KINDS (schema imports no engine module)


def _opacity(v: object) -> float:
    if type(v) not in (int, float) or not 0 <= v <= 1:
        fail("must be a number from 0 to 1")
    return float(v)


class TileMarks(Strict):
    """How a tileset draws the ground marks: `opacity`, the `blood` and `scorch` colours, the `glyphs` per kind."""

    opacity: Annotated[float, PlainValidator(_opacity)] | None = None
    blood: LightColour | None = None
    scorch: LightColour | None = None
    glyphs: dict[Literal[MARK_KINDS], Annotated[list[CellGlyph], AfterValidator(_not_empty)]] | None = None


class Tileset(Strict):
    """A tileset (<setting>/tiles/*.json; `_`-prefixed keys are notes).

    Tiles by name, the default rules from legend tags to a tile, the floor's tile, the rules for ground objects and an
    optional side palette. `side_sample` is how the legend shows a side (a sample label, or the old square);
    `braille` and `overview` are the old overview map's: accepted, read by nothing.
    """

    name: Text
    tiles: Annotated[dict[TileName, Tile], AfterValidator(_not_empty)]
    defaults: Annotated[list[TileRule], AfterValidator(_not_empty)]
    floor: TileName
    objects: Annotated[list[ObjectRule], AfterValidator(_not_empty)]
    sides: Annotated[list[Colour], AfterValidator(_not_empty)] | None = None
    side_sample: Literal["label", "square"] = "label"
    braille: bool = True
    overview: OverviewColours | None = None
    marks: TileMarks | None = None  # the ground marks' look (map-effects); a key left out keeps its default

    @model_validator(mode="after")
    def _complete(self) -> Self:
        last = self.defaults[-1]
        if last.tags or last.blocks is not None:
            fail("the last default rule must have no tags and no blocks (every feature needs a tile)", whole=True)
        if self.objects[-1].tags:
            fail("the last object rule must have no tags (every object needs a glyph)", whole=True)
        for name in [self.floor, *(r.tile for r in self.defaults)]:
            if name not in self.tiles:
                fail(f"unknown tile {name!r}", whole=True)
        return self


def tileset_error(data: object) -> str | None:
    """Why a tileset file is malformed (tilesets.load_tileset()), or None."""
    if not isinstance(data, dict):
        return "a tileset must be a JSON object"
    return first(Tileset, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})


# --------------------------------------------------------------------------- scenarios


def _zone(v: object) -> object:
    if not (isinstance(v, list) and len(v) in {RECT, RECT_Z} and all(type(n) is int and n >= 0 for n in v)):
        fail("must be [x1, y1, x2, y2] or [x1, y1, x2, y2, level], integers >= 0")
    return v


Position = Annotated[list, PlainValidator(_position)]
Zone = Annotated[list, PlainValidator(_zone)]


class _ScenarioEntry(Strict):
    """A sheet (a path) or a common creature (an id), with its side, AI (default true) and lethality.

    `count`: that many clones of a creature, written as one entry (R.expand_counts() turns it into plain entries).
    `goal`: the zone the AI walks them to and holds (goal-zones), written like `zone`; none: their side's first
    `reach` objective's zone, if any.
    `holding`, `pack` and `worn`: what it holds, carries and wears in this scenario (object records), each in place of
    that part of its sheet's or creature's start (R.preset_status()); one left out keeps that part.
    """

    sheet: Text | None = None
    creature: Snake | None = None
    side: Side = None
    auto: bool = True
    lethality: Lethality = None
    attitude: Attitude = None
    count: Annotated[int, _at_least(1)] | None = None
    goal: Zone = None
    holding: Annotated[dict, PlainValidator(_holding)] = None
    pack: Annotated[list, PlainValidator(_pack)] | None = None
    worn: Annotated[list, PlainValidator(_pack)] | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.sheet and self.creature:
            fail(f"fighters: {self.sheet!r} and {self.creature!r}: a sheet or a creature, not both", whole=True)
        if not self.sheet and not self.creature:
            fail("fighters: an entry needs a 'sheet' or a 'creature'", whole=True)
        if self.sheet and self.several():
            fail(f"fighters: {self.sheet!r}: a sheet is one person, it takes no 'count' above 1", whole=True)
        return self

    def several(self) -> bool:
        """The entry stands for more than one fighter (a `count` above 1)."""
        return (self.count or 1) > 1


GREETING_THENS = ("end", "leave", "fight")  # what a greeting's choice does (peace-mode): close, leave, start a fight
PRESENT, ABSENT, ASLEEP = "present", "absent", "asleep"  # a preset's or an NPC's `night` (night-that-matters)
NIGHT_PRESENCE = (PRESENT, ABSENT, ASLEEP)


class GreetingChoice(Strict):
    """One answer to a preset's greeting: its `text` and what it does (`then`: end, leave or fight; the lint checks)."""

    text: str = ""
    then: str = "end"


class Greeting(Strict):
    """What a preset says when a party fighter talks to them in a peaceful place, and the answers (none: just end)."""

    text: str = ""
    choices: list[GreetingChoice] = []


class ScenarioFighter(_ScenarioEntry):
    """A fighter already in the scene: a sheet (a path) or a common creature (an id), on its cell or in a zone.

    `auto` (default true): the AI plays them. `id` (snake_case, unique in the scenario): what objectives call them by.
    `greeting`: what they say when talked to in a peaceful place (ignored anywhere else). `night`: where they
    are when a peaceful place opens at night (present, absent or asleep; the lint checks the value). `zone`: where it
    starts in place of an `at` (the zone's free cell nearest its centre, once every `at` is taken); it is not its
    side's deploy zone.
    """

    id: Snake | None = None
    at: Position = None
    zone: Zone = None
    greeting: Greeting | None = None
    night: str | None = None

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        if self.at is not None and self.zone is not None:
            fail("fighters: a preset has an 'at' and a 'zone': give one", whole=True)
        if self.at is None and self.zone is None:
            fail("fighters: a preset needs an 'at' or a 'zone'", whole=True)
        if self.several() and self.id:
            fail(f"fighters: {self.id!r}: an id names one fighter, it takes no 'count' above 1", whole=True)
        if self.several() and self.at is not None:
            fail("fighters: a 'count' above 1 can't stand on one 'at' cell: give a 'zone'", whole=True)
        return self


class WaveFighter(_ScenarioEntry):
    """A reinforcement: like a preset, on its cell, in a zone or, with neither, by an exit.

    A reinforcement: like a preset, on its cell (`at`), in a zone (`zone`, its free cells nearest the centre first) or,
    with neither, by an exit.
    """

    at: Position = None
    zone: Zone = None

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        if self.at is not None and self.zone is not None:
            fail("waves: a fighter has an 'at' and a 'zone': give one", whole=True)
        return self


OBJECTIVE_TYPES = ("last_side", "defeat", "survive", "escape", "reach", "take", "protect", "finish")
OBJECTIVE_KEYS = ("who", "rounds", "count", "zone", "object")  # the fields some types take
OBJECTIVE_TAKES = {
    "last_side": (),
    "defeat": ("who",),
    "survive": ("rounds",),
    "escape": ("count",),
    "reach": ("zone",),
    "take": ("object",),
    "protect": ("who",),
    "finish": ("zone", "count"),
}
OBJECTIVE_NEEDS = {
    "survive": ("rounds",),
    "reach": ("zone",),
    "take": ("object",),
    "protect": ("who",),
    "finish": ("zone",),
}
SIDELESS_OBJECTIVES = ("finish",)  # the types whose `side` may be left out (every fighter who isn't fixed)


class Objective(Strict):
    """What a side must do to end a scenario (objectives.py).

    `type`, the `side`, optional `text` (how the outcome is said) and the fields the type takes: `who` (preset ids;
    defeat, protect), `rounds` (survive), `count` (escape, finish), `zone` (reach, finish), `object` (a common
    object's name; take). A `finish` may leave out `side`: every fighter who isn't fixed races.
    """

    type: Literal[OBJECTIVE_TYPES]
    side: Side = None
    text: Text | None = None
    who: Annotated[list[Snake], AfterValidator(_not_empty)] | None = None
    rounds: Annotated[int, _at_least(1)] | None = None
    count: Annotated[int, _at_least(1)] | None = None
    zone: Zone = None
    object: Text | None = None

    @model_validator(mode="after")
    def _fields(self) -> Self:
        given = [k for k in OBJECTIVE_KEYS if getattr(self, k) is not None]
        extra = [k for k in given if k not in OBJECTIVE_TAKES[self.type]]
        if extra:
            fail(f"objectives: {self.type} takes no {', '.join(repr(k) for k in extra)}", whole=True)
        missing = [k for k in OBJECTIVE_NEEDS.get(self.type, ()) if k not in given]
        if self.side is None and self.type not in SIDELESS_OBJECTIVES:
            missing.insert(0, "side")
        if missing:
            fail(f"objectives: {self.type} needs {', '.join(repr(k) for k in missing)}", whole=True)
        return self


class Trigger(Strict):
    """When a wave arrives: exactly one of `round`, `entered` + `side` or `down` + `count`.

    When a wave arrives: exactly one of `round` (at the start of that round), `entered` + `side` (one of the side ends a
    turn in that zone) or `down` + `count` (that many of the side `down` names can't act).
    """

    round: Annotated[int, _at_least(1)] | None = None
    entered: Zone = None
    side: Side = None
    down: Side = None
    count: Annotated[int, _at_least(1)] | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        kinds = [k for k in ("round", "entered", "down") if getattr(self, k) is not None]
        if len(kinds) != 1:
            fail("waves: 'when' needs exactly one of 'round', 'entered' or 'down'", whole=True)
        if (self.entered is None) != (self.side is None):
            fail("waves: 'entered' goes with a 'side' (and 'side' with 'entered')", whole=True)
        if (self.down is None) != (self.count is None):
            fail("waves: 'down' goes with a 'count' (and 'count' with 'down')", whole=True)
        return self


class Wave(Strict):
    """Reinforcements: `fighters` arriving when `when` holds, with a `message` for the narrator.

    Reinforcements: `fighters` arriving when `when` holds, with a `message` for the narrator; with `times` (more than 1)
    they come again every `every` rounds after that, at the start of the round, until they have come `times` times.
    """

    when: Trigger
    message: Text
    fighters: Annotated[list[WaveFighter], AfterValidator(_not_empty)]
    times: Annotated[int, _at_least(1)] | None = None
    every: Annotated[int, _at_least(1)] | None = None

    @model_validator(mode="after")
    def _repeat(self) -> Self:
        if (self.times or 1) > 1 and self.every is None:
            fail("waves: 'times' goes with an 'every' (the rounds between arrivals)", whole=True)
        if self.every is not None and (self.times or 1) == 1:
            fail("waves: 'every' goes with a 'times' of at least 2", whole=True)
        return self


def _peace_trigger(v: object) -> object:
    """A scenario's trigger zone (peace-mode): a zone, or {zone, text}."""
    if isinstance(v, dict):
        if set(v) - {"zone", "text"} or "zone" not in v:
            fail("must be a zone or {zone, text}")
        _zone(v["zone"])
        if v.get("text") is not None and not isinstance(v["text"], str):
            fail("a trigger's text must be a string")
        return v
    return _zone(v)


class ScenarioObject(Strict):
    """A common object (by name, any case) lying on a cell, with what this one has of its own.

    A stack's `count`, a container's `contents` and `lock` replace the common object's.
    """

    name: Text
    at: Position
    count: Annotated[int, _at_least(1)] | None = None
    contents: Annotated[list, PlainValidator(_contents)] | None = None
    lock: Lock | None = None


OBJECT_OVERRIDES = ("count", "contents", "lock")  # what a scenario's object may set over its common object's


class Slot(Strict):
    """A place for a fighter the player brings.

    A `label`, optional side, AI (default off) and lethality, and at most one of a cell (`at`) or a deploy zone (`zone`,
    [x1, y1, x2, y2], cells included).
    """

    label: Text
    side: Side = None
    auto: bool = False
    lethality: Lethality = None
    at: Position = None
    zone: Zone = None

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        if self.at is not None and self.zone is not None:
            fail(f"slots: {self.label!r} has an 'at' and a 'zone': give one", whole=True)
        return self


class Scenario(Strict):
    """A scene set up in a file (<setting>/scenarios/*.json; `_`-prefixed keys are notes).

    A map, scene tags, the fighters already there, objects on the ground and slots for the player's fighters.
    """

    name: Text
    briefing: str | None = None
    map: Text
    tags: Tags = []
    fighters: list[ScenarioFighter] = []
    objects: list[ScenarioObject] = []
    slots: list[Slot] = []
    objectives: list[Objective] = []
    waves: list[Wave] = []
    party_zone: Zone = None  # where a random encounter places the party (worlds), [x1, y1, x2, y2(, level)]
    triggers: list[Annotated[object, PlainValidator(_peace_trigger)]] = []  # peace-mode: zones that start the fight
    fog: Annotated[object, PlainValidator(_scenario_fog)] = None  # over its map's (false: none), display only


def scenario_errors(data: object) -> list[str]:
    """Every schema message for a scenario record (notes, `_`-prefixed keys, aside)."""
    if not isinstance(data, dict):
        return ["a scenario must be a JSON object"]
    return errors(Scenario, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})


def scenario_error(data: object) -> str | None:
    """Why a scenario file is malformed (resolve.load_scenario()), or None."""
    found = scenario_errors(data)
    return found[0] if found else None


# --------------------------------------------------------------------------- tournaments

TOURNAMENT_SIZES = (2, 4, 8, 16, 32)  # how many entrants a knockout tournament may have
SIZES_TEXT = "2, 4, 8, 16 or 32"
KNOCKOUT, ROUND_ROBIN = "knockout", "round_robin"
FREE_FOR_ALL, AGILITY, MIXED = "free_for_all", "agility", "mixed"  # the points formats (points-tournaments)
POINTS_FORMATS = (FREE_FOR_ALL, AGILITY, MIXED)
FORMATS = (KNOCKOUT, ROUND_ROBIN, *POINTS_FORMATS)  # a tournament's `format`
DUEL, RANDOM_TEAMS = "duel", "random_teams"
ROUND_TYPES = (DUEL, FREE_FOR_ALL, AGILITY, RANDOM_TEAMS)  # a mixed tournament's round's `type`
TYPES_TEXT = "duel, free_for_all, agility or random_teams"
FORMAT_WORDS = {KNOCKOUT: "knockout", ROUND_ROBIN: "round robin", FREE_FOR_ALL: "free for all", AGILITY: "agility",
                MIXED: "mixed"}  # fmt: skip
TYPE_WORDS = {DUEL: "duel", FREE_FOR_ALL: "free for all", AGILITY: "agility", RANDOM_TEAMS: "random teams"}
FORMAT_NOUNS = {KNOCKOUT: "a knockout", ROUND_ROBIN: "a round robin", FREE_FOR_ALL: "a free for all",
                AGILITY: "an agility tournament", MIXED: "a mixed tournament"}  # fmt: skip
POINTS_SIZES = {FREE_FOR_ALL: (2, 16), AGILITY: (2, 32), MIXED: (2, 16)}  # how many entrants each may have
POINTS_ROUNDS_MAX = 20  # the most rounds of a points format (at least one)
ROUND_ROBIN_MIN, ROUND_ROBIN_MAX = 3, 16  # how many entrants a round robin may have
PLAYOFF_SIZES = (2, 4, 8)  # a round robin's `playoff`: how many of the table go through
TEAM_MIN = 2  # a team's fewest members
SIDES_MIN = 2  # a fight's fewest sides


class TournamentParticipant(Strict):
    """One fighter of a tournament: a sheet (a path) or a common creature (an id), and who controls them at first."""

    sheet: Text | None = None
    creature: Snake | None = None
    auto: bool = False

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.sheet and self.creature:
            fail("give a sheet or a creature, not both", whole=True)
        if not self.sheet and not self.creature:
            fail("give a sheet or a creature", whole=True)
        return self


class TournamentTeam(Strict):
    """A team of a tournament: its name and its members (TournamentParticipant entries, at least 2)."""

    name: Text
    members: list[dict]

    @model_validator(mode="after")
    def _enough(self) -> Self:
        if len(self.members) < TEAM_MIN:
            fail(f"members: a team needs at least {TEAM_MIN} members", whole=True)
        return self


HIGH_RISK_MAX = 10  # the most extra turns per fighter a high-risk round may give


def _extra_turns(v: object) -> int:
    """A round's `high_risk`: a whole number of extra turns from 0 to HIGH_RISK_MAX, `true` read as 1, `false` as 0."""
    if isinstance(v, bool):
        return int(v)
    if not isinstance(v, int) or not 0 <= v <= HIGH_RISK_MAX:
        fail(f"must be a whole number from 0 to {HIGH_RISK_MAX} (extra turns per fighter; true is 1)")
    return v


ExtraTurns = Annotated[int, PlainValidator(_extra_turns)]


class TournamentRound(Strict):
    """A tournament round given as an object: its scenario reference and its extra turns (high risk when 1 or more).

    In a mixed tournament also its `type`, and for random teams how many fighters make one (`team_size`).
    """

    scenario: Text
    high_risk: ExtraTurns = 0
    type: Literal[ROUND_TYPES] | None = None
    team_size: Annotated[int, _at_least(TEAM_MIN)] | None = None

    @model_validator(mode="after")
    def _team_size_fits(self) -> Self:
        if self.type == RANDOM_TEAMS and self.team_size is None:
            fail("random_teams needs a 'team_size'", whole=True)
        if self.type != RANDOM_TEAMS and self.team_size is not None:
            fail("only random_teams has a 'team_size'", whole=True)
        return self


def round_scenario(item: object) -> object:
    """A `rounds` / `playoff_rounds` entry's scenario reference: the string itself, or an object's `scenario`."""
    return item.get("scenario") if isinstance(item, dict) else item


def round_high_risk(item: object) -> int:
    """A `rounds` / `playoff_rounds` entry's extra turns per fighter (0: not high risk; a string never is).

    `true` is 1 and `false` 0; anything that isn't a whole number from 0 to HIGH_RISK_MAX is 0 (the lint reports it).
    """
    if not isinstance(item, dict):
        return 0
    value = item.get("high_risk")
    if isinstance(value, bool):
        return int(value)
    return value if isinstance(value, int) and 0 <= value <= HIGH_RISK_MAX else 0


def round_type(fmt: object, item: object) -> str:
    """The type of a `rounds` entry in a tournament of format `fmt`: a mixed one's own (a duel when it has none).

    Every round of a `free_for_all` or an `agility` is of that type, and any other format's a duel (of teams too).
    """
    if fmt in (FREE_FOR_ALL, AGILITY):
        return fmt
    kind = item.get("type") if fmt == MIXED and isinstance(item, dict) else None
    return kind if kind in ROUND_TYPES else DUEL


def round_team_size(item: object) -> int | None:
    """A `rounds` entry's `team_size` (random teams), or None."""
    value = item.get("team_size") if isinstance(item, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= TEAM_MIN else None


def round_needs(data: dict, item: object) -> tuple[str, int, int]:
    """What entry `item` of tournament `data` asks of its scenario: (type, fighters a side, sides)."""
    teams = data.get("teams")
    members = teams[0].get("members") if teams and isinstance(teams[0], dict) else None
    size = 1 if teams is None else max(len(members) if isinstance(members, list) else 0, TEAM_MIN)
    n = len(teams if teams is not None else data.get("participants") or [])
    kind = round_type(data.get("format"), item)
    if kind == FREE_FOR_ALL:
        return kind, size, n
    if kind == RANDOM_TEAMS:
        drawn = round_team_size(item) or TEAM_MIN
        return kind, drawn, max(-(-n // drawn), SIDES_MIN)
    return kind, size, 1 if kind == AGILITY else SIDES_MIN


def type_note(kind: str, team_size: int | None = None) -> str:
    """A round's type in a summary: "duel", "random teams of 3"."""
    return TYPE_WORDS[kind] + (f" of {team_size}" if kind == RANDOM_TEAMS and team_size else "")


def high_risk_note(extra: int) -> str:
    """A round's mark in a summary: nothing, "  (high risk)" for one extra turn, "  (high risk, N extra turns)"."""
    if not extra:
        return ""
    return "  (high risk)" if extra == 1 else f"  (high risk, {extra} extra turns)"


def rounds_needed(n: int) -> int:
    """How many knockout rounds `n` entrants need (log2 of n)."""
    return max(n, 1).bit_length() - 1


def matchdays_needed(n: int) -> int:
    """How many matchdays a round robin of `n` entrants needs: n - 1 when even, n when odd (a bye each)."""
    return n - 1 if n % 2 == 0 else n


def stages_needed(fmt: str, n: int) -> int:
    """How many `rounds` a knockout or round robin (`fmt`) with `n` entrants lists; a points format at least one."""
    if fmt in POINTS_FORMATS:
        return 1
    return matchdays_needed(n) if fmt == ROUND_ROBIN else rounds_needed(n)


def size_problem(n: int, what: str = "participants") -> str | None:
    """Why `n` entrants (`what`: participants or teams) can't make a knockout tournament, or None."""
    if n in TOURNAMENT_SIZES:
        return None
    if n >= 1 and n & (n - 1) == 0:
        return f"{what}: {n} is not {SIZES_TEXT}"
    return f"{what}: {n} is not a power of 2 ({SIZES_TEXT})"


def entrant_problem(fmt: str, n: int, what: str = "participants") -> str | None:
    """Why `n` entrants (`what`: participants or teams) can't make a tournament of format `fmt`, or None."""
    if fmt in POINTS_FORMATS:
        if what == "teams" and fmt != FREE_FOR_ALL:
            return f"teams: {FORMAT_NOUNS[fmt]} takes participants, not teams"
        low, high = POINTS_SIZES[fmt]
        return None if low <= n <= high else f"{what}: {FORMAT_NOUNS[fmt]} needs {low} to {high}, got {n}"
    if fmt != ROUND_ROBIN:
        return size_problem(n, what)
    if ROUND_ROBIN_MIN <= n <= ROUND_ROBIN_MAX:
        return None
    return f"{what}: a round robin needs {ROUND_ROBIN_MIN} to {ROUND_ROBIN_MAX}, got {n}"


def rounds_problem(fmt: str, n: int, have: int, what: str = "participants") -> str | None:
    """Why `have` rounds don't fit `n` entrants in format `fmt` ("rounds: 8 participants need 3 rounds, got 2")."""
    if fmt in POINTS_FORMATS:
        if 1 <= have <= POINTS_ROUNDS_MAX:
            return None
        return f"rounds: {FORMAT_NOUNS[fmt]} needs 1 to {POINTS_ROUNDS_MAX} rounds, got {have}"
    need = stages_needed(fmt, n)
    if have == need:
        return None
    unit = "matchday" if fmt == ROUND_ROBIN else "round"
    return f"rounds: {n} {what} need {need} {unit}{'s' if need != 1 else ''}, got {have}"


class Tournament(Strict):
    """A tournament (<setting>/tournaments/*.json; `_`-prefixed keys are notes).

    A knockout (a power of 2 from 2 to 32 entrants, log2 of them rounds, the first round first) or a round robin (3
    to 16 entrants, one round per matchday, an optional playoff of 2, 4 or 8 with log2 of it playoff rounds), or a
    points format (`free_for_all`, `agility`, `mixed`: 1 to 20 rounds whatever the entrants, a points table). The
    entrants are `participants` or `teams` (exactly one); an optional seed for the draws, an optional limit of
    scenario rounds per match, and whether every match starts everyone fresh (`full_recovery`).
    """

    name: Text
    seed: int | None = None
    round_limit: Annotated[int, _at_least(1)] | None = None
    format: Literal[FORMATS] = KNOCKOUT
    full_recovery: bool = False
    participants: list[dict] | None = None
    teams: list[dict] | None = None
    rounds: list[Text | TournamentRound]
    playoff: Literal[PLAYOFF_SIZES] | None = None
    playoff_rounds: list[Text | TournamentRound] = []

    @model_validator(mode="after")
    def _sizes(self) -> Self:
        if (self.participants is None) == (self.teams is None):
            fail("give participants or teams" + (", not both" if self.teams is not None else ""), whole=True)
        if self.playoff is not None and self.format != ROUND_ROBIN:
            fail("playoff: only a round robin has a playoff", whole=True)
        what = "teams" if self.teams is not None else "participants"
        n = len(self.teams if self.teams is not None else self.participants)
        if why := entrant_problem(self.format, n, what):
            fail(why, whole=True)
        if why := rounds_problem(self.format, n, len(self.rounds), what):
            fail(why, whole=True)
        if self.teams is not None:
            _check_teams(self.teams)
        _check_playoff(self.playoff, len(self.playoff_rounds), n)
        return self


def _check_teams(teams: list[dict]) -> None:
    """Tournament: every team the same size, no two with one name."""
    members = [t.get("members") for t in teams]
    sizes = sorted({len(m) if isinstance(m, list) else 0 for m in members})
    if len(sizes) > 1:
        fail(f"teams: every team needs the same number of members ({', '.join(map(str, sizes))})", whole=True)
    names = [t.get("name") for t in teams]
    if dup := next((n for n in names if names.count(n) > 1), None):
        fail(f"teams: two teams are named {dup!r}", whole=True)


def _check_playoff(size: int | None, have: int, n: int) -> None:
    """Tournament: a playoff no bigger than the entrants, with log2 of it playoff rounds; none without one."""
    if size is None:
        if have:
            fail("playoff_rounds: only a playoff has playoff rounds", whole=True)
        return
    if size > n:
        fail(f"playoff: {size} is more than the {n} entrants", whole=True)
    need = rounds_needed(size)
    if have != need:
        fail(
            f"playoff_rounds: a playoff of {size} needs {need} round{'s' if need != 1 else ''}, got {have}", whole=True
        )


def tournament_errors(data: object) -> list[str]:
    """Every schema message for a tournament record (notes aside), each entrant's prefixed with its number.

    "participants 2: ...", "teams 1: ...", "teams 1: members 2: ..." and a round object's "rounds 1: ...", each
    numbered from 1.
    """
    if not isinstance(data, dict):
        return ["a tournament must be a JSON object"]
    data = {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))}
    out = []
    people = data.get("participants")
    if isinstance(people, list):
        for i, p in enumerate(people, 1):
            out += [f"participants {i}: {m}" for m in errors(TournamentParticipant, p)]
        data = {**data, "participants": [p if isinstance(p, dict) else {} for p in people]}
    teams = data.get("teams")
    if isinstance(teams, list):
        out += _team_errors(teams)
        data = {**data, "teams": [t if isinstance(t, dict) else {} for t in teams]}
    for key in ("rounds", "playoff_rounds"):
        items = data.get(key)
        if isinstance(items, list):
            found = _round_errors(key, items)
            out += found or _round_type_errors(key, items, data)
            data = {**data, key: [r if isinstance(r, str) else ROUND_PLACEHOLDER for r in items]}
    return out + errors(Tournament, data)


ROUND_PLACEHOLDER = "round"  # what a round object (or a bad entry) stands as once its own messages are given


def _round_errors(key: str, items: list) -> list[str]:
    """tournament_errors(): each round object's messages, and each entry that is neither ("rounds 2: ...")."""
    out = []
    for i, r in enumerate(items, 1):
        if isinstance(r, dict):
            out += [f"{key} {i}: {m}" for m in errors(TournamentRound, r)]
        elif not isinstance(r, str):
            out.append(f"{key} {i}: must be a scenario reference or an object")
    return out


def _round_type_errors(key: str, items: list, data: dict) -> list[str]:
    """tournament_errors(): what a round's type and team size break in this format ("rounds 2: ...")."""
    fmt = data.get("format", KNOCKOUT)
    people = data.get("participants")
    n = len(people) if isinstance(people, list) else 0
    out = []
    for i, r in enumerate(items, 1):
        given = {k for k in ("type", "team_size") if isinstance(r, dict) and r.get(k) is not None}
        if fmt != MIXED or key != "rounds":
            if given:
                out.append(f"{key} {i}: only a mixed tournament's rounds have a type")
        elif "type" not in given:
            out.append(f"{key} {i}: a mixed tournament's round needs a type: {TYPES_TEXT}")
        elif r["type"] == RANDOM_TEAMS and (n % r["team_size"] or n < SIDES_MIN * r["team_size"]):
            out.append(f"{key} {i}: team_size {r['team_size']} doesn't split {n} participants into two or more teams")
        if round_type(fmt, r) == AGILITY and round_high_risk(r):
            out.append(f"{key} {i}: a course can't be high risk")
    return out


def _team_errors(teams: list) -> list[str]:
    """tournament_errors(): each team's and each member's messages ("teams 1: members 2: ...")."""
    out = []
    for i, t in enumerate(teams, 1):
        out += [f"teams {i}: {m}" for m in errors(TournamentTeam, t)]
        members = t.get("members") if isinstance(t, dict) else None
        if isinstance(members, list):
            for j, p in enumerate(members, 1):
                out += [f"teams {i}: members {j}: {m}" for m in errors(TournamentParticipant, p)]
    return out


def tournament_error(data: object) -> str | None:
    """Why a tournament file is malformed (tournament.load_tournament()), or None."""
    found = tournament_errors(data)
    return found[0] if found else None


# --------------------------------------------------------------------------- campaigns

PARTY_MIN, PARTY_MAX = 1, 6  # a campaign's party size
RESULTS = ("win", "lose")  # a step's result for the party, an ending's result
LATE = "late"  # a `next` option taken when an arc's step missed its deadline (arcs; never standalone)
NEXT_RESULTS = (*RESULTS, LATE)  # what a `next` option's `result` may say
ALWAYS = "always"  # a `sets` or `joins` rule that holds whatever the result
FATES = ("alive", "dead", "fled")  # what became of a step's preset, tested by a `sets` rule
PARTY_LOST = "party_lost"  # the built-in ending when nobody of the party is left alive
TOO_LATE = "too_late"  # the built-in ending of an arc whose late step has no `late` option (arcs)
FLAG = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)?")  # a flag: plain, or `<arc>.<flag>` / `world.<flag>` (arcs)


def _flag(v: object) -> object:
    """A flag name: snake_case, or two snake_case parts joined by a dot (an arc's flag, a world flag in an arc)."""
    if isinstance(v, str) and FLAG.fullmatch(v):
        return v
    fail("must be a flag: snake_case, or <arc>.<flag>")


Flag = Annotated[str, PlainValidator(_flag)]


class CampaignEntry(Strict):
    """A fighter a campaign names (its roster, a step's `joins`): a sheet (a path) or a common creature (an id)."""

    sheet: Text | None = None
    creature: Snake | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.sheet and self.creature:
            fail("give a sheet or a creature, not both", whole=True)
        if not self.sheet and not self.creature:
            fail("give a sheet or a creature", whole=True)
        return self


def _party_size(v: object) -> object:
    """A party's `size`: a whole number from PARTY_MIN to PARTY_MAX."""
    if type(v) is int and PARTY_MIN <= v <= PARTY_MAX:
        return v
    fail(f"must be a whole number from {PARTY_MIN} to {PARTY_MAX}")


class Party(Strict):
    """A campaign's party: how many fighters the player brings, and optionally the roster they are chosen from."""

    size: Annotated[int, BeforeValidator(_party_size)]
    roster: list[CampaignEntry] | None = None


def _fate(v: object) -> object:
    """A `sets` rule's `when`: "win", "lose", "always", or exactly one of {alive|dead|fled: preset id}."""
    if v in (*RESULTS, ALWAYS):
        return v
    if isinstance(v, dict) and len(v) == 1:
        ((k, pid),) = v.items()
        if k in FATES and isinstance(pid, str) and SNAKE.fullmatch(pid):
            return v
    fail('must be "win", "lose", "always", or one of {"alive" | "dead" | "fled": a preset id}')


def _join_when(v: object) -> object:
    """A `joins` entry's `when`: "win", "lose", "always", or {"flag": a flag}."""
    if v in (*RESULTS, ALWAYS):
        return v
    if isinstance(v, dict) and set(v) == {"flag"} and isinstance(v["flag"], str) and FLAG.fullmatch(v["flag"]):
        return v
    fail('must be "win", "lose", "always", or {"flag": a flag}')


class FlagRule(Strict):
    """A flag a step sets at its end, when `when` holds (the step's result, always, or a preset's fate)."""

    flag: Flag
    when: Annotated[object, PlainValidator(_fate)]


class Join(Strict):
    """A fighter who joins the party at a step's end, when `when` holds (default: a win)."""

    sheet: Text | None = None
    creature: Snake | None = None
    when: Annotated[object, PlainValidator(_join_when)] = "win"

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.sheet and self.creature:
            fail("give a sheet or a creature, not both", whole=True)
        if not self.sheet and not self.creature:
            fail("give a sheet or a creature", whole=True)
        return self


class NextOption(Strict):
    """A way on from a step: taken when its `result` (absent: either) matches, all `flags` are set, no `not_flags`."""

    result: Literal[NEXT_RESULTS] | None = None
    flags: list[Flag] = []
    not_flags: list[Flag] = []
    go: Snake


class Step(Strict):
    """A step of a campaign: a scenario fight, its texts, the flags it sets, who joins, and where it goes next."""

    id: Snake
    scenario: Text
    side: Side = None
    briefing: str | None = None
    win_text: str | None = None
    lose_text: str | None = None
    sets: list[FlagRule] = []
    joins: list[Join] = []
    next: Annotated[list[NextOption], AfterValidator(_not_empty)]
    deadline: Annotated[int, _at_least(1)] | None = None


class Ending(Strict):
    """How a campaign ends: its id, whether it is a win or a loss for the party, and its text."""

    id: Snake
    result: Literal[RESULTS]
    text: str


class Campaign(Strict):
    """A campaign (<setting>/campaigns/*.json; `_` keys are notes): a party through branching scenario steps."""

    name: Text
    briefing: str | None = None
    party: Party
    start: Snake
    steps: Annotated[list[Step], AfterValidator(_not_empty)]
    endings: list[Ending] = []


def campaign_errors(data: object) -> list[str]:
    """Every schema message for a campaign record (notes, `_`-prefixed keys, aside)."""
    if not isinstance(data, dict):
        return ["a campaign must be a JSON object"]
    return errors(Campaign, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})


# --------------------------------------------------------------------------- worlds

SIGHT_DEFAULT = 2  # the cells seen around the party on an overworld map without a `sight`


def _cell_xy(v: object) -> object:
    """A cell on an overworld map: [x, y], integers >= 0 (overworld maps have no levels)."""
    if not (isinstance(v, list) and len(v) == XY and all(type(n) is int and n >= 0 for n in v)):
        fail("must be [x, y], integers >= 0")
    return v


def _rect(v: object) -> object:
    """An entry's zone on an overworld map: [x1, y1, x2, y2], integers >= 0."""
    if not (isinstance(v, list) and len(v) == RECT and all(type(n) is int and n >= 0 for n in v)):
        fail("must be [x1, y1, x2, y2], integers >= 0")
    return v


def _turn(v: object) -> object:
    """A map's `turn`: the half-days one move turn takes, a whole number from 1."""
    if type(v) is int and v >= 1:
        return v
    fail("must be a whole number from 1 (the half-days one move turn takes)")


def _sight(v: object) -> object:
    """A map's `sight`: the cells seen around the party, a whole number from 0."""
    if type(v) is int and v >= 0:
        return v
    fail("must be a whole number from 0")


def _night_sight(v: object) -> object:
    """A map's `night_sight`: the cells seen at night, a whole number from 1 (the lint checks it against `sight`)."""
    if type(v) is int and v >= 1:
        return v
    fail("must be a whole number from 1")


CellXY = Annotated[list, PlainValidator(_cell_xy)]


class WorldLink(Strict):
    """Where an entry leads: a child map or a place, by id."""

    map: Snake | None = None
    place: Snake | None = None

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        if (self.map is None) == (self.place is None):
            fail('give {"map": id} or {"place": id}', whole=True)
        return self


class WorldEntry(Strict):
    """A zone of an overworld map that leads down to a child map or into a place."""

    id: Snake
    name: Text
    zone: Annotated[list, PlainValidator(_rect)]
    to: WorldLink
    arrive: CellXY | None = None


def _from_one(v: object) -> object:
    """A group's `count`, `pace`, `sight` or `respawn`: a whole number from 1."""
    if type(v) is int and v >= 1:
        return v
    fail("must be a whole number from 1")


FromOne = Annotated[int, PlainValidator(_from_one)]
GROUP_PACE = 2  # a group's cells per map turn without a `pace`
GROUP_TIMES = ("day", "night")  # a group's `when`


class WorldGroup(Strict):
    """A roaming group of an overworld map: tokens that walk their home zone and start their fight on a touch."""

    id: Snake
    name: Text
    scenario: Text
    home: Annotated[list, PlainValidator(_rect)]
    at: CellXY | None = None
    count: FromOne = 1
    pace: FromOne = GROUP_PACE
    sight: FromOne | None = None
    chase: bool = True
    when: Literal[GROUP_TIMES] | None = None
    respawn: FromOne | None = None


class WorldMap(Strict):
    """An overworld map of a world: a map file, how long one move turn takes, how far the party sees, its entries."""

    id: Snake
    map: Text
    turn: Annotated[int, PlainValidator(_turn)]
    sight: Annotated[int, PlainValidator(_sight)] = SIGHT_DEFAULT
    night_sight: Annotated[int, PlainValidator(_night_sight)] | None = None
    entries: list[WorldEntry] = []
    groups: list[WorldGroup] = []


class Place(Strict):
    """A place of a world: a scenario fight the party enters from an entry."""

    id: Snake
    name: Text
    scenario: Text
    side: Side = None
    briefing: str | None = None
    win_text: str | None = None
    lose_text: str | None = None
    once: bool = True
    done_text: str | None = None
    peace: bool = False


class WorldStart(Strict):
    """Where a chronicle starts: a map id and a cell on it."""

    map: Snake
    at: CellXY


def _road_turn(v: object) -> object:
    """A road's `turn`: the half-days the crossing takes, a whole number from 0."""
    if type(v) is int and v >= 0:
        return v
    fail("must be a whole number from 0 (the half-days the crossing takes)")


def _risk_digit(v: object) -> object:
    """A road's `risk`: a digit 0 to 9 (ten times it in percent)."""
    if type(v) is int and 0 <= v <= RISK_MAX:
        return v
    fail("must be a digit, 0 to 9")


def _two_ends(v: list) -> list:
    """A road's `ends`: exactly two."""
    if len(v) != ROAD_ENDS:
        fail("must be exactly two ends")
    return v


RISK_MAX = 9  # the highest risk digit
ROAD_ENDS = 2  # a road has two ends


class RoadEnd(Strict):
    """One end of a road: a map id, the zone to stand in to take it, the cell to land on coming from the other end."""

    map: Snake
    zone: Annotated[list, PlainValidator(_rect)]
    arrive: CellXY


class Road(Strict):
    """A road between two maps of a world that need not be parent and child, taken both ways."""

    id: Snake
    name: Text
    ends: Annotated[list[RoadEnd], AfterValidator(_two_ends)]
    turn: Annotated[int, PlainValidator(_road_turn)] = 0
    risk: Annotated[int, PlainValidator(_risk_digit)] = 0
    encounters: list[EncounterEntry] = []


# --------------------------------------------------------------------------- npcs, dialogue, shops (npcs-and-shops)

EFFECT_KINDS = ("set_flag", "give", "take", "trade", "join", "start_fight", "reveal_place", "end", "start_arc")
EFFECT_ARGS = {"set_flag": ("flag",), "give": ("object",), "reveal_place": ("place",), "start_arc": ("arc",)}
MARKUP_DEFAULT, DISCOUNT_DEFAULT, HAGGLE_DC_DEFAULT = 1.5, 0.5, 8
SHOP_DAY, SHOP_NIGHT, SHOP_ALWAYS = "day", "night", "always"  # a shop's `hours` (night-that-matters)
SHOP_HOURS = (SHOP_DAY, SHOP_NIGHT, SHOP_ALWAYS)


def _number_from(low: float, high: float | None = None) -> PlainValidator:
    """A number (an int or a float, not a boolean) from `low` (to `high`)."""

    def check(v: object) -> object:
        if not (type(v) in (int, float) and v >= low and (high is None or v <= high)):
            fail(f"must be a number from {low:g}" + (f" to {high:g}" if high is not None else ""))
        return v

    return PlainValidator(check)


class DialogueEffect(Strict):
    """What a dialogue choice does (`effect`, one of EFFECT_KINDS), with the arguments its kind takes."""

    effect: Literal[EFFECT_KINDS]
    flag: Flag | None = None
    object: Text | None = None
    count: Annotated[int, _at_least(1)] | None = None
    money: Annotated[int, _at_least(1)] | None = None
    place: Snake | None = None
    arc: Snake | None = None

    @model_validator(mode="after")
    def _args(self) -> Self:
        for key in EFFECT_ARGS.get(self.effect, ()):
            if getattr(self, key) is None:
                fail(f"effects: {self.effect} needs '{key}'", whole=True)
        if self.effect == "take" and (self.object is None) == (self.money is None):
            fail("effects: take needs 'object' or 'money'", whole=True)
        return self


class ItemNeed(Strict):
    """An item a choice needs the talking fighter to carry."""

    object: Text
    count: Annotated[int, _at_least(1)] = 1


class ChoiceNeeds(Strict):
    """What a dialogue choice needs: world flags set and not set (else hidden), items and money (else greyed)."""

    flags: list[Flag] = []
    not_flags: list[Flag] = []
    items: list[ItemNeed] = []
    money: Annotated[int, _at_least(1)] | None = None


class DialogueChoice(Strict):
    """One answer in a dialogue node: its text, what it needs, its effects and the node it goes to (none: the end)."""

    text: Text
    needs: ChoiceNeeds | None = None
    effects: list[DialogueEffect] = []
    go: Snake | None = None


class DialogueNode(Strict):
    """A node of a dialogue: the NPC's line and the player's choices."""

    id: Snake
    line: str = ""
    choices: list[DialogueChoice] = []


class Dialogue(Strict):
    """An NPC's dialogue tree: the node a talk starts at and the nodes."""

    start: Snake
    nodes: Annotated[list[DialogueNode], AfterValidator(_not_empty)]


class StockEntry(Strict):
    """An object a shop sells: how many, and whether they come back every day (`daily`)."""

    object: Text
    count: Annotated[int, _at_least(1)]
    daily: bool = False


class Shop(Strict):
    """A shopkeeper's prices, money, stock and how hard they haggle."""

    markup: Annotated[float, _number_from(1)] = MARKUP_DEFAULT
    discount: Annotated[float, _number_from(0, 1)] = DISCOUNT_DEFAULT
    money: Annotated[int, _at_least(0)] = 0
    stock: list[StockEntry] = []
    haggle_dc: Annotated[int, _at_least(0)] = HAGGLE_DC_DEFAULT
    hours: Literal[SHOP_HOURS] = SHOP_DAY


class NpcHome(Strict):
    """Where an NPC lives: a place, and either the preset it stands in for or its own cell and side."""

    place: Snake
    preset: Snake | None = None
    at: CellXY | None = None
    side: Side = None

    @model_validator(mode="after")
    def _preset_or_cell(self) -> Self:
        if self.preset is not None and (self.at is not None or self.side is not None):
            fail("home: a preset, or a cell and a side, not both", whole=True)
        if self.preset is None and (self.at is None or self.side is None):
            fail('home: give {"place", "preset"} or {"place", "at", "side"}', whole=True)
        return self


class Npc(Strict):
    """A person of a world: who they are, where they live, what they say and sell."""

    id: Snake
    name: Text
    sheet: Text | None = None
    creature: Snake | None = None
    home: NpcHome
    pronoun: Literal[PRONOUNS] | None = None
    attitude: Attitude | None = None
    dialogue: Dialogue | None = None
    shop: Shop | None = None
    night: Literal[NIGHT_PRESENCE] | None = None

    @model_validator(mode="after")
    def _sheet_or_creature(self) -> Self:
        if (self.sheet is None) == (self.creature is None):
            fail(f"npcs: {self.id}: a 'sheet' or a 'creature', one of them", whole=True)
        return self


def _unique_npcs(v: list) -> list:
    """A world's NPC ids are unique."""
    ids = [n.id for n in v]
    for i in dict.fromkeys(ids):
        if ids.count(i) > 1:
            fail(f"npcs: duplicate id {i!r}", whole=True)
    return v


ARC_STARTS = ("talk", "begin")  # an arc's `start` as a word; else {"flag": name} or {"enter": place id}


def _arc_start(v: object) -> object:
    """An arc's `start`: "talk", "begin", {"flag": a flag} or {"enter": a place id}."""
    if v in ARC_STARTS:
        return v
    if isinstance(v, dict) and len(v) == 1:
        ((k, x),) = v.items()
        if k == "flag" and isinstance(x, str) and FLAG.fullmatch(x):
            return v
        if k == "enter" and isinstance(x, str) and SNAKE.fullmatch(x):
            return v
    fail('must be "talk", "begin", {"flag": a flag} or {"enter": a place id}')


def _arc_places(v: object) -> object:
    """An arc's `places`: an object mapping step ids to place ids (snake_case both)."""
    if isinstance(v, dict) and all(isinstance(x, str) and SNAKE.fullmatch(x) for x in v.values()):
        return v
    fail("must map each step id to a place id")


class Arc(Strict):
    """A story of a world (arcs): a campaign file whose steps happen at the world's places, and how it starts."""

    id: Snake
    campaign: Text
    start: Annotated[object, PlainValidator(_arc_start)] = "talk"
    places: Annotated[dict, PlainValidator(_arc_places)]


class World(Strict):
    """A world (<setting>/worlds/*.json; `_` keys are notes): a tree of overworld maps and the places on them."""

    name: Text
    briefing: str | None = None
    party: Party
    start: WorldStart
    maps: Annotated[list[WorldMap], AfterValidator(_not_empty)]
    places: list[Place] = []
    roads: list[Road] = []
    npcs: Annotated[list[Npc], AfterValidator(_unique_npcs)] = []
    arcs: list[Arc] = []


def world_errors(data: object) -> list[str]:
    """Every schema message for a world record (notes, `_`-prefixed keys, aside)."""
    if not isinstance(data, dict):
        return ["a world must be a JSON object"]
    return errors(World, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})


ACTION_FIELDS = frozenset(Action.model_fields)
REQUIRES_FIELDS = frozenset(Requires.model_fields)
ROLL_FIELDS = frozenset(RollParams.model_fields)
STEP_KINDS = tuple(STEP_MODELS)
STEP_FIELDS = {kind: frozenset(m.model_fields) - {"step"} for kind, m in STEP_MODELS.items()}  # `min_margin` included
HOLD_FIELDS = frozenset(Hold.model_fields)
PASS_OUT_FIELDS = frozenset(PassOut.model_fields)
RESIST_FIELDS = frozenset(Resist.model_fields)
CREATURE_FIELDS = frozenset(CreatureTemplate.model_fields)
STATUS_FIELDS = frozenset(Status.model_fields) - {"position", "pack", "worn"}  # the keys every status has
MAP_FIELDS = frozenset(Map.model_fields)
LEGEND_FIELDS = frozenset(LegendEntry.model_fields)
EFFECT_FIELDS = frozenset(CellEffect.model_fields)
TILESET_FIELDS = frozenset(Tileset.model_fields)
TILE_FIELDS = frozenset(Tile.model_fields)
SCENARIO_FIELDS = frozenset(Scenario.model_fields)
SCENARIO_FIGHTER_FIELDS = frozenset(ScenarioFighter.model_fields)
SLOT_FIELDS = frozenset(Slot.model_fields)
OBJECTIVE_FIELDS = frozenset(Objective.model_fields)
WAVE_FIELDS = frozenset(Wave.model_fields)
TRIGGER_FIELDS = frozenset(Trigger.model_fields)
WAVE_FIGHTER_FIELDS = frozenset(WaveFighter.model_fields)
TOURNAMENT_FIELDS = frozenset(Tournament.model_fields)
PARTICIPANT_FIELDS = frozenset(TournamentParticipant.model_fields)
TEAM_FIELDS = frozenset(TournamentTeam.model_fields)
ROUND_FIELDS = frozenset(TournamentRound.model_fields)
CAMPAIGN_FIELDS = frozenset(Campaign.model_fields)
PARTY_FIELDS = frozenset(Party.model_fields)
CAMPAIGN_ENTRY_FIELDS = frozenset(CampaignEntry.model_fields)
STEP_FIELDS_CAMPAIGN = frozenset(Step.model_fields)
FLAG_RULE_FIELDS = frozenset(FlagRule.model_fields)
JOIN_FIELDS = frozenset(Join.model_fields)
NEXT_FIELDS = frozenset(NextOption.model_fields)
ENDING_FIELDS = frozenset(Ending.model_fields)
WORLD_FIELDS = frozenset(World.model_fields)
WORLD_START_FIELDS = frozenset(WorldStart.model_fields)
WORLD_MAP_FIELDS = frozenset(WorldMap.model_fields)
WORLD_ENTRY_FIELDS = frozenset(WorldEntry.model_fields)
PLACE_FIELDS = frozenset(Place.model_fields)
ROAD_FIELDS = frozenset(Road.model_fields)
ROAD_END_FIELDS = frozenset(RoadEnd.model_fields)
GROUP_FIELDS = frozenset(WorldGroup.model_fields)
NPC_FIELDS = frozenset(Npc.model_fields)
NPC_HOME_FIELDS = frozenset(NpcHome.model_fields)
SHOP_FIELDS = frozenset(Shop.model_fields)
STOCK_FIELDS = frozenset(StockEntry.model_fields)
DIALOGUE_FIELDS = frozenset(Dialogue.model_fields)
NODE_FIELDS = frozenset(DialogueNode.model_fields)
CHOICE_FIELDS = frozenset(DialogueChoice.model_fields)
NEEDS_FIELDS = frozenset(ChoiceNeeds.model_fields)
DIALOGUE_EFFECT_FIELDS = frozenset(DialogueEffect.model_fields)
ARC_FIELDS = frozenset(Arc.model_fields)


# --------------------------------------------------------------------------- messages

GENERIC = {
    "int_type": "must be an integer",
    "bool_type": "must be true or false",
    "string_type": "must be a string",
    "list_type": "must be a list",
    "dict_type": "must be an object",
    "model_type": "must be an object",
    "model_attributes_type": "must be an object",
    "too_short": "must not be empty",
}


def where(loc: tuple) -> tuple[str, bool]:
    """A pydantic location as the project writes it.

    `requires.min_stat`, or `on_hit` for an entry of that list (the index is left out). The flag says whether the
    location pointed into a list.
    """
    parts, in_list = [], False
    for p in loc:
        if isinstance(p, int):
            in_list = True
            continue
        parts.append(str(p))
    return ".".join(parts), in_list


def step_place(loc: tuple) -> tuple[str, tuple] | None:
    """A location inside an effect step list: ("on_hit[1] push", what is left of the location), else None."""
    name, idx, *rest = loc if len(loc) > 1 else (None, None)
    if name in STEP_LISTS and isinstance(idx, int):
        if rest and isinstance(rest[0], str) and rest[0] in STEP_MODELS:
            return f"{name}[{idx}] {rest[0]}", tuple(rest[1:])
        return f"{name}[{idx}]", tuple(rest)
    return None


def step_message(e: dict, prefix: str, rest: tuple) -> str:
    """One pydantic error inside an effect step, with the list, index and step type in front."""
    kind = e["type"]
    name, _ = where(rest)
    if kind == "union_tag_invalid":
        return f"{prefix}: unknown step {e['ctx']['tag']!r}"
    if kind == "union_tag_not_found":
        return f"{prefix}: missing 'step'"
    if kind == "missing":
        return f"{prefix}: missing '{name}'"
    if kind == "whole":
        return e["msg"]
    if kind == "house":
        text = e["msg"]
    elif kind == "literal_error":
        text = f"must be {e['ctx']['expected']}"
    elif kind in ("greater_than_equal", "less_than_equal"):
        text = f"must be an integer {'>=' if kind == 'greater_than_equal' else '<='} {next(iter(e['ctx'].values()))}"
    else:
        text = GENERIC.get(kind, e["msg"])
    if not name:
        return f"{prefix}: {text}"
    return f"{prefix}: {name} {text}" if text.startswith("must") else f"{prefix}: {text}"


def message(e: dict) -> str:
    """One pydantic error as a project message."""
    kind, loc = e["type"], e["loc"]
    if place := step_place(loc):
        return step_message(e, *place)
    name, in_list = where(loc)
    if kind == "missing":
        return f"missing '{name}'"
    if kind == "whole":
        return e["msg"]
    if kind == "house":
        text = e["msg"]
    elif kind == "literal_error":
        text = f"must be {e['ctx']['expected']}"
    elif kind in ("greater_than_equal", "less_than_equal"):
        text = f"must be an integer {'>=' if kind == 'greater_than_equal' else '<='} {next(iter(e['ctx'].values()))}"
    else:
        text = GENERIC.get(kind, e["msg"])
    if not name:
        return text
    return f"{name}: {text}" if in_list or not text.startswith("must") else f"{name} {text}"


def messages(err: ValidationError) -> list[str]:
    """Every error, in the order pydantic reports them; unknown keys are grouped per object.

    ("unknown fields ['zap']", "unknown requires keys ['x']").
    """
    out, unknown = [], {}
    for e in err.errors():
        if e["type"] != "extra_forbidden":
            out.append(message(e))
            continue
        place = step_place(e["loc"][:-1])
        parent = (place[0] + (f".{where(place[1])[0]}" if place[1] else "")) if place else where(e["loc"][:-1])[0]
        if parent not in unknown:
            unknown[parent] = []
            out.append(unknown[parent])  # filled in place by the next unknown keys of the same object
        unknown[parent].append(str(e["loc"][-1]))
    by_list = {id(keys): parent for parent, keys in unknown.items()}
    return [
        m
        if isinstance(m, str)
        else f"{by_list[id(m)]}: unknown keys {sorted(m)}"
        if "[" in by_list[id(m)]
        else f"unknown {by_list[id(m)]} keys {sorted(m)}"
        if by_list[id(m)]
        else f"unknown fields {sorted(m)}"
        for m in out
    ]


def errors(model: type[BaseModel], data: object) -> list[str]:
    """Every message `model` gives for `data`, none when it validates."""
    try:
        model.model_validate(data)
    except ValidationError as err:
        return messages(err)
    return []


def action_errors(a: dict) -> list[str]:
    """Everything that makes the engine refuse or crash on action `a` (balance.engine_errors())."""
    if not isinstance(a, dict):
        return ["an action must be an object"]
    return errors(Action, {k: v for k, v in a.items() if k != "source"})


def action_condition_error(a: dict) -> str | None:
    """The first thing loading rejects in action `a` (resolve.check_action_conditions()), or None."""
    found = errors(LooseAction, a)
    return found[0] if found else None


def first(model: type[BaseModel], data: object) -> str | None:
    """The first message `model` gives for `data`, or None."""
    found = errors(model, data)
    return found[0] if found else None


def check_object(o: object, *, template: bool = False) -> str | None:
    """Why object `o` is malformed (resolve.check_object()), or None. A template (common/objects/) has no cell."""
    if template and isinstance(o, dict) and "at" in o:
        return "templates can't have 'at'"
    return first(GameObject, o) if isinstance(o, dict) else "object needs a name"


def check_creature(t: dict) -> str | None:
    """Why a creature template is malformed (resolve.check_creature()), or None."""
    return first(CreatureTemplate, t)


def check_finisher(f: dict) -> str | None:
    """Why a common finisher is malformed (resolve.common_finishers()), or None."""
    return first(CommonFinisher, {k: v for k, v in f.items() if not k.startswith("_")})


def map_error(data: object) -> str | None:
    """Why a map file is malformed (resolve.load_map()), or None."""
    return first(Map, data) if isinstance(data, dict) else "a map must be a JSON object"


def load_error(data: object) -> str | None:
    """Why resolve.load() refuses a sheet, or None."""
    return first(LoadSheet, data) if isinstance(data, dict) else "a sheet must be a JSON object"


def sheet_errors(c: dict) -> list[str]:
    """What the editor refuses to save in a sheet (balance.lint_sheet()), the actions' content aside."""
    return errors(Sheet, c)


def stats_errors(stats: object) -> list[str]:
    """The exact-stats check alone (the editor's header line)."""
    try:
        _stats(exact=True)(stats)
    except PydanticCustomError as e:
        return [e.message()]
    return []


# --------------------------------------------------------------------------- settings


class Currency(Strict):
    """A setting's money words: `one` for one, `many` for more ("dollar", "dollars")."""

    one: Text
    many: Text


class SettingFile(Strict):
    """A setting's `setting.json` (data/settings/<id>/; `_`-prefixed keys are notes).

    Its display name, the setting it extends (another setting's id, its folder name), the inherited items it hides
    (`<kind>/<key>`, settings.KINDS), its currency ({one, many}) and the narrator's finisher chance (a percent).
    """

    name: Text
    extends: Text | None = None
    hide: list[Text] = []
    currency: Currency | None = None
    finisher_chance: Annotated[float, _number(0, 100)] | None = None


SETTING_FIELDS = frozenset(SettingFile.model_fields)


def setting_errors(data: object) -> list[str]:
    """Every reason a `setting.json` is malformed (settings.load_settings()), none when it is fine."""
    if not isinstance(data, dict):
        return ["a setting file must be a JSON object"]
    return errors(SettingFile, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})


class Eye(Strict):
    """A lighting's `eye`: how the web client's exposure adapts to a dark map (lighting-config)."""

    key: Annotated[float, _number(0, 1, above=True, below=True)] = Field(
        None, description="The mean brightness the eye adapts to show: higher, a brighter picture (above 0, below 1)."
    )
    min: Annotated[float, _number(0, EXPOSURE_MAX, above=True)] = Field(
        None, description="The eye's narrowest opening (above 0, at most max): how far a bright scene is dimmed."
    )
    max: Annotated[float, _number(0, EXPOSURE_MAX, above=True)] = Field(
        None, description=f"The eye's widest opening (at most {EXPOSURE_MAX}): how far a dark scene is brightened."
    )
    open_s: Annotated[float, _number(0, EYE_TIME_MAX, above=True)] = Field(
        None, description=f"Seconds the eye takes to open up to a darker scene (above 0, at most {EYE_TIME_MAX})."
    )
    close_s: Annotated[float, _number(0, EYE_TIME_MAX, above=True)] = Field(
        None, description=f"Seconds the eye takes to close down at a flash (above 0, at most {EYE_TIME_MAX})."
    )

    @model_validator(mode="after")
    def _limits(self) -> Self:
        if self.min is not None and self.max is not None and self.min > self.max:
            fail("eye.max must not be below eye.min", whole=True)
        return self


class Lighting(Strict):
    """A setting's `lighting.json` (lighting-config): the web light's look; every key optional, `_` keys are notes.

    The rules' light model (who is lit) is fights.engine.light's, not this file's.
    """

    eye: Eye = Field(None, description="The eye: `key`, `min`, `max`, `open_s`, `close_s`.")
    ambient: Annotated[float, _number(0, 1)] = Field(
        None, description="How bright a dark map is where no light reaches: 0 black, 1 not darkened (0 to 1)."
    )
    glow: Annotated[float, _number(0, 1)] = Field(
        None, description="How strongly lights glow over the map, in their colour (0 to 1)."
    )
    tint: Annotated[float, _number(0, 1)] = Field(
        None, description="How much a light's colour tints the cells it lights: 0 white light, 1 its full hue (0 to 1)."
    )
    effects: EffectLight = Field(
        None,
        description="How an action's flames light the map, unless the action's own `light` says: `brightness`, "
        "`color`, `radius`.",
    )


LIGHTING_FIELDS = (  # every key of a lighting.json, dotted (the manual's lighting-fields)
    *(f"eye.{k}" for k in Eye.model_fields),
    *(k for k in Lighting.model_fields if k not in {"eye", "effects"}),
    *(f"effects.{k}" for k in EffectLight.model_fields),
)


def lighting_field(name: str) -> str:
    """A dotted lighting.json key's description (LIGHTING_FIELDS)."""
    head, _, rest = name.partition(".")
    model = {"eye": Eye, "effects": EffectLight}.get(head) if rest else Lighting
    return str(model.model_fields[rest or head].description)  # type: ignore[union-attr]


def lighting_errors(data: object) -> list[str]:
    """Every reason a `lighting.json` is malformed (settings.read_lighting()), none when it is fine."""
    if not isinstance(data, dict):
        return ["a lighting file must be a JSON object"]
    return errors(Lighting, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})
