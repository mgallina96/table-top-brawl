"""The scenario form's difficulty panel: its state and worker are the scenario area's now (`ScenarioArea`).

The level, and the difficulty for the fighters typed in the form's "Rate for" field, come from a worker 0.6 s after
the edits settle (`fights.present.editor.scnform`); what they say is `fights.present.editor.scenarios`'
(re-exported here).
"""

from __future__ import annotations

from fights.present.editor.scenarios import DELAY, LISTS, SHOWN_FIGHTERS, render_difficulty  # re-exported

__all__ = ["DELAY", "LISTS", "SHOWN_FIGHTERS", "render_difficulty"]
