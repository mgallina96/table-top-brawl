"""The editor's dialogs as data: what a New, Folder or Rename dialog asks (`Ask`).

The editor presenter's dialogs read these specs.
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
