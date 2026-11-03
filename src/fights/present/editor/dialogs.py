"""The editor's dialogs as data: what a New, Folder or Rename dialog asks (`Ask`), for both hosts.

The Textual editor's `AskScreen` (`fights.ui.editor.dialogs`, which re-exports `Ask`) draws a dialog from these; the
editor presenter's dialogs read the same specs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Ask:
    """One value a dialog asks for: an Input ("input"), a Select ("select") or a Tick ("tick").

    One value a dialog asks for: an Input (`kind` "input"), a Select ("select", `options` [(label, value)]) or a Tick
    ("tick", `label`).
    """

    key: str
    kind: str = "input"
    label: str = ""
    default: object = None
    options: list | None = None
    placeholder: str = ""
