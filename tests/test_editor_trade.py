"""An object's value in the editor's object form (the trade change's task 3.4; a preset's pack is edited in the
scenario's JSON tab)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input

from test_editor import data, make_app  # noqa: F401  (fixtures)
from test_editor import drive as drive_editor
from test_editor_records import obj_row, objects_file, open_object, problems_text
from fight_harness import press, settled, until
import editor_harness as EH
from editor_harness import editor_app


def test_a_value_in_the_object_form(data):  # noqa: F811  the fixture
    async def test(app, pilot):
        doc = await open_object(app, pilot, "painkillers")
        obj_row(app, "value").query_one(Input).value = "8"
        await until(pilot, lambda: doc.obj.get("value") == 8)
        assert "no problems" in problems_text(app)
        await press(pilot, "ctrl+s")
        await settled(pilot)

    drive_editor(editor_app(data), test)
    saved = next(
        o for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"] if o["name"] == "painkillers"
    )
    assert saved["value"] == 8


def test_money_has_no_value_in_the_form(data):  # noqa: F811  the fixture
    async def test(app, pilot):
        doc = await open_object(app, pilot, "money")
        obj_row(app, "value").query_one(Input).value = "1"
        await until(pilot, lambda: doc.obj.get("value") == 1)
        await until(pilot, lambda: "money has no value" in problems_text(app))

    drive_editor(editor_app(data), test)
