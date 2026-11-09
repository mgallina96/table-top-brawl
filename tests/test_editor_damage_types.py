"""The editor's damage-type fields (the `damage-types` change): a step's type and extra parts, a creature's `immune`.

Scenarios "A burning blade" and "A resistant creature" of the editor spec; "A new vest" is in tests/test_editor_records.py.
"""

from __future__ import annotations

import json

from textual.widgets import Input, Select

from editor_harness import editor_app
from fight_harness import press, settled, until
from fights.engine import resolve as R
from fights.ui.editor.dialogs import Tick
from test_editor import common_file, data, drive, owner, pick  # noqa: F401  (fixtures)


def test_a_burning_blade(data):
    """editor, "A burning blade": a damage step's type and an extra part, written as the step's `type` and `also`."""

    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        damage = app.step_lists["on_hit"].blocks[0]
        damage.rows["type"].query_one(Select).value = "slashing"
        damage.rows["also"].query_one(Input).value = "1d4"  # half typed: no damage type yet, nothing written
        await settled(pilot)
        assert "also" not in a["on_hit"][0]
        damage.rows["also"].query_one(Input).value = "1d4 fire"
        await until(pilot, lambda: a["on_hit"][0].get("also") == [{"dice": "1d4", "type": "fire"}])
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty

    drive(editor_app(data), test)
    saved = json.loads(common_file(data).read_text(encoding="utf-8"))["actions"]
    step = next(a for a in saved if a["id"] == "cross")["on_hit"][0]
    assert step["type"] == "slashing" and step["also"] == [{"dice": "1d4", "type": "fire"}]


def test_a_resistant_creature(data):
    """editor, "A resistant creature": ticking `fire` under `immune` writes `"immune": ["fire"]` on the entry."""

    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await settled(pilot)
        row = app.char_rows["creature"]["immune"]
        next(t for t in row.query(Tick) if t.name == "fire").value = True
        await until(pilot, lambda: o.creature.get("immune") == ["fire"])
        await press(pilot, "ctrl+s")
        assert not o.source.dirty

    drive(editor_app(data), test)
    tpl = next(
        t for _, t in R.load_entries(data / "common_creatures", "creatures", lambda t: t.get("id")) if t["id"] == "wolf"
    )
    assert tpl["immune"] == ["fire"] and R.check_creature(tpl) is None
