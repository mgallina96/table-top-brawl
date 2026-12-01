"""The tileset form moved to the editor presenter (`fights.present.editor.tileform`, web-editor-maps).

The pure helpers are `fights.present.editor.maps`', re-exported here where the old code took them.
"""

from fights.present.editor.maps import (  # re-exported: moved to the model (web-editor-maps)
    ASCII,
    GLYPH_LEN,
    TILE_KEYS,
    LINES_CHOICES,
    FLAMES_CHOICES,
    LIQUID_CHOICES,
    WET_CHOICES,
    TILE_HELP,
    live,
    colour_ok,
    tile_prompt,
    preview_text,
)
