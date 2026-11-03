"""The editor's model out of Textual (`fights.present.editor`): the moved names re-exported where they were, the
value codec held to every rule `FieldRow` had, and a record edited and saved without Textual.

No app starts here: no marker. The Textual side of the codec (FieldRow on it) is exercised by every `tui_editor`
form test.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from fights.engine import resolve as R
from fights.present.editor import codec as CD
from fights.present.editor import docs as PD
from fights.present.editor import fields as PF
from fights.present.editor import steps as PS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("new", "old"), [(PD, "docs"), (PF, "fields"), (PS, "steps")])
def test_the_moved_names_are_re_exported(new, old):
    """Every name defined in the new module is the same object under the old module's name."""
    ui = importlib.import_module(f"fights.ui.editor.{old}")
    defined = [n for n, v in vars(new).items()
               if not n.startswith("__") and getattr(v, "__module__", new.__name__) == new.__name__
               and n not in {"annotations"} and not isinstance(v, type(sys))
               and (callable(v) or not n.startswith("_"))]  # a module-level loop's variables aside
    assert len(defined) > 5
    missing = [n for n in defined if getattr(ui, n, None) is not getattr(new, n)]
    assert missing == []


def test_the_widgets_stay_in_the_textual_modules():
    from fights.ui.editor import docs, fields, steps

    assert {"ConfirmScreen", "_put_problems"} <= set(vars(docs))
    assert "FieldRow" in vars(fields) and "FieldRow" not in vars(PF)
    assert {"StepBlock", "StepList"} <= set(vars(steps)) and "StepList" not in vars(PS)


# ---------------------------------------------------------------------- the codec


def every_record() -> list[tuple[str, dict]]:
    """Every action, sheet, creature and object of the fixture data, with its form."""
    owners = PD.load_owners(R.COMMON_PATH, R.COMMON_CREATURES_PATH, R.FIGHTERS_PATH)
    out: list[tuple[str, dict]] = []
    for o in owners:
        out += [("action", a) for a in o.actions]
        if o.scope == "sheet":
            out.append(("sheet", o.record()))
        elif o.scope == "creature":
            out.append(("creature", o.record()))
    objects, _, _ = PD.load_objects(R.COMMON_OBJECTS_PATH)
    out += [("object", d.obj) for d in objects]
    return out


def test_loading_any_record_reads_back_unchanged():
    """Scenario "Browsing changes nothing", in the codec: each field of each record, shown then read back, is its
    canonical value (what the form compares to before it marks anything)."""
    templates = R.common_objects()
    records = every_record()
    kinds = {form for form, _ in records}
    assert kinds == {"action", "sheet", "creature", "object"}
    seen = set()
    for form, rec in records:
        for _, fields in PF.FORMS[form]:
            for f in fields:
                v = PD.get_path(rec, f.path)
                parts = CD.to_parts(f, v, templates)
                assert CD.from_parts(f, parts, templates) == CD.canon(f, v), (form, f.path, v)
                seen.add(f.kind)
    assert {"int", "text", "enum", "bool", "multi", "conds", "csv", "minstat"} <= seen


def field_of(kind: str, **kw) -> PF.Field:
    return PF.Field("x", kind, "x", "help", **kw)


def test_the_codecs_rules():
    size = field_of("size", choices=("small", "medium", "large"))
    assert CD.to_parts(size, None).values == {CD.VALUE: "medium"}
    assert CD.from_parts(size, CD.Parts({CD.VALUE: "medium"})) is None  # medium is absent
    stat = field_of("stat", choices=("STR", "DEX"))
    parts = CD.to_parts(stat, "STR|DEX|CON")  # an unusual spec kept as an extra option
    assert parts.extra == (("STR|DEX|CON", "STR|DEX|CON"),)
    assert CD.from_parts(stat, parts) == "STR|DEX|CON"
    num = field_of("int")
    with pytest.raises(ValueError, match="invalid literal"):
        CD.from_parts(num, CD.Parts({CD.VALUE: "-"}))  # half typed
    assert CD.from_parts(num, CD.Parts({CD.VALUE: "4"})) == 4
    groups = field_of("anygroups")
    assert CD.from_parts(groups, CD.Parts({CD.VALUE: "prone+dazed, unconscious"})) == [["prone", "dazed"],
                                                                                        "unconscious"]
    hurt = field_of("hurt")
    assert CD.from_parts(hurt, CD.to_parts(hurt, {"hp": 3, "check": {"stat": "CON", "dc": 12}})) == {
        "hp": 3, "check": {"stat": "CON", "dc": 12}}
    assert CD.from_parts(hurt, CD.Parts({"hp": "3", "stat": CD.BLANK, "dc": "12"})) == 3
    flag = field_of("flag", default=True)
    assert CD.to_parts(flag, None).values == {CD.VALUE: True}


def test_a_holding_and_a_pack_keep_personal_objects():
    templates = [{"name": "bottle", "tags": ["light"]}]
    holding = field_of("holding")
    own = {"name": "lucky coin", "tags": ["light"]}
    parts = CD.to_parts(holding, own, templates)
    assert parts.values == {CD.VALUE: PF.CUSTOM} and parts.custom == own
    assert CD.holding_choices(parts, templates)[-1] == ("lucky coin (own object)", PF.CUSTOM)
    assert CD.from_parts(holding, parts, templates) == own
    assert CD.from_parts(holding, CD.to_parts(holding, {"name": "bottle", "tags": ["light"]}, templates),
                         templates) == {"name": "bottle", "tags": ["light"]}
    pack = field_of("pack")
    parts = CD.to_parts(pack, [own, {"name": "bottle", "tags": ["light"]}], templates)
    assert parts.values == {CD.VALUE: "lucky coin, bottle"} and set(parts.own) == {"lucky coin"}
    assert CD.from_parts(pack, parts, templates) == [own, {"name": "bottle", "tags": ["light"]}]
    parts.values[CD.VALUE] = "lucky coin, bott"
    with pytest.raises(ValueError, match="bott"):
        CD.from_parts(pack, parts, templates)


# ---------------------------------------------------------------------- no Textual


EDIT = """
import json, shutil, sys
from pathlib import Path
from fights.web import host
from fights.engine import resolve as R
from fights.present.editor import codec as CD, docs as PD, fields as PF
out = Path(sys.argv[1])
owners = PD.load_owners(R.COMMON_PATH, R.COMMON_CREATURES_PATH, R.FIGHTERS_PATH)
common = next(o for o in owners if o.scope == "common" and any(a["id"] == "haymaker" for a in o.actions))
haymaker = next(a for a in common.actions if a["id"] == "haymaker")
cost = next(f for _, fs in PF.SECTIONS for f in fs if f.path == "cost")
PD.set_path(haymaker, "cost", CD.from_parts(cost, CD.Parts({CD.VALUE: "4"})))
PD.write_atomic(out, common.source.text())
saved = json.loads(out.read_text())
print(json.dumps([next(a["cost"] for a in saved["actions"] if a["id"] == "haymaker"),
                  sorted(n for n in sys.modules if n == "textual" or n.startswith("textual."))]))
"""


def test_a_fresh_interpreter_edits_a_record(tmp_path):
    """Scenario "A fresh interpreter edits a record", up to the model: the haymaker's cost set to 4 through the
    codec and its common file written, with no textual module loaded."""
    out = subprocess.run([sys.executable, "-c", EDIT, str(tmp_path / "common.json")],
                         capture_output=True, text=True, check=True, cwd=ROOT)
    cost, loaded = json.loads(out.stdout.strip().splitlines()[-1])
    assert cost == 4
    assert loaded == []
