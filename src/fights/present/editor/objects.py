"""The editor's common objects without Textual: what one does in a fight, its lint and summary, New, Copy and Delete.

A common object (<setting>/common/objects/*.json, an entry of a file's `objects` list) is what a fighter can pick up,
swing or throw. These are the object area's operations on the model; the Textual `ObjectForm`
(`fights.ui.editor.objects`, which re-exports `object_words()`) and the editor presenter draw around them.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import ObjectDoc, Source, _new_file_problem, numbered, set_path

if TYPE_CHECKING:
    from fights.present.editor.model import EditorModel

CLEARING = {"wear.slot": "wear", "lock.stat": "lock"}  # emptied, these drop their whole part (no slot: no wear)
NEW_OBJECT_HEADING = "New object (written on ctrl+s)"


def object_words(o: dict) -> str:
    """An object in a fight, in a line: how it hits swung and thrown, what it needs, what else it does."""
    tags = [t for t in (o.get("tags") or []) if isinstance(t, str)]
    swung = (o.get("damage") or "its weight's dice") + Q.damage_kinds(o.get("damage_type"), o.get("damage_also"))
    out = [", ".join(tags) or "no tags"]
    if "ranged" in tags:
        out.append(f"shot {swung}")
    else:
        if "swingable" in tags:
            out.append(f"swung {swung}")
        if "throwable" in tags:
            out.append("thrown one die step lower")
    if o.get("damage_stat"):
        out.append(f"+ {o['damage_stat']}")
    if isinstance(o.get("requires"), dict) and o["requires"]:
        out.append("needs " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    if o.get("bleeds") or "sharp" in tags:
        out.append("makes them bleed")
    out += Q.inflict_words(o)
    if "breakable" in tags:
        out.append("breaks on a hit")
    out += stack_words(o, tags)
    if isinstance(o.get("use"), dict) and (words := Q.use_words(o)):
        n = Q.uses_left(o)
        out.append(f"used ({n} use{'s' if n != 1 else ''}): " + ", ".join(words))
    if isinstance(o.get("wear"), dict) and (words := Q.wear_words(o)):
        out.append(", ".join(words))
    if isinstance(o.get("range_mod"), dict) and o["range_mod"]:
        out.append(
            "to-hit "
            + ", ".join(f"{k} {v:+d}" if isinstance(v, int) else f"{k} {v}" for k, v in o["range_mod"].items())
        )
    return "; ".join(out)


def stack_words(o: dict, tags: list[str]) -> list[str]:
    """object_words() of a stack ("a stack of 40, 100 weigh as one") and a container (what it holds, its lock)."""
    out = []
    if "stackable" in tags:
        n, b = o.get("count") or 1, o.get("bundle") or 1
        out.append(f"a stack of {n}" + (f", {b} weigh as one" if b != 1 else ""))
    if "container" in tags:
        held = o.get("contents") if isinstance(o.get("contents"), list) else []
        out.append("holds " + (", ".join(str(x.get("name", "?")) for x in held if isinstance(x, dict)) or "nothing"))
        if isinstance(o.get("lock"), dict):
            out.append(f"locked ({o['lock'].get('stat')} vs {o['lock'].get('dc')})")
    return out


def weight_hint(o: dict) -> str:
    """The weight field's placeholder: the weight the object has without one of its own ("" when it can't tell)."""
    try:
        return str(R.unit_weight({**o, "weight": None}))
    except TypeError, AttributeError, KeyError, ValueError:
        return ""


def apply_object_field(doc: ObjectDoc, path: str, new: object, canon_old: object) -> list[str] | None:
    """Write field `path` (read as `new`) into object `doc` (unsaved); None when nothing changed.

    The paths whose shown value went with it (a wear's or a lock's other fields, when its slot or stat is emptied).
    A container holds a list, maybe empty; a non-container's empty list goes.
    """
    if new == canon_old:
        return None
    cleared: list[str] = []
    if path in CLEARING and new is None:
        head = CLEARING[path]
        doc.obj.pop(head, None)
        cleared.append(head)
    else:
        set_path(doc.obj, path, new)
    tags = doc.obj.get("tags") or []
    if R.CONTAINER in tags and doc.obj.get("contents") is None:
        doc.obj["contents"] = []
    elif R.CONTAINER not in tags and doc.obj.get("contents") == []:
        doc.obj.pop("contents")
    doc.source.dirty = True
    return cleared


def scenarios_naming_object(model: EditorModel, name: str) -> list[str]:
    """The scenarios with an object or a `take` objective of that name (any case)."""
    key = str(name).lower()
    out = []
    for doc in model.scenarios:
        objs = doc.data.get("objectives") if isinstance(doc.data.get("objectives"), list) else []
        if any(str(e.get("name", "")).lower() == key for e in doc.entries("objects")) or any(
            isinstance(o, dict) and str(o.get("object", "")).lower() == key for o in objs
        ):
            out.append(doc.name)
    return out


def object_problems(model: EditorModel, doc: ObjectDoc) -> tuple[list, list]:
    """balance.lint_object() against the other objects' names, and a rename that scenarios still name."""
    others = [d.obj.get("name") for d in model.objects if d is not doc]
    errors, warnings = B.lint_object(doc.obj, others)
    if (
        not doc.new
        and doc.obj.get("name") != doc.orig_name
        and (users := scenarios_naming_object(model, doc.orig_name))
    ):
        warnings.append(
            f"renamed: {', '.join(users)} still {'names' if len(users) == 1 else 'name'} "
            f"{doc.orig_name!r} (their lint shows it)"
        )
    return errors, warnings


def object_summary(model: EditorModel, doc: ObjectDoc) -> Text:
    """The object's summary: what it does in a fight and who uses it."""
    o = doc.obj
    t = Text()
    t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
    t.append("\nIn a fight\n", "bold").append(object_words(o) + "\n")
    users = scenarios_naming_object(model, doc.name)
    t.append("\nScenarios ", "bold").append(", ".join(users) or "none", "" if users else "dim")
    holders = [
        x.label
        for x in model.sheet_owners()
        if isinstance((x.source.data.get("starting_status") or {}).get("holding"), dict)
        and str(x.source.data["starting_status"]["holding"].get("name", "")).lower() == doc.name.lower()
    ]
    t.append("\nStarting with it ", "bold").append(", ".join(holders) or "nobody", "" if holders else "dim")
    t.append(
        "\n\nScenarios name objects by name: a rename or a delete shows in their lint. A sheet starting with "
        "it keeps its own copy.\n",
        "dim",
    )
    return t


def name_taken(model: EditorModel, name: str, doc: ObjectDoc | None = None) -> bool:
    """Whether another object than `doc` has `name` (case-insensitive)."""
    return any(d is not doc and str(d.obj.get("name", "")).lower() == name.lower() for d in model.objects)


def check_new_object(model: EditorModel, v: dict) -> str | None:
    """Why a new object's name or file won't do, or None."""
    if not v["name"]:
        return "An object needs a name."
    if name_taken(model, v["name"]):
        return f"Another object is named {v['name']!r}."
    return _new_file_problem(v, model.objects_root, lambda: model.object_sources, "weapons")


def new_object_asks(model: EditorModel, here: Source | None) -> list[Ask]:
    """The New object dialog's rows: its name, its file (`here`'s by default), or a new file."""
    opts = [(s.rel, s.rel) for s in model.object_sources]
    default = here.rel if here is not None else (opts[0][1] if opts else None)
    return [
        Ask("name", placeholder="what it is called (glass ashtray)"),
        Ask("file", "select", "file", default, opts),
        Ask("new_file", label="or a new file", placeholder="a new file of the folder (weapons.json)"),
    ]


def new_object_source(model: EditorModel, v: dict) -> Source:
    """The file the New object dialog's answer puts it in (a new file added to the model's)."""
    if v.get("new_file"):
        rel = v["new_file"] if v["new_file"].endswith(".json") else f"{v['new_file']}.json"
        src = Source("objects", model.objects_root / rel, {"objects": []}, trailing=True, rel=rel)
        model.object_sources.append(src)
        return src
    return next(s for s in model.object_sources if s.rel == v["file"])


def add_object(model: EditorModel, obj: dict, src: Source, after: ObjectDoc | None = None) -> ObjectDoc:
    """An object added to its file's list (after `after`'s, else at the end), unsaved; its record."""
    lst = src.data.setdefault("objects", [])
    if after is not None and any(o is after.obj for o in lst):
        lst.insert(next(i for i, o in enumerate(lst) if o is after.obj) + 1, obj)
    else:
        lst.append(obj)
    src.dirty = True
    doc = ObjectDoc(src, obj, new=True)
    at = model.objects.index(after) + 1 if after is not None and after in model.objects else len(model.objects)
    model.objects.insert(at, doc)
    return doc


def object_copy(model: EditorModel, src: ObjectDoc) -> dict:
    """A copy of object `src` named "<name> copy" (numbered when taken)."""
    obj = copy.deepcopy(src.obj)
    obj["name"] = numbered(f"{src.name} copy", lambda n: name_taken(model, n))
    return obj


def drop_object(model: EditorModel, doc: ObjectDoc) -> bool:
    """Object `doc` out of its file's list and the model (its file rewritten on ctrl+s); False when already gone."""
    if doc not in model.objects:
        return False
    model.objects.remove(doc)
    doc.deleted = True
    model.trash.append(doc)
    lst = doc.source.data.get("objects")
    if isinstance(lst, list):
        lst[:] = [o for o in lst if o is not doc.obj]
    doc.source.dirty = True
    return True
