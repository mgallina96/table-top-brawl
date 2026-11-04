"""A container in the editor's object form (the money-and-loot change's "a container in the object form")."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select

from test_editor import data, make_app  # noqa: F401  (fixtures)
from test_editor import drive as drive_editor
from test_editor_records import obj_row, objects_file, open_object, problems_text
from fight_harness import press, settled, until
import editor_harness as EH
from editor_harness import editor_app


def test_a_container_in_the_object_form(data):  # noqa: F811  the fixture
    async def test(app, pilot):
        doc = await open_object(app, pilot, "till")
        assert obj_row(app, "lock.dc").query_one(Input).value == "7"
        assert obj_row(app, "lock.stat").query_one(Select).value == "TEC|STR"
        obj_row(app, "contents").query_one(Input).value = "money, bandage"
        await until(pilot, lambda: [o["name"] for o in doc.obj.get("contents") or []] == ["money", "bandage"])
        obj_row(app, "lock.stat").query_one(Select).clear()
        await until(pilot, lambda: "lock" not in doc.obj)
        assert obj_row(app, "lock.dc").query_one(Input).value == ""
        assert "no problems" in problems_text(app)
        obj_row(app, "contents").query_one(Input).value = ""
        await until(pilot, lambda: doc.obj.get("contents") == [])  # a container always holds a list
        assert "no problems" in problems_text(app)
        await press(pilot, "ctrl+s")
        await settled(pilot)

    drive_editor(editor_app(data), test)
    saved = next(
        o for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"] if o["name"] == "till"
    )
    assert saved == {"name": "till", "tags": ["bulky", "container"], "contents": []}
