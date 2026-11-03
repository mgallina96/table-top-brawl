"""Moved to `fights.present.fight.keys` (web-fight); this module re-exports its names, private ones too."""

from fights.present.fight import keys as _moved

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})
