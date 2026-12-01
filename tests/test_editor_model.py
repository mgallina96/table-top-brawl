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
from fights.engine import tilesets as T
from fights.present import kit as K
from fights.present.editor import codec as CD
from fights.present.editor import dialogs as PDL
from fights.present.editor import docs as PD
from fights.present.editor import fields as PF
from fights.present.editor import folders as PFO
from fights.present.editor import legend as LG
from fights.present.editor import model as PM
from fights.present.editor import records as PR
from fights.present.editor import steps as PS
from fights.present.editor import tree as PT

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("new", "old"), [(PD, "docs"), (PF, "fields"), (PS, "steps"), (PR, "records"), (PDL, "dialogs")]
)
def test_the_moved_names_are_re_exported(new, old):
    """Every name defined in the new module is the same object under the old module's name."""
    ui = importlib.import_module(f"fights.ui.editor.{old}")
    defined = [
        n
        for n, v in vars(new).items()
        if not n.startswith("__")
        and getattr(v, "__module__", new.__name__) == new.__name__
        and n not in {"annotations", "TYPE_CHECKING"}
        and not isinstance(v, type(sys))
        and (callable(v) or not n.startswith("_"))
    ]  # a module-level loop's variables aside
    assert len(defined) > (0 if new is PDL else 5)  # the dialogs: Ask alone so far
    missing = [n for n in defined if getattr(ui, n, None) is not getattr(new, n)]
    assert missing == []


def defined_in(new) -> list[str]:
    """The names a module of the model defines (a function, a class, a table), its imports aside."""
    return [
        n
        for n, v in vars(new).items()
        if not n.startswith("__")
        and getattr(v, "__module__", new.__name__) == new.__name__
        and n not in {"annotations", "TYPE_CHECKING"}
        and not isinstance(v, type(sys))
    ]


def test_the_map_side_names_are_re_exported():
    """web-editor-maps: every name of the maps' and tilesets' model is the same object where it was (maps.py,
    legend.py, tiles.py; layers.py whole).
    """
    from fights.present.editor import layers as PLY
    from fights.present.editor import maps as PMP

    olds = [importlib.import_module(f"fights.ui.editor.{m}") for m in ("maps", "legend", "tiles")]
    names = defined_in(PMP)
    assert len(names) > 60
    missing = [n for n in names if not any(getattr(ui, n, None) is getattr(PMP, n) for ui in olds)]
    assert missing == []
    ui_layers = importlib.import_module("fights.ui.editor.layers")
    assert [n for n in defined_in(PLY) if getattr(ui_layers, n, None) is not getattr(PLY, n)] == []


def test_the_campaign_names_are_re_exported():
    """web-editor-scenarios: every name of the campaign form's model is the same object in ui/editor/campaigns.py,
    which holds no Textual widget any more.
    """
    from fights.present.editor import campaigns as PCM

    ui = importlib.import_module("fights.ui.editor.campaigns")
    names = defined_in(PCM)
    assert len(names) > 20
    assert [n for n in names if getattr(ui, n, None) is not getattr(PCM, n)] == []
    assert not any(getattr(v, "__module__", "").startswith("textual") for v in vars(ui).values())


def test_the_tournament_names_are_re_exported():
    """web-editor-scenarios: every name of the tournament form's model is the same object where it was."""
    from fights.present.editor import tournaments as PTN
    from fights.ui.editor import tournaments as UTN

    names = defined_in(PTN)
    assert len(names) > 20
    assert [n for n in names if getattr(UTN, n, None) is not getattr(PTN, n)] == []


@pytest.mark.parametrize(
    ("new", "old"),
    [
        ("worlds", "worlds"),
        ("world_placer", "world_placer"),
        ("groups", "world_groups"),
        ("arcs", "world_arcs"),
        ("npcs", "npcs"),
        ("mappick", "mappick"),
    ],
)
def test_the_world_names_are_re_exported(new, old):
    """web-editor-scenarios: every name of the world form's model (the world, its placer's drawing, the groups,
    the stories, the people, the map picker) is the same object where it was; no Textual widget is left there.
    """
    model = importlib.import_module(f"fights.present.editor.{new}")
    ui = importlib.import_module(f"fights.ui.editor.{old}")
    names = [n for n in defined_in(model) if n != "MapPickPresenter" or old == "mappick"]
    assert names
    assert [n for n in names if getattr(ui, n, None) is not getattr(model, n)] == []
    assert not any(getattr(v, "__module__", "").startswith("textual") for v in vars(ui).values())


def test_the_folder_helpers_are_re_exported():
    from fights import editor as E
    from fights.ui.editor import folders as UF
    from fights.ui.editor import inherit as UI

    for name in (
        "KINDS",
        "ROOT_ATTR",
        "NODE_KEY",
        "SOURCE_KIND",
        "WORDS",
        "MARK",
        "ROOT_LABEL",
        "parent_rel",
        "join_rel",
        "under",
        "moved_rel",
        "disk_dirs",
    ):
        assert getattr(UF, name) is getattr(PFO, name), name
    assert UI.note is PFO.note
    assert E.root_of is PM.root_of and E.MODE_KIND is PM.MODE_KIND and E.ERRORS_SHOWN == PM.ERRORS_SHOWN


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
    canonical value (what the form compares to before it marks anything).
    """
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
    assert CD.from_parts(groups, CD.Parts({CD.VALUE: "prone+dazed, unconscious"})) == [
        ["prone", "dazed"],
        "unconscious",
    ]
    hurt = field_of("hurt")
    assert CD.from_parts(hurt, CD.to_parts(hurt, {"hp": 3, "check": {"stat": "CON", "dc": 12}})) == {
        "hp": 3,
        "check": {"stat": "CON", "dc": 12},
    }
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
    assert CD.from_parts(
        holding, CD.to_parts(holding, {"name": "bottle", "tags": ["light"]}, templates), templates
    ) == {"name": "bottle", "tags": ["light"]}
    pack = field_of("pack")
    parts = CD.to_parts(pack, [own, {"name": "bottle", "tags": ["light"]}], templates)
    assert parts.values == {CD.VALUE: "lucky coin, bottle"} and set(parts.own) == {"lucky coin"}
    assert CD.from_parts(pack, parts, templates) == [own, {"name": "bottle", "tags": ["light"]}]
    parts.values[CD.VALUE] = "lucky coin, bott"
    with pytest.raises(ValueError, match="bott"):
        CD.from_parts(pack, parts, templates)


# ---------------------------------------------------------------------- step lists and condition rows


def common_action(aid: str) -> dict:
    owners = PD.load_owners(R.COMMON_PATH, R.COMMON_CREATURES_PATH, R.FIGHTERS_PATH)
    return next(a for o in owners if o.scope == "common" for a in o.actions if a.get("id") == aid)


def test_a_push_for_the_jab_in_the_model():
    """Scenario "A push for the jab", in the list's state: push picked in On success goes last, as a new push."""
    jab = common_action("jab")
    items = list(jab.get("on_hit") or [])
    assert "push" in PS.allowed_kinds("on_hit", jab)
    step, at = PS.add_step(items, {}, "push", "on_hit")
    assert step == {"step": "push", "cells": 1} and at == len(items) - 1
    PS.write_list(jab, "on_hit", items)
    assert jab["on_hit"][-1] == {"step": "push", "cells": 1}


def test_a_removed_step_comes_back_with_its_values_and_an_emptied_list_goes():
    a = {"id": "x", "category": "strike", "target": "opponent", "roll": {"stat": "DEX"}}
    items: list[dict] = []
    stash: dict = {}
    step, _ = PS.add_step(items, stash, "push", "on_hit")
    step["cells"] = 3
    PS.remove_step(items, stash, step)
    assert items == [] and stash == {"push": {"step": "push", "cells": 3}}
    PS.write_list(a, "on_hit", items)
    assert "on_hit" not in a
    again, _ = PS.add_step(items, stash, "push", "on_hit")
    assert again == {"step": "push", "cells": 3} and stash == {}


def test_steps_go_where_the_engine_plays_them():
    items: list[dict] = [{"step": "condition", "cond": "dazed"}]
    damage, at = PS.add_step(items, {}, "damage", "on_hit")
    slots = [PS.ST.STEPS[s["step"]].slot(s, "on_hit") for s in items]
    assert slots == sorted(slots) and items[at] is damage


def test_no_margin_on_a_miss_in_the_model():
    """Scenario "No margin on a miss", in the blocks' rule: the miss list's condition has no margin row, the hit
    list's shows its 3.
    """
    haymaker = common_action("haymaker")
    rolled = PS.rolled(haymaker)
    assert rolled
    miss = next(s for s in haymaker["on_miss"] if s["step"] == "condition")
    hit = next(s for s in haymaker["on_hit"] if s["step"] == "condition")
    assert not PS.margin_shown(miss, "on_miss", rolled=rolled)
    assert PS.margin_shown(hit, "on_hit", rolled=rolled) and hit["min_margin"] == 3
    assert "min_margin" in {f.path for f in PS.step_fields("condition")}


def test_a_step_read_back_keeps_what_the_form_does_not_know():
    step = {"step": "damage", "dice": "1d6", "stat": "STR", "note": "kept"}
    back = PS.collect_step(step, {"dice": "1d8", "stat": None, "min_margin": None})
    assert back == {"step": "damage", "dice": "1d8", "note": "kept"}
    hold = {"step": "clinch", "hold": {"stamina": 1}}
    assert PS.collect_step(hold, {"hold.stamina": 2, "hold.damage": "1d4"})["hold"] == {"stamina": 2, "damage": "1d4"}
    assert PS.step_title({"step": "push", "cells": 1}, "on_hit", {}).startswith("push: ")


def test_every_condition_list_reads_back_unchanged():
    """Each `conds` and `gives` list of the fixture records, shown as rows and read back, is its canonical value."""
    templates = R.common_objects()
    seen = 0
    for form, rec in every_record():
        for _, fields in PF.FORMS[form]:
            for f in fields:
                if f.kind not in CD.CONDS:
                    continue
                v = PD.get_path(rec, f.path)
                stats = tuple(R.STATS) if f.kind == "gives" else ()
                rows = [CD.cond_row_parts(e, f.choices, stats).values for e in v or []]
                assert CD.cond_list_value(rows, stats) == CD.canon(f, v), (form, f.path, v)
                seen += bool(v)
    assert seen > 0
    del templates


def test_a_condition_rows_rules():
    parts = CD.cond_row_parts({"cond": "prone", "min_margin": 3, "turns": 2}, ["prone", "dazed"])
    assert parts.values == {"cond": "prone", "min_margin": "3", "turns": "2", "stat": "", "dc": ""}
    assert CD.cond_row_entry(parts.values) == {"cond": "prone", "min_margin": 3, "turns": 2}
    assert CD.cond_row_parts("weird", ["prone"]).cond_options[-1] == ("weird", "weird")
    assert CD.cond_row_entry({"cond": "", "turns": "2"}) is None
    assert CD.cond_row_entry({"cond": "dazed", "min_margin": "", "turns": ""}) == "dazed"
    with pytest.raises(ValueError, match="invalid literal"):
        CD.cond_row_entry({"cond": "dazed", "turns": "-"})
    gives = {"cond": "burning", "check": {"stat": "DEX", "dc": 9}, "min_margin": 2}
    g = CD.cond_row_parts(gives, ["burning"], ("DEX", "CON"))
    assert CD.cond_row_entry(g.values, ("DEX", "CON")) == {"cond": "burning", "check": {"stat": "DEX", "dc": 9}}
    assert not CD.cond_margin_shown(g.values, rolled=True, stats=("DEX",))
    assert CD.cond_margin_shown({"min_margin": "2"}, rolled=False) and not CD.cond_margin_shown({}, rolled=False)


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
from fights.engine import tilesets as T
from fights.present.editor import model as PM, tree as PT
m = PM.EditorModel(R.COMMON_PATH, R.COMMON_CREATURES_PATH, R.FIGHTERS_PATH, None, R.MAPS_PATH,
                   scenarios=R.SCENARIOS_PATH, objects=R.COMMON_OBJECTS_PATH, tilesets=T.TILES_PATH, logs=None,
                   tournaments=R.TOURNAMENTS_PATH, campaigns=R.CAMPAIGNS_PATH, worlds=R.WORLDS_PATH)
assert PT.tree_nodes(m, {}, PT.default_expanded(m)) and m.unsaved() == set()
print(json.dumps([next(a["cost"] for a in saved["actions"] if a["id"] == "haymaker"),
                  sorted(n for n in sys.modules if n == "textual" or n.startswith("textual."))]))
"""


def test_a_fresh_interpreter_edits_a_record(tmp_path):
    """Scenario "A fresh interpreter edits a record", up to the model: the haymaker's cost set to 4 through the
    codec and its common file written, with no textual module loaded.
    """
    out = subprocess.run(
        [sys.executable, "-c", EDIT, str(tmp_path / "common.json")],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    cost, loaded = json.loads(out.stdout.strip().splitlines()[-1])
    assert cost == 4
    assert loaded == []


# ---------------------------------------------------------------------- the model and its tree


def model() -> PM.EditorModel:
    """The model of the fixture data's folders (as `uv run editor` builds it; nothing written)."""
    return PM.EditorModel(
        R.COMMON_PATH,
        R.COMMON_CREATURES_PATH,
        R.FIGHTERS_PATH,
        None,
        R.MAPS_PATH,
        scenarios=R.SCENARIOS_PATH,
        objects=R.COMMON_OBJECTS_PATH,
        tilesets=T.TILES_PATH,
        logs=None,
        tournaments=R.TOURNAMENTS_PATH,
        campaigns=R.CAMPAIGNS_PATH,
        worlds=R.WORLDS_PATH,
    )


def test_the_model_holds_every_kind_and_nothing_unsaved():
    m = model()
    assert m.owners and m.objects and m.maps and m.scenarios and m.tilesets
    assert m.mode == "action" and m.action is None and m.gen == 0
    assert m.unsaved() == set()
    assert m.blocking_errors() == []
    assert m.json_view() is None


def test_an_edit_is_unsaved_and_its_error_blocks_the_save():
    m = model()
    o = next(o for o in m.owners if o.scope == "common" and o.actions)
    a = PD.sorted_actions(o.actions)[0]
    a["cost"] = -3
    o.source.dirty = True
    assert m.unsaved() == {o.source.rel}
    errors = m.blocking_errors()
    assert errors and all(e.startswith(f"{o.label}.") for e in errors)
    assert any(e.startswith(f"{o.label}.{a['id']}: ") for e in errors)


def test_the_model_saves_without_the_app(tmp_path):
    """save() writes the changed common file (and its mirror), removes a deleted sheet's file, and leaves nothing
    unsaved; a map's saved file is forgotten through the hook.
    """
    import shutil

    common, fighters, maps = tmp_path / "common", tmp_path / "fighters", tmp_path / "maps"
    shutil.copytree(R.COMMON_PATH, common)
    shutil.copytree(R.FIGHTERS_PATH, fighters)
    shutil.copytree(R.MAPS_PATH, maps)
    mirror = tmp_path / "refs" / "common_actions"
    mirror.mkdir(parents=True)
    m = PM.EditorModel(
        common,
        R.COMMON_CREATURES_PATH,
        fighters,
        mirror,
        maps,
        scenarios=None,
        objects=R.COMMON_OBJECTS_PATH,
        tilesets=T.TILES_PATH,
        logs=None,
        tournaments=None,
        campaigns=None,
        worlds=None,
    )
    forgotten = []
    m.saving = PM.SaveHooks(forget_map=forgotten.append)
    o = next(o for o in m.owners if o.scope == "common" and any(a.get("id") == "haymaker" for a in o.actions))
    next(a for a in o.actions if a["id"] == "haymaker")["cost"] = 4
    o.source.dirty = True
    sheet = m.sheet_owners()[0]
    m.owners.remove(sheet)
    m.trash.append(sheet)
    m.maps[0].source.dirty = True
    saved = m.save()
    assert o.source.rel in saved and f"{sheet.source.rel} (deleted)" in saved and m.maps[0].source.rel in saved
    on_disk = json.loads(o.source.path.read_text(encoding="utf-8"))
    assert next(a["cost"] for a in on_disk["actions"] if a["id"] == "haymaker") == 4
    assert (mirror / o.source.rel).read_text(encoding="utf-8") == o.source.path.read_text(encoding="utf-8")
    assert not sheet.source.path.exists()
    assert forgotten == [m.maps[0].source.path]
    assert m.unsaved() == set() and m.trash == []


def test_the_map_side_lints_on_the_model(monkeypatch):
    """web-editor-scenarios 2.3: a scenario's, tournament's, campaign's and world's errors block a save from the
    model's own lint (fights.present.editor's module of each kind); a hook for them is unused.
    """
    from fights.present.editor import campaigns as CPM  # noqa: PLC0415
    from fights.present.editor import scenarios as SCM  # noqa: PLC0415
    from fights.present.editor import tournaments as TNM  # noqa: PLC0415
    from fights.present.editor import worlds as WDM  # noqa: PLC0415

    m = model()
    docs = [m.scenarios[0], m.tournaments[0], m.campaigns[0], m.worlds[0]]
    linted = []
    for mod, name in ((SCM, "scenario"), (TNM, "tournament"), (CPM, "campaign"), (WDM, "world")):
        monkeypatch.setattr(mod, f"{name}_problems", lambda _m, d: (linted.append(d), (["no exit"], []))[1])
    for doc in docs:
        doc.source.dirty = True
    m.lint_hooks["scenarios"] = lambda d: (["from a hook"], [])
    assert m.blocking_errors() == [f"{doc.label}: no exit" for doc in docs]
    assert linted == docs
    assert docs[0].source.rel in m.unsaved()


def test_maps_and_tilesets_lint_on_the_model():
    """web-editor-maps 2.3: a map's and a tileset's errors block a save with no hook (a hook for them is unused)."""
    m = model()
    doc = next(d for d in m.maps if d.name == "Night Alley")
    doc.data["rows"] = [*doc.data["rows"][:-1], "..."]
    doc.source.dirty = True
    ts = next(d for d in m.tilesets if d.name == "dark")
    ts.data["floor"] = "no_such_tile"
    ts.source.dirty = True
    m.lint_hooks["maps"] = m.lint_hooks["tilesets"] = lambda d: (["from a hook"], [])
    errors = m.blocking_errors()
    assert f"{doc.label}: rows must all have the same length" in errors
    assert any(e.startswith(f"{ts.label}: ") for e in errors)
    assert not any("from a hook" in e for e in errors)
    assert m.map_problems(doc)[0][0] == "rows must all have the same length"
    assert m.tileset_problems(ts)[0]


def test_what_new_copy_and_delete_act_on():
    m = model()
    assert m.target_kind() == "action"
    m.mode = "sheet"
    assert m.target_kind() == "fighter"
    m.new_kind = "map"
    assert m.target_kind() == "map"
    m.mode, m.new_kind = "tileset", None
    assert m.target_kind(tile_focus=True) == "tile"
    assert m.target_kind() == "tileset"


def test_scenarios_are_listed_by_name(tmp_path):
    """Editor spec, Scenarios by name: the model and the tree list the scenarios by name, any case."""
    for stem, name in (("a", "zoo run"), ("b", "Market"), ("c", "Alley")):
        (tmp_path / f"{stem}.json").write_text(json.dumps({"name": name, "map": "x.json"}), encoding="utf-8")
    docs, _ = PD.load_scenarios(tmp_path)
    assert [d.name for d in docs] == ["Alley", "Market", "zoo run"]

    class Model:  # what the tree reads: a new scenario appended last
        scenarios = [docs[2], docs[0], docs[1]]
        scenarios_root = tmp_path
        lint_hooks: dict = {}

    builder = PT.TreeBuilder(Model(), dirs={}, expanded=set())  # type: ignore[arg-type]
    assert [d.name for d in builder.records("scenario")] == ["Alley", "Market", "zoo run"]
    assert [d.name for d in sorted(Model.scenarios, key=PD.scenario_order)] == ["Alley", "Market", "zoo run"]


def test_the_confirmations_words_about_scenarios():
    assert PM.EditorModel.used_by([], "this sheet") == ""
    assert PM.EditorModel.used_by(["Dock"], "this sheet") == " Dock names this sheet: its lint will show the error."
    assert PM.EditorModel.used_by(["Dock", "Bar"], "it") == " Dock, Bar name it: their lint will show the error."


def test_a_scenarios_presets_are_the_models_sheets():
    """preset_owner() finds the sheet a preset names among the model's own (scenarios_naming() uses it)."""
    m = model()
    sheet = m.sheet_owners()[0]
    raw = sheet.source.path.resolve().relative_to(Path(m.fighters_root).resolve().parent).as_posix()
    doc = m.scenarios[0]
    doc.data.setdefault("fighters", []).append({"sheet": raw})
    assert m.preset_owner(doc, raw) is sheet
    assert m.preset_owner(doc, "no_such_sheet.json") is None
    key = sheet.source.path.resolve()
    names = m.scenarios_naming(
        lambda d, e: (o := m.preset_owner(d, e.get("sheet"))) is not None and o.source.path.resolve() == key
    )
    assert names == [doc.name]


def test_the_matchup_keys():
    m = model()
    opts = m.matchup_options(attacker=True)
    assert opts[0] == ("its owner (common: every stat 5)", "owner")
    keys = [k for _, k in opts]
    assert "base:2" in keys and "base:9" in keys
    chars = [o for o in m.owners if o.scope in ("creature", "sheet")]
    assert {o.key for o in chars} <= set(keys) and set(m.matchup_keys) == {o.key for o in chars}
    assert [k for _, k in m.matchup_options(attacker=False)][0] == "base:2"


def tree_ids(nodes) -> list[str]:
    out = []
    for n in nodes:
        out += [n.id, *tree_ids(n.children)]
    return out


def test_the_tree_ids_are_unique_and_stable():
    m = model()
    dirs = {k: PFO.disk_dirs(getattr(m, PFO.ROOT_ATTR[k])) for k in PFO.KINDS}
    nodes = PT.tree_nodes(m, dirs, PT.default_expanded(m))
    ids = tree_ids(nodes)
    assert len(ids) == len(set(ids))
    assert [n.id for n in nodes] == [f"group:{k}" for k, _ in PT.GROUPS]
    assert [n.label for n in nodes][:4] == ["Common actions", "Creatures", "Fighters", "Objects"]
    o = next(o for o in m.owners if o.scope == "sheet")
    o.source.data["name"] = "Somebody Else"  # a rename keeps the node's id
    assert tree_ids(PT.tree_nodes(m, dirs, set())) == ids
    common = next(o for o in m.owners if o.scope == "common" and len(o.actions) > 1)
    first, second = PD.sorted_actions(common.actions)[:2]
    second["id"] = first["id"]  # two actions with one id: the second gets ~2
    again = tree_ids(PT.tree_nodes(m, dirs, set()))
    assert len(again) == len(set(again))
    assert f"action:{common.key}:{first['id']}~2" in again


def test_the_app_reads_and_sets_the_model():
    """EditorApp's records and selection are its model's (properties over it), so the map side reads them as before."""
    from fights import editor as E

    app = E.EditorApp(
        R.COMMON_PATH,
        R.COMMON_CREATURES_PATH,
        R.FIGHTERS_PATH,
        None,
        R.MAPS_PATH,
        scenarios=R.SCENARIOS_PATH,
        logs=None,
    )
    assert app.owners is app.model.owners and app.maps is app.model.maps
    app.mode = "sheet"
    assert app.model.mode == "sheet"
    app.gen += 1
    assert app.model.gen == 1
    assert app.model.folders is app.folders
    assert set(E.MODEL_ATTRS) <= set(vars(app.model))


def test_a_tiles_liquid_field():
    """A tile's `liquid` is one of the form's fields, a choice: unset removes it (liquid-surfaces)."""
    from fights.present import kit as K
    from fights.present.editor import maps as MP
    from fights.present.editor import tileform as TF

    assert "liquid" in MP.TILE_KEYS and MP.TILE_HELP["liquid"]
    assert TF.tile_field_value("liquid", "lava") == "lava"
    assert TF.tile_field_value("liquid", K.BLANK) is None


def test_a_tiles_wet_field_and_the_legends_under():
    """A tile's `wet` is a choice of the form (unset removes it), and the legend's `under` picker offers the
    tileset's dry tiles only (wet-surfaces)."""
    from fights.present import kit as K
    from fights.present.editor import maps as MP
    from fights.present.editor import tileform as TF

    assert "wet" in MP.TILE_KEYS and MP.TILE_HELP["wet"]
    assert TF.tile_field_value("wet", "oil") == "oil"
    assert TF.tile_field_value("wet", K.BLANK) is None
    ts = {"name": "t", "tiles": {"floor": {}, "asphalt": {}, "puddle": {"wet": "water"}, "pond": {"liquid": "water"}}}
    assert MP.under_options(ts, None) == [("floor", "floor"), ("asphalt", "asphalt")]
    assert MP.under_options(ts, "marble")[-1] == ("marble (not a dry tile of t)", "marble")


def test_extra_damage_parts_as_text():
    """A `parts` field reads "1d4 fire, 1d6 poison"; a part with no damage type yet is half typed."""
    f = next(x for x in PS.step_fields("damage") if x.path == "also")
    assert f.kind == "parts"
    two = [{"dice": "1d4", "type": "fire"}, {"dice": "1d6", "type": "poison"}]
    shown = CD.to_parts(f, two)
    assert shown.values[CD.VALUE] == "1d4 fire, 1d6 poison" and CD.from_parts(f, shown) == two
    assert CD.canon(f, two) == two and CD.from_parts(f, CD.Parts({CD.VALUE: ""})) is None
    with pytest.raises(ValueError, match="1d4"):
        CD.from_parts(f, CD.Parts({CD.VALUE: "1d4"}))


def test_a_holds_damage_type_has_rows():
    paths = {x.path: x for x in PS.step_fields("submission")}
    assert paths["hold.damage_type"].choices == R.DAMAGE_TYPES and paths["hold.damage_also"].kind == "parts"


def test_a_legend_effects_damage_types_round_trip():
    """editor, "Damage types in the editor": a map legend's effect keeps `damage_type` and `damage_also`."""
    eff = {"when": "enter", "damage": "1d6", "damage_type": "fire", "damage_also": [{"dice": "1d4", "type": "poison"}]}
    row = LG.effect_values(eff)
    assert row["dtype"] == "fire" and row["also"] == "1d4 poison" and LG.effect_read(row) == eff
    row["dtype"], row["also"] = K.BLANK, ""
    assert LG.effect_read(row) == {"when": "enter", "damage": "1d6"}
