"""The editor's object area in Textual: what is left of it here (the names other code still reads).

A common object (<setting>/common/objects/*.json, an entry of a file's `objects` list) is what a fighter can pick up,
swing or throw. Its form, lint, summary, New, Copy and Delete are the editor presenter's
(`fights.present.editor.objects`, drawn in Textual by the adapter); its words are re-exported here.
"""

from __future__ import annotations

from fights.present.editor.objects import object_words, stack_words  # re-exported

__all__ = ["object_words", "stack_words"]
