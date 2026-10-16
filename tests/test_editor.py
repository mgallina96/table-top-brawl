"""editor.py: the action editor driven headless with App.run_test() on copies of the data in tmp_path.

Nothing here writes to the real common folders or sheets: every path the app saves to is under tmp_path.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from textual.widgets import Checkbox, Input, Select, Static

import balance as B
import editor as E
import rating as RT
import resolve as R

ROOT = Path(R.__file__).resolve().parent


@pytest.fixture(autouse=True)
def fewer_sims(monkeypatch):
    monkeypatch.setattr(B, "SIMS", 300)
    monkeypatch.setattr(B, "PEER_SIMS", 60)
    monkeypatch.setattr(RT, "DUELS", 6)


@pytest.fixture
def data(tmp_path):
    """Copies of the real common actions and creatures, one real sheet, and an empty mirror folder."""
    shutil.copytree(ROOT / "common_actions", tmp_path / "common_actions")
    shutil.copytree(ROOT / "common_creatures", tmp_path / "common_creatures")
    (tmp_path / "fighters").mkdir()
    shutil.copy(ROOT / "fighters" / "pete_rammer.json", tmp_path / "fighters" / "pete_rammer.json")
    (tmp_path / "mirror").mkdir()
    return tmp_path


def make_app(d: Path) -> E.EditorApp:
    return E.EditorApp(d / "common_actions", d / "common_creatures", d / "fighters", d / "mirror")


def drive(app: E.EditorApp, test):
    async def go():
        async with app.run_test(size=(200, 60)) as pilot:
            await pilot.pause(0.2)  # let the start-up cursor move (deferred until the tree is laid out) land
            await test(app, pilot)

    asyncio.run(go())
    return app


async def until(pilot, cond, tries=20):
    """Wait for something that lands after a refresh (the tree cursor moves once the tree is laid out)."""
    for _ in range(tries):
        if cond():
            return
        await pilot.pause(0.025)
    assert cond()


def find(app, aid, scope="common"):
    return next((o, a) for o in app.owners if o.scope == scope for a in o.actions if a.get("id") == aid)


async def pick(app, pilot, aid, scope="common"):
    o, a = find(app, aid, scope)
    app.select(o, a)
    await pilot.pause()
    return a


async def stats(app, pilot):
    await pilot.pause(0.5)
    await app.workers.wait_for_complete()
    await pilot.pause()
    return app.last_stats


def common_file(d: Path) -> Path:
    return d / "common_actions" / "actions.json"


# --------------------------------------------------------------------------- field specs


def test_form_covers_every_field():
    paths = {f.path for f in E.FIELDS}
    assert B.ACTION_FIELDS - {"requires"} <= paths
    assert {f"requires.{k}" for k in B.REQUIRES_FIELDS} <= paths
    for key in B.SUBMISSION_FIELDS - {"hold", "pass_out"}:
        assert f"submission.{key}" in paths
    assert {f"submission.hold.{k}" for k in B.HOLD_FIELDS} <= paths
    assert {f"submission.pass_out.{k}" for k in B.PASS_OUT_FIELDS} <= paths
    assert {f"compel.{k}" for k in B.COMPEL_FIELDS - {"resist"}} | {"compel.resist.stat", "compel.resist.dc"} <= paths
    assert {f"interrupt.{k}" for k in B.INTERRUPT_FIELDS} <= paths
    assert all(f.help for f in E.FIELDS)


def test_set_path_prunes():
    a = {"id": "x"}
    E.set_path(a, "requires.min_stat", {"TEC": 5})
    assert a["requires"] == {"min_stat": {"TEC": 5}}
    E.set_path(a, "requires.min_stat", None)
    assert "requires" not in a
    a["submission"] = True
    E.set_path(a, "submission.hold.damage", "1d4")
    assert a["submission"] == {"hold": {"damage": "1d4"}}
    E.set_path(a, "submission.hold.damage", None)
    assert a["submission"] is True  # emptied: back to a plain lock
    a["interrupt"] = {"min_margin": 2}
    E.set_path(a, "interrupt.min_margin", None)
    assert a["interrupt"] == {}
    assert E.get_path({"submission": True}, "submission.lock_at") is None


# --------------------------------------------------------------------------- loading


def test_browsing_every_action_changes_nothing(data):
    """Loading an action into the form writes nothing back: every shape in the shipped data reads back as is."""

    async def test(app, pilot):
        for o in app.owners:
            for a in o.actions:
                before = json.dumps(a)
                app.select(o, a)
                await pilot.pause()
                assert json.dumps(a) == before, f"{o.label}.{a['id']}"
        assert not any(o.source.dirty for o in app.owners)

    drive(make_app(data), test)


def test_source_round_trip(tmp_path):
    """Indent, newline style and the final newline survive a save."""
    raw = json.dumps({"_doc": "notes", "actions": [{"id": "a", "name": "a"}]}, indent=4).replace("\n", "\r\n")
    f = tmp_path / "x.json"
    f.write_bytes(raw.encode())
    src = E.Source.read("common", f)
    assert (src.indent, src.newline, src.trailing) == (4, "\r\n", False)
    assert src.text() == raw


# --------------------------------------------------------------------------- editing


def test_edit_fields_and_save(data):
    # the working tree's newlines depend on git autocrlf (LF on CI): force CRLF so the save has something to keep
    raw = common_file(data).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    common_file(data).write_bytes(raw)
    before =json.loads(common_file(data).read_text(encoding="utf-8"))

    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        app.rows["cost"].query_one(Input).value = "3"
        await pilot.pause()
        assert a["cost"] == 3 and app.owner.source.dirty
        app.rows["damage"].query_one(Input).value = ""  # emptied: removed
        next(i for i in app.rows["requires.min_stat"].query(Input) if i.name == "TEC").value = "5"
        next(x for x in app.rows["range"].query(E.Tick) if x.name == "clinch").value = True
        app.rows["set_range"].query_one(Select).value = "clinch"
        app.rows["auto"].query_one(Checkbox).value = True
        await pilot.pause()
        assert "damage" not in a and a["auto"] is True and a["set_range"] == "clinch"
        assert a["requires"]["min_stat"] == {"TEC": 5} and a["range"] == ["striking", "clinch"]
        app.rows["auto"].query_one(Checkbox).value = False  # unchecked: removed, not false
        await pilot.pause()
        assert "auto" not in a
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not app.owner.source.dirty

    drive(make_app(data), test)
    after = json.loads(common_file(data).read_text(encoding="utf-8"))
    cross = next(a for a in after["actions"] if a["id"] == "cross")
    old = next(a for a in before["actions"] if a["id"] == "cross")
    assert cross["cost"] == 3 and "damage" not in cross and cross["set_range"] == "clinch"
    assert cross["requires"]["min_stat"] == {"TEC": 5} and cross["requires"]["self_type"] == ["humanoid"]
    touched = {"cost", "damage", "set_range", "requires", "range", "auto"}
    assert {k: v for k, v in cross.items() if k not in touched} == {k: v for k, v in old.items() if k not in touched}
    assert list(cross)[:5] == list(old)[:5]  # key order kept
    assert after["_doc"] == before["_doc"]
    assert [a["id"] for a in after["actions"]] == [a["id"] for a in before["actions"]]
    others = lambda d: [a for a in d["actions"] if a["id"] != "cross"]
    assert others(after) == others(before)
    # mirrored for the character builder, same bytes; CRLF kept
    assert (data / "mirror" / "actions.json").read_bytes() == common_file(data).read_bytes()
    assert b"\r\n" in common_file(data).read_bytes()


def test_condition_rows(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        cl = app.rows["on_hit"].query_one(E.CondList)
        cl.set_value(["winded", {"cond": "bleeding", "turns": 4}])
        await pilot.pause()
        app.field_changed(app.rows["on_hit"])
        assert a["on_hit"] == ["winded", {"cond": "bleeding", "turns": 4}]
        row = cl.rows()[0]
        row.margin.value = "3"
        await pilot.pause()
        assert a["on_hit"][0] == {"cond": "winded", "min_margin": 3}
        await pilot.click(row.query_one(".del"))
        await pilot.pause()
        assert a["on_hit"] == [{"cond": "bleeding", "turns": 4}]
        cl.rows()[0].query_one(".del").press()
        await pilot.pause()
        assert "on_hit" not in a

    drive(make_app(data), test)


def test_sections_toggle(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        sub = app.rows["submission"].query_one(Checkbox)
        assert not app.rows["submission.lock_at"].display
        sub.value = True
        await pilot.pause()
        assert a["submission"] is True and app.rows["submission.lock_at"].display
        app.rows["submission.lock_at"].query_one(Input).value = "3"
        await pilot.pause()
        assert a["submission"] == {"lock_at": 3}
        sub.value = False
        await pilot.pause()
        assert "submission" not in a
        sub.value = True  # switched back on: what it had
        await pilot.pause()
        assert a["submission"] == {"lock_at": 3}
        app.rows["compel"].query_one(Checkbox).value = True
        await pilot.pause()
        assert a["compel"]["resist"] == {"stat": "NRV", "dc": 8}
        assert app.rows["compel.turns"].query_one(Input).value == "1"

    drive(make_app(data), test)


def test_json_tab(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.query_one("#json").load_text(json.dumps(dict(a, cost=4, extra_thing=1)))
        app.apply_json()
        await pilot.pause()
        assert a["cost"] == 4 and app.rows["cost"].query_one(Input).value == "4"
        assert any("unknown fields" in e for e in app.problems(app.owner, a)[0])

    drive(make_app(data), test)


# --------------------------------------------------------------------------- new, copy, delete, save guard


def test_new_copy_delete(data):
    async def test(app, pilot):
        o, jab = find(app, "jab")
        app.select(o, jab)
        app.action_copy()
        await pilot.pause()
        assert app.action["id"] == "jab_copy" and app.action is not jab
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert app.action["id"] == "new_action" and app.action in o.actions
        n = len(o.actions)
        app.action_delete()
        await pilot.pause()
        await pilot.click("#yes")
        await pilot.pause()
        assert len(o.actions) == n - 1 and all(a.get("id") != "new_action" for a in o.actions)
        await pilot.press("ctrl+s")
        await pilot.pause()

    drive(make_app(data), test)
    ids = [a["id"] for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"]]
    assert ids.count("jab_copy") == 1 and "new_action" not in ids


def test_new_creature_action(data):
    """A new move on a creature needs a description before it can be saved; then the template is valid."""
    from test_data import check_action

    async def test(app, pilot):
        o = next(o for o in app.owners if o.scope == "creature" and o.creature["id"] == "wolf")
        app.new_owner = o  # as if its node had been highlighted
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert "needs a description" in str(app.query_one("#problems", Static).render())
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert o.source.dirty
        app.rows["description"].query_one(Input).value = "snaps at the nearest limb"
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not o.source.dirty

    drive(make_app(data), test)
    files = R.load_entries(data / "common_creatures", "creatures", lambda t: t.get("id"))
    wolf = next(t for _, t in files if t["id"] == "wolf")
    assert R.check_creature(wolf) is None
    new = next(a for a in wolf["actions"] if a["id"] == "new_action")
    check_action(dict(new, source="character"))


def test_tree_groups_by_category(data):
    """Under each owner: one node per category, alphabetical, its actions sorted by id; editing the category or
    the id moves the action. The file keeps its own order."""
    from textual.widgets import Tree

    def layout(o):
        return [(c.data["category"], [str(x.label) for x in c.children]) for c in o.nodes["owner"].children]

    async def test(app, pilot):
        o, _ = find(app, "jab")
        cats = layout(o)
        assert [c for c, _ in cats] == sorted(c for c, _ in cats) == sorted({a["category"] for a in o.actions})
        assert all(ids == sorted(ids) for _, ids in cats)
        strikes = dict(cats)["strike"]
        assert {"jab", "cross", "haymaker"} <= set(strikes)
        a = await pick(app, pilot, "jab")
        app.rows["category"].query_one(Select).value = "dirty"
        await pilot.pause()
        assert "jab" in dict(layout(o))["dirty"] and "jab" not in dict(layout(o))["strike"]
        await until(pilot, lambda: app.query_one(Tree).cursor_node.data.get("action") is a)
        assert app.action is a
        app.rows["id"].query_one(Input).value = "aaa_jab"
        await pilot.pause()
        assert dict(layout(o))["dirty"][0] == "aaa_jab" and app.action is a
        tree = app.query_one(Tree)  # browsing with the keyboard still selects actions
        tree.focus()
        await pilot.press("down")
        await pilot.pause()
        assert app.action is tree.cursor_node.data["action"] is not a

    drive(make_app(data), test)
    ids = [a["id"] for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"]]
    assert ids[:3] == ["close_in", "back_off", "flee"]  # not saved, and saving wouldn't reorder anyway


def test_save_refused_on_errors(data):
    raw = common_file(data).read_bytes()

    async def test(app, pilot):
        await pick(app, pilot, "cross")
        app.rows["id"].query_one(Input).value = "jab"  # duplicate
        await pilot.pause()
        assert "duplicate id 'jab'" in str(app.query_one("#problems", Static).render())
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert app.owner.source.dirty

    drive(make_app(data), test)
    assert common_file(data).read_bytes() == raw


def test_sheet_save_keeps_the_fight_state(data):
    """A fight may have changed the sheet's status since the editor loaded it: only the actions are written."""
    sheet = data / "fighters" / "pete_rammer.json"

    async def test(app, pilot):
        o, a = next((o, a) for o in app.owners if o.scope == "sheet" for a in o.actions)
        app.select(o, a)
        await pilot.pause()
        app.rows["cost"].query_one(Input).value = "5"
        await pilot.pause()
        d = json.loads(sheet.read_text(encoding="utf-8"))
        d["current_status"]["hp"] = 1
        sheet.write_text(json.dumps(d, indent=2), encoding="utf-8")
        await pilot.press("ctrl+s")
        await pilot.pause()

    drive(make_app(data), test)
    d = json.loads(sheet.read_text(encoding="utf-8"))
    assert d["current_status"]["hp"] == 1 and d["actions"][0]["cost"] == 5
    assert not list((data / "mirror").iterdir())  # sheets aren't mirrored


def test_quit_with_unsaved_asks(data):
    async def test(app, pilot):
        await pick(app, pilot, "jab")
        app.rows["cost"].query_one(Input).value = "2"
        await pilot.pause()
        await pilot.press("ctrl+q")
        await pilot.pause()
        assert isinstance(app.screen, E.ConfirmScreen)
        await pilot.click("#no")
        await pilot.pause()
        assert app.is_running

    drive(make_app(data), test)


def test_stats_while_a_dialog_is_open(data):
    """The debounced stats can land while a confirm dialog is up: they still go to the editor's screen."""

    async def test(app, pilot):
        await pick(app, pilot, "jab")
        app.action_delete()
        await pilot.pause()
        app.gen += 1
        app.compute_stats()
        s = await stats(app, pilot)
        assert s["report"]["hit"] == 0.55 and isinstance(app.screen, E.ConfirmScreen)

    drive(make_app(data), test)


# --------------------------------------------------------------------------- stats panel


def test_stats_panel(data):
    async def test(app, pilot):
        await pick(app, pilot, "cross")
        s = await stats(app, pilot)
        assert s["report"]["hit"] == 0.45 and s["grid"][1][1] == 0.45
        assert {p["id"] for p, _ in s["peers"]} >= {"jab", "haymaker"} and "cross" not in {p["id"] for p, _ in s["peers"]}
        text = str(app.query_one("#stats", Static).render())
        assert "Hit 45%" in text and "> this one" in text
        app.rows["damage"].query_one(Input).value = "4d12"  # edits feed the figures
        s = await stats(app, pilot)
        assert s["report"]["avg_damage"] > 5
        assert "Look closer" in str(app.query_one("#stats", Static).render())
        app.query_one("#defender", Select).value = "base:9"
        s = await stats(app, pilot)
        assert s["report"]["hit"] < 0.45

    drive(make_app(data), test)


def test_main_parses_paths(monkeypatch, data):
    seen = {}
    monkeypatch.setattr(E.EditorApp, "run", lambda self: seen.update(common=self.common_root, mirror=self.mirror))
    monkeypatch.setattr(R, "COMMON_PATH", R.COMMON_PATH)
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", R.COMMON_CREATURES_PATH)
    assert E.main(["--common", str(data / "common_actions"), "--creatures", str(data / "common_creatures"),
                   "--fighters", str(data / "fighters"), "--no-mirror"]) == 0
    assert seen == {"common": data / "common_actions", "mirror": None}


# --------------------------------------------------------------------------- fighters and creatures


def owner(app, scope, label):
    return next(o for o in app.owners if o.scope == scope and o.label == label)


def fresh_sheet(data: Path, stem="pete_rammer") -> Path:
    """The fixture's sheet, reset to its starting status (the real one may be mid-fight)."""
    path = data / "fighters" / f"{stem}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    d["current_status"] = json.loads(json.dumps(d["starting_status"]))
    path.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def test_form_covers_the_character_fields():
    sheet_paths = {f.path for _, fs in E.SHEET_SECTIONS for f in fs}
    assert {f"stats.{k}" for k in R.STATS} | {"name", "tier", "style", "initiative"} <= sheet_paths
    creature_paths = {f.path for _, fs in E.CREATURE_SECTIONS for f in fs}
    assert R.CREATURE_KEYS - {"stats", "actions"} <= creature_paths
    assert all(f.help for _, fs in E.SHEET_SECTIONS + E.CREATURE_SECTIONS for f in fs)


def test_browsing_every_character_changes_nothing(data):
    async def test(app, pilot):
        for o in app.owners:
            if o.scope == "common":
                continue
            before = json.dumps(o.record())
            app.select_char(o)
            await pilot.pause()
            assert json.dumps(o.record()) == before, o.label
            assert app.main.query_one("#forms").current == f"form-{o.scope}"
        assert not any(o.source.dirty for o in app.owners)

    drive(make_app(data), test)


def test_sheet_edit_and_save_when_fresh(data):
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await pilot.pause()
        rows = app.char_rows["sheet"]
        rows["stats.END"].query_one(Input).value = "7"  # HP and stamina follow, as the builder made them
        await pilot.pause()
        assert o.record()["starting_status"]["max_hp"] == 32 and o.record()["starting_status"]["max_stamina"] == 17
        rows["willing_to_yield"].query_one(Checkbox).value = False
        rows["starting_status.holding"].query_one(Select).value = "baseball bat"
        rows["name"].query_one(Input).value = "Peter Rammer"
        await pilot.pause()
        assert o.label == "Peter Rammer" and "Peter Rammer" in str(o.nodes["owner"].label)
        assert any("stats sum 35" in w for w in app.char_problems(o)[1])  # over the fit budget now
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not o.source.dirty

    drive(make_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["name"] == "Peter Rammer" and d["stats"]["END"] == 7 and d["willing_to_yield"] is False
    assert d["starting_status"]["holding"]["name"] == "baseball bat"
    assert d["current_status"] == d["starting_status"]  # it was fresh: it follows
    R.load(str(path))


def test_sheet_mid_fight_keeps_its_state_until_reset(data):
    path = fresh_sheet(data)
    d = json.loads(path.read_text(encoding="utf-8"))
    d["current_status"]["hp"] = 3
    path.write_text(json.dumps(d, indent=2), encoding="utf-8")

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await pilot.pause()
        info = str(app.main.query_one("#info-sheet", Static).render())
        assert "Mid-fight: HP 3/28" in info and app.main.query_one("#reset-current").display
        app.char_rows["sheet"]["stats.STR"].query_one(Input).value = "8"
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert json.loads(path.read_text(encoding="utf-8"))["current_status"]["hp"] == 3  # kept
        await pilot.click("#reset-current")
        await pilot.pause()
        assert o.source.dirty and "will be reset" in str(app.main.query_one("#info-sheet", Static).render())
        await pilot.press("ctrl+s")
        await pilot.pause()

    drive(make_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["stats"]["STR"] == 8 and d["current_status"] == d["starting_status"]


def test_creature_edit_and_save(data):
    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await pilot.pause()
        rows = app.char_rows["creature"]
        rows["stats.AGI"].query_one(Input).value = "9"
        rows["hp"].query_one(Input).value = "30"
        await pilot.pause()
        assert "HP 30" in str(app.main.query_one("#info-creature", Static).render())
        rows["id"].query_one(Input).value = "bear"  # taken
        await pilot.pause()
        assert any("already has the id" in e for e in app.char_problems(o)[0])
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert o.source.dirty  # refused
        rows["id"].query_one(Input).value = "dire_wolf"
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not o.source.dirty

    drive(make_app(data), test)
    tpl = next(t for _, t in R.load_entries(data / "common_creatures", "creatures", lambda t: t.get("id"))
               if t["id"] == "dire_wolf")
    assert tpl["stats"]["AGI"] == 9 and tpl["hp"] == 30 and R.check_creature(tpl) is None


def test_character_json_tab(data):
    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await pilot.pause()
        shown = json.loads(app.main.query_one("#json").text)
        assert "actions" not in shown and shown["id"] == "wolf"
        app.main.query_one("#json").load_text(json.dumps(dict(shown, name="Grey Wolf")))
        app.apply_json()
        await pilot.pause()
        assert o.creature["name"] == "Grey Wolf" and o.creature["actions"] is o.actions and o.label == "Grey Wolf"

    drive(make_app(data), test)


def test_strength_panel(data):
    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await until(pilot, lambda: app.last_rating is not None, tries=200)
        r = app.last_rating
        assert r["rungs"] and "breakdown" in r
        text = str(app.main.query_one("#stats", Static).render())
        assert "Strength" in text and "What it uses most" in text
        assert not app.main.query_one(".matchup").display  # the action matchup is hidden for characters
        await pick(app, pilot, "jab")
        assert app.main.query_one(".matchup").display

    drive(make_app(data), test)


def test_highlighting_a_category_keeps_the_form(data):
    """Highlighting a category or a common file only says where New goes: the open creature (its pending
    rating) and the open action (its lint and tree place) stay on their own owner."""
    from textual.widgets import Tree

    async def test(app, pilot):
        tree = app.query_one(Tree)
        common = next(o for o in app.owners if o.scope == "common")
        wolf = owner(app, "creature", "Wolf")
        app.select_char(wolf)
        tree.focus()
        cat = next(iter(common.nodes["owner"].children))
        tree.move_cursor(cat)
        await until(pilot, lambda: app.new_owner is common)
        await pilot.pause(0.8)  # the creature's rating timer fires now
        await app.workers.wait_for_complete()
        assert app.mode == "creature" and app.owner is wolf and app.char is wolf.creature
        assert app.last_rating is not None
        bite = next(a for a in wolf.actions if a["id"] == "bite")
        app.select(wolf, bite)
        tree.move_cursor(list(common.nodes["owner"].children)[1])  # another node: the cursor has to move
        await until(pilot, lambda: app.new_owner is common)
        app.rows["id"].query_one(Input).value = "chomp"
        await pilot.pause()
        assert app.owner is wolf and id(bite) in wolf.nodes  # re-sorted under the wolf, not the common file
        assert not any("duplicate" in e for e in app.problems(app.owner, bite)[0])
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert app.action in common.actions  # New goes where the highlight was

    drive(make_app(data), test)


def test_tags_in_the_editor(data):
    """A fighter's tags are edited as a comma list; an action asking for a tag nobody carries gets a warning
    until someone does (unsaved edits count)."""
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        a = await pick(app, pilot, "jab")
        app.rows["requires.target_tags_any"].query_one(Input).value = "zz_welder+zz_large, zz_boss"
        await pilot.pause()
        assert a["requires"]["target_tags_any"] == [["zz_welder", "zz_large"], "zz_boss"]
        assert any("no fighter or creature is tagged zz_boss, zz_large, zz_welder" in w for w in app.problems(app.owner, a)[1])
        app.select_char(o)
        await pilot.pause()
        app.char_rows["sheet"]["tags"].query_one(Input).value = "zz_welder, zz_large"
        await pilot.pause()
        assert o.record()["tags"] == ["zz_welder", "zz_large"]
        jab_owner = next(x for x in app.owners if x.scope == "common")
        assert any("tagged zz_boss" in w and "zz_welder" not in w for w in app.problems(jab_owner, a)[1])
        app.char_rows["sheet"]["tags"].query_one(Input).value = "Welder"
        await pilot.pause()
        assert any("tags must be" in e for e in app.char_problems(o)[0])
        app.char_rows["sheet"]["tags"].query_one(Input).value = "zz_welder, zz_large"
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()

    drive(make_app(data), test)
    assert json.loads(path.read_text(encoding="utf-8"))["tags"] == ["zz_welder", "zz_large"]
    assert R.tags(R.load(str(path))) == {"zz_welder", "zz_large"}


def test_positional_fields_in_the_editor(data):
    """self_near / target_near are comma lists of map feature tags (warned when no map has one), drag is an int and
    charge a bool; emptying them removes the key."""

    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["requires.target_near"].query_one(Input).value = "wall, exit"
        await pilot.pause()
        assert a["requires"]["target_near"] == ["wall", "exit"]
        assert not any("feature" in w for w in app.problems(app.owner, a)[1])
        app.rows["requires.self_near"].query_one(Input).value = "wal"
        await pilot.pause()
        assert a["requires"]["self_near"] == ["wal"]
        assert any("no map has a feature tagged wal" in w for w in app.problems(app.owner, a)[1])
        app.rows["requires.self_near"].query_one(Input).value = ""
        await pilot.pause()
        assert "self_near" not in a["requires"]
        app.rows["charge"].query_one(Checkbox).value = True
        await pilot.pause()
        assert a["charge"] is True
        app.rows["charge"].query_one(Checkbox).value = False
        await pilot.pause()
        assert "charge" not in a
        app.rows["drag"].query_one(Input).value = "2"
        await pilot.pause()
        assert a["drag"] == 2 and any("drag" in e for e in app.problems(app.owner, a)[0])  # jab isn't a clinch action
        app.rows["drag"].query_one(Input).value = ""
        await pilot.pause()
        assert "drag" not in a

    drive(make_app(data), test)


# --------------------------------------------------------------------------- polish


def test_margin_only_where_a_roll_decides(data):
    """min_margin means nothing for on_miss_self, a hold's conditions and a self action's self_conditions: no box
    there (one already filled in stays, so it can be cleared)."""

    async def test(app, pilot):
        await pick(app, pilot, "haymaker")
        miss, hit = (app.rows[k].query_one(E.CondList) for k in ("on_miss_self", "on_hit"))
        hit.set_value(["dazed"])
        await pilot.pause()
        assert not miss.rows()[0].margin.display and hit.rows()[0].margin.display
        miss.set_value([{"cond": "off_balance", "min_margin": 2}])
        await pilot.pause()
        assert miss.rows()[0].margin.display  # filled in: shown, to clear it
        await pick(app, pilot, "guard")
        mine = app.rows["self_conditions"].query_one(E.CondList)
        assert not mine.rows()[0].margin.display
        await pick(app, pilot, "cross")
        mine.set_value(["off_balance"])
        await pilot.pause()
        assert mine.rows()[0].margin.display  # an opponent action: on a hit, so the margin counts

    drive(make_app(data), test)


def test_new_takes_the_highlighted_category(data):
    from textual.widgets import Tree

    async def test(app, pilot):
        tree = app.query_one(Tree)
        common = next(o for o in app.owners if o.scope == "common")
        tree.focus()
        node = next(n for n in common.nodes["owner"].children if n.data["category"] == "grapple")
        tree.move_cursor(node)
        await until(pilot, lambda: app.new_category == "grapple")
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert app.action["id"] == "new_action" and app.action["category"] == "grapple"
        await pick(app, pilot, "guard")  # next to an action: its category
        app.action_new()
        await pilot.pause()
        assert app.action["category"] == "defense"

    drive(make_app(data), test)


def test_rename_updates_the_matchup_lists(data):
    fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        await pick(app, pilot, "cross")
        defender = app.main.query_one("#defender", Select)
        key = next(v for label, v in app.matchup_options(False) if label == "fighter: Pete Rammer")
        defender.value = key
        app.select_char(o)
        await pilot.pause()
        app.char_rows["sheet"]["name"].query_one(Input).value = "Pete the Ram"
        await pilot.pause()
        labels = [str(label) for label, _ in defender._options]
        assert "fighter: Pete the Ram" in labels and "fighter: Pete Rammer" not in labels
        assert defender.value == key  # still the same fighter

    drive(make_app(data), test)


def test_sheet_json_shows_the_fight_state(data):
    from textual.widgets import TextArea

    path = fresh_sheet(data)
    d = json.loads(path.read_text(encoding="utf-8"))
    d["current_status"]["hp"] = 3
    path.write_text(json.dumps(d, indent=2), encoding="utf-8")

    async def test(app, pilot):
        status = app.main.query_one("#json-status", TextArea)
        app.select_char(owner(app, "sheet", "Pete Rammer"))
        await pilot.pause()
        assert status.display and status.read_only and json.loads(status.text)["hp"] == 3
        assert "current_status" not in json.loads(app.main.query_one("#json", TextArea).text)
        await pick(app, pilot, "cross")
        assert not status.display

    drive(make_app(data), test)


# --------------------------------------------------------------------------- grid fields


def test_move_and_push_fields(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        app.rows["move"].query_one(Select).value = "dash"
        app.rows["set_range"].query_one(Select).value = "clinch"
        await pilot.pause()
        assert a["move"] == "dash"
        assert "move and set_range can't be combined" in str(app.query_one("#problems", Static).render())
        app.rows["set_range"].query_one(Select).clear()
        app.rows["move"].query_one(Select).clear()  # back to none: removed
        app.rows["push"].query_one(Input).value = "2"
        await pilot.pause()
        assert "move" not in a and "set_range" not in a and a["push"] == 2
        app.rows["push"].query_one(Input).value = ""
        await pilot.pause()
        assert "push" not in a

    drive(make_app(data), test)


def test_speed_left_to_the_formula(data):
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await pilot.pause()
        rows = app.char_rows["sheet"]
        rows["stats.AGI"].query_one(Input).value = "7"
        rows["speed"].query_one(Input).value = "6"
        await pilot.pause()
        info = lambda: str(app.main.query_one("#info-sheet", Static).render())  # noqa: E731
        assert o.record()["speed"] == 6 and "speed 6 (formula 4)" in info()
        rows["speed"].query_one(Input).value = ""
        await pilot.pause()
        assert "speed" not in o.record() and "speed 4 (formula)" in info()
        await pilot.press("ctrl+s")
        await pilot.pause()

    drive(make_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["stats"]["AGI"] == 7 and "speed" not in d
