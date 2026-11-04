"""The legend dialog moved to the editor presenter (`fights.present.editor.legend`, web-editor-maps).

The pure helpers are `fights.present.editor.maps`', re-exported here where the old code took them.
"""

from fights.present.editor.maps import (  # re-exported: moved to the model (web-editor-maps)
    STAT_SPECS,
    DETAIL_KEYS,
    EFFECT_ORDER,
    effect_canon,
)
from fights.engine.vocab import STATS  # re-exported: the legend's stats, as the old dialog imported them
