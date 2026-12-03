"""A form field's value in and out of its components, free of widgets.

What `FieldRow.read()`, `write()` and `canon()` did on Textual's widgets, done on plain values.

A field's components are named: `VALUE` for a kind with one (a text or integer field, a tick, a choice); a stat, a
distance or a key for the small boxes (`minstat`, `rangemod`, `keyed`); `min` / `max` for a span; `hp`, `stat`, `dc`
for a hurt; a choice for each tick of a `multi`. A component's value is the text of a field, a tick's bool, or a
choice's value (`BLANK`: nothing picked). `to_parts()` gives a record's value as `Parts` (the components' values, the
options a choice needs beyond the field's own, a pack's personal objects, a holding's own object); `from_parts()`
reads them back (None: the field is absent; ValueError while a number or a pack's object is half typed); `canon()` is
what `from_parts(to_parts(v))` gives, so equal to the read value means nothing changed. `FieldRow` is built on these.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.present.editor.fields import CUSTOM, RANGE_KEYS, STAT_SPECS, common_object, holding_options

if TYPE_CHECKING:
    from fights.present.editor.fields import Field

VALUE = "value"  # the component of a kind that has one
BLANK = ""  # a choice with nothing picked (kit.BLANK)
MEDIUM = "medium"  # the size that is never written (the default)
TICKS = frozenset({"bool", "toggle", "flag"})
TEXTS = frozenset({"text", "id", "dice", "csv", "anygroups", "pack", "parts", "json"})
CHOICES = frozenset({"enum", "stat"})
SMALL = frozenset({"minstat", "rangemod", "keyed"})
CONDS = frozenset({"conds", "gives"})
PLACEHOLDERS = {
    "dice": "none (e.g. 1d6)",
    "csv": "none (e.g. back_off, flee)",
    "anygroups": "none (e.g. prone+dazed, unconscious)",
    "pack": "nothing (e.g. bandage, pocket knife)",
    "parts": "none (e.g. 1d4 fire)",
    "json": "none (a JSON list of records)",
}
HURT_STAT = "stat"  # a hurt's check: the stat (its HP and dc are `hp` and `dc`)
SPAN_ENDS = ("min", "max")


@dataclass
class Parts:
    """A field's components' values, and what its widgets keep beside them.

    `extra`: options a choice offers beyond the field's own, as (label, value) (an unusual stat spec kept, a
    personal object held); `own`: a pack's personal objects by name; `custom`: a holding's personal object.
    """

    values: dict[str, object] = field(default_factory=dict)
    extra: tuple[tuple[str, str], ...] = ()
    own: dict[str, dict] = field(default_factory=dict)
    custom: dict | None = None


def placeholder(f: Field) -> str:
    """The placeholder of a text field of kind `f.kind`."""
    return PLACEHOLDERS.get(f.kind, "none")


def small_keys(f: Field) -> tuple[str, ...]:
    """The small boxes of a `minstat`, `rangemod` or `keyed` field: a stat, a distance or a key each."""
    if f.kind == "keyed":
        return tuple(f.choices)
    return tuple(R.STATS) if f.kind == "minstat" else RANGE_KEYS


def choice_options(f: Field) -> list[tuple[str, str]]:
    """A choice field's own options, as (label, value)."""
    return [(c, c) for c in f.choices]


# ---------------------------------------------------------------------- in: a record's value as parts


def to_parts(f: Field, v: object, templates: list[dict] | None = None) -> Parts:  # noqa: PLR0911  one per kind
    """Value `v` (None: the field is absent) as `f`'s components show it (FieldRow.write()).

    `templates`: the common objects a holding or a pack is read against (None: the common pool).
    """
    k = f.kind
    if k in {"bool", "toggle"}:
        return Parts({VALUE: bool(v)})
    if k == "flag":
        return Parts({VALUE: bool(f.default if v is None else v)})
    if k == "holding":
        return holding_parts(v, templates)
    if k == "hurt":
        return hurt_parts(v)
    if k == "pack":
        return pack_parts(v, templates)
    if k == "size":
        return Parts({VALUE: v if v in f.choices else MEDIUM})
    if k == "span":
        ends = v if isinstance(v, dict) else {}
        return Parts({end: ends[end] if ends.get(end) in f.choices else BLANK for end in SPAN_ENDS})
    if k == "multi":
        vals = [v] if isinstance(v, str) else list(v or [])
        return Parts({c: c in vals for c in f.choices})
    if k in CONDS:
        return Parts({VALUE: copy.deepcopy(v)})
    if k in CHOICES:
        return choice_parts(f, v)
    if k in SMALL:
        rec = v if isinstance(v, dict) else {}
        return Parts({key: str(rec.get(key, "")) for key in small_keys(f)})
    return Parts({VALUE: text_of(k, v)})


def text_of(k: str, v: object) -> str:
    """A typed kind's value as its field's text."""
    if k == "csv":
        return ", ".join(v or [])  # type: ignore[arg-type]
    if k == "anygroups":
        return ", ".join(g if isinstance(g, str) else "+".join(g) for g in v or [])  # type: ignore[union-attr]
    if k == "parts":
        return ", ".join(f"{x.get('dice', '')} {x.get('type', '')}".strip() for x in v or [])  # type: ignore[union-attr]
    if k == "json":
        return json.dumps(v, ensure_ascii=False) if v else ""
    return "" if v is None else str(v)


def choice_parts(f: Field, v: object) -> Parts:
    """An enum or stat: its value picked; an unusual one (a three-way stat spec) offered as an extra option."""
    if v is None:
        return Parts({VALUE: BLANK})
    extra = () if v in f.choices else ((str(v), v),)
    return Parts({VALUE: v}, extra=extra)  # type: ignore[arg-type]


def holding_parts(v: object, templates: list[dict] | None) -> Parts:
    """A holding: none, a common object by name, or a personal object kept as an option of its own."""
    if not isinstance(v, dict):
        return Parts({VALUE: BLANK})
    if v == common_object(v.get("name", ""), templates):
        return Parts({VALUE: v["name"]})
    return Parts({VALUE: CUSTOM}, extra=((f"{v.get('name', '?')} (own object)", CUSTOM),), custom=copy.deepcopy(v))


def hurt_parts(v: object) -> Parts:
    """A hurt: its HP, and the check's stat and dc."""
    rec = v if isinstance(v, dict) else {"hp": v} if v is not None else {}
    chk = rec.get("check") or {}
    stat = chk.get("stat")
    extra = () if stat is None or stat in STAT_SPECS else ((str(stat), stat),)
    values = {"hp": "" if rec.get("hp") is None else str(rec["hp"]), HURT_STAT: BLANK if stat is None else stat}
    values["dc"] = str(chk.get("dc", ""))
    return Parts(values, extra=extra)


def pack_parts(v: object, templates: list[dict] | None) -> Parts:
    """A pack: its objects' names; the personal ones among them kept by name."""
    items = [o for o in v or [] if isinstance(o, dict)]  # type: ignore[union-attr]
    own = {o.get("name", "?"): copy.deepcopy(o) for o in items if o != common_object(o.get("name", ""), templates)}
    return Parts({VALUE: ", ".join(str(o.get("name", "?")) for o in items)}, own=own)


# ---------------------------------------------------------------------- out: the parts as the record's value


def from_parts(f: Field, parts: Parts, templates: list[dict] | None = None) -> object:  # noqa: PLR0911  one per kind
    """The components' values as the record's value (FieldRow.read()): None when the field is absent.

    Raises ValueError while a number is half typed ("-") or a pack names an object that isn't one (yet).
    """
    k, vals = f.kind, parts.values
    if k in {"bool", "toggle"}:
        return True if vals.get(VALUE) else None
    if k == "flag":
        return bool(vals.get(VALUE))
    if k == "holding":
        picked = vals.get(VALUE, BLANK)
        if picked == BLANK:
            return None
        return copy.deepcopy(parts.custom) if picked == CUSTOM else common_object(str(picked), templates)
    if k == "multi":
        return [c for c in f.choices if vals.get(c)] or None
    if k in CONDS:
        return vals.get(VALUE) or None
    if k == "hurt":
        return hurt_value(vals)
    if k in {"enum", "stat", "size"}:
        picked = vals.get(VALUE, BLANK)
        return None if picked == BLANK or (k == "size" and picked == MEDIUM) else picked
    if k == "span":
        return {end: vals[end] for end in SPAN_ENDS if vals.get(end, BLANK) != BLANK} or None
    if k in SMALL:
        out = {key: int(str(vals[key])) for key in small_keys(f) if str(vals.get(key, "")).strip()}
        return out or None
    raw = str(vals.get(VALUE, ""))
    if k == "pack":
        return pack_value(raw, parts.own, templates)
    v = typed_value(k, raw)
    return None if k == "int" and f.default is not None and v == f.default else v  # the default: no key


def hurt_value(vals: dict[str, object]) -> object:
    """A hurt's value: the HP (None when empty), or {hp, check} with a stat and a dc."""
    hp = str(vals.get("hp", "")).strip()
    if not hp:
        return None
    stat, dc = vals.get(HURT_STAT, BLANK), str(vals.get("dc", "")).strip()
    if stat == BLANK or not dc:
        return int(hp)
    return {"hp": int(hp), "check": {"stat": stat, "dc": int(dc)}}


def pack_value(raw: str, own: dict[str, dict], templates: list[dict] | None) -> list | None:
    """A pack's value: each name a personal object of the pack or a common one (ValueError: unknown yet)."""
    out = []
    for name in (x.strip() for x in raw.split(",")):
        if not name:
            continue
        o = copy.deepcopy(own[name]) if name in own else common_object(name, templates)
        if o is None:
            raise ValueError(name)  # not an object's name (yet)
        out.append(o)
    return out or None


def typed_value(k: str, raw: str) -> object:
    """A typed kind's text `raw` as an int, a list, groups, or the text itself."""
    if k == "int":
        return int(raw) if raw.strip() else None  # ValueError on "-": not a value yet
    if k == "csv":
        return [x.strip() for x in raw.split(",") if x.strip()] or None
    if k == "anygroups":
        groups = []
        for g in raw.split(","):
            parts = [p.strip() for p in g.split("+") if p.strip()]
            if parts:
                groups.append(parts[0] if len(parts) == 1 else parts)
        return groups or None
    if k == "parts":
        return parts_value(raw)
    if k == "json":
        return json_list(raw)
    return raw if raw.strip() else None


def json_list(raw: str) -> list | dict | None:
    """A list of records (traits) or one record (a split) typed as JSON: None when empty.

    ValueError while it is neither (yet).
    """
    if not raw.strip():
        return None
    v = json.loads(raw)  # a json.JSONDecodeError is a ValueError: half typed
    if not isinstance(v, (list, dict)):
        msg = "not a list or a record"
        raise ValueError(msg)
    return v or None


def parts_value(raw: str) -> list | None:
    """Extra damage parts typed as "1d4 fire, 1d6 poison" (ValueError while one names no damage type yet)."""
    out = []
    for bit in (x.strip() for x in raw.split(",")):
        if not bit:
            continue
        dice, _, kind = bit.partition(" ")
        if kind.strip() not in R.DAMAGE_TYPES:
            raise ValueError(bit)
        out.append({"dice": dice, "type": kind.strip()})
    return out or None


# ---------------------------------------------------------------------- canon


def canon(f: Field, v: object) -> object:  # noqa: PLR0911  one per kind
    """What the field reads back after showing `v`: equal to the value read means nothing changed."""
    k = f.kind
    if k == "flag":
        return bool(f.default if v is None else v)
    if v is None:
        return None
    if k == "size":
        return None if v == MEDIUM else v
    if k in {"minstat", "rangemod", "span", "keyed"}:
        return dict(v) or None if isinstance(v, dict) else v
    if k in {"bool", "toggle"}:
        return True if v else None
    if k == "multi":
        vals = [v] if isinstance(v, str) else list(v)  # type: ignore[call-overload]
        return [c for c in f.choices if c in vals] or None
    if k in CONDS:
        out = [e["cond"] if isinstance(e, dict) and set(e) == {"cond"} else e for e in v]  # type: ignore[attr-defined]
        return out or None
    if k == "anygroups":
        return [g[0] if isinstance(g, list) and len(g) == 1 else g for g in v] or None  # type: ignore[attr-defined]
    if k == "json" and isinstance(v, dict):  # one record (a split)
        return dict(v) or None
    if k in {"pack", "parts", "json"}:
        return list(v) or None  # type: ignore[call-overload]
    if k in {"text", "id", "dice"}:
        return v if str(v).strip() else None
    return None if k == "int" and f.default is not None and v == f.default else v


def holding_choices(parts: Parts, templates: list[dict] | None = None) -> list[tuple[str, str]]:
    """The options a holding field offers for `parts`: the common objects, then its own object if it holds one."""
    return [*holding_options(templates), *parts.extra]


# ---------------------------------------------------------------------- a condition list's rows

COND_KEYS = ("cond", "min_margin", "turns", "stat", "dc")  # a condition row's components


@dataclass
class CondRowParts:
    """One row of a condition list (`conds`, `gives`): its components' values and the choices its selects offer.

    `cond` and `stat` are choices (`BLANK`: none), `min_margin`, `turns` and `dc` texts; `cond_options` and
    `stat_options` are (label, value), an unusual value kept as an extra option.
    """

    values: dict[str, str]
    cond_options: tuple[tuple[str, str], ...]
    stat_options: tuple[tuple[str, str], ...] = ()


def cond_row_parts(entry: dict | str | None, choices: list[str] | tuple[str, ...], stats: tuple = ()) -> CondRowParts:
    """An entry (a name, a {cond, min_margin, turns, check} dict or None) as its row shows it (CondRow's widgets).

    With `stats` (a consumable's `gives`), the row has a check (a stat and a dc) instead of a margin.
    """
    cond = entry if isinstance(entry, str) else (entry or {}).get("cond")
    chk = (entry.get("check") if isinstance(entry, dict) else None) or {}
    as_dict = entry if isinstance(entry, dict) else {}
    values = {
        "cond": str(cond) if cond else BLANK,
        "min_margin": str(as_dict.get("min_margin", "")),
        "turns": str(as_dict.get("turns", "")),
        "stat": str(chk.get("stat") or BLANK),
        "dc": str(chk.get("dc", "")),
    }
    cond_opts = [(c, c) for c in choices] + ([(cond, cond)] if cond and cond not in choices else [])
    odd_stat = chk.get("stat") not in (None, *stats)
    stat_opts = [(x, x) for x in stats] + ([(chk["stat"], chk["stat"])] if odd_stat else [])
    return CondRowParts(values, tuple(cond_opts), tuple(stat_opts))


def cond_row_entry(values: dict[str, str], stats: tuple = ()) -> dict | str | None:
    """A row's components as the file writes the entry: a name or a dict; None when no condition is picked.

    Raises ValueError while a number is half typed.
    """
    if values.get("cond", BLANK) == BLANK:
        return None
    e: dict = {"cond": values["cond"]}
    for key in ("min_margin", "turns"):
        raw = str(values.get(key, "")).strip()
        if raw and not (key == "min_margin" and stats):
            e[key] = int(raw)
    if stats and values.get("stat", BLANK) != BLANK and str(values.get("dc", "")).strip():
        e["check"] = {"stat": values["stat"], "dc": int(str(values["dc"]))}
    return e["cond"] if len(e) == 1 else e


def cond_margin_shown(values: dict[str, str], *, rolled: bool, stats: tuple = ()) -> bool:
    """Whether a row shows its margin box: where a roll decides, or while it holds one (so it can be cleared).

    A row with a check (`stats`) never shows it.
    """
    return not stats and (rolled or bool(str(values.get("min_margin", "")).strip()))


def cond_list_value(rows: list[dict[str, str]], stats: tuple = ()) -> list | None:
    """A condition list's rows as the file writes them (None: none)."""
    out = [e for e in (cond_row_entry(r, stats) for r in rows) if e is not None]
    return out or None
