"""Moved to `fights.present.fight.layout` (web-fight); this module re-exports its names, private ones too."""

from fights.present.fight import layout as _moved

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})
