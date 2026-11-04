"""The editor's record half (actions, fighters, creatures) in Textual: what is left of it here.

The forms, the right column and the area's logic are the editor presenter's (`fights.present.editor.presenter`,
`fights.present.editor.records`), drawn in Textual by the adapter; this module re-exports the moved names and keeps
the rating's resource tracker, which must start before the app takes over stderr.
"""

from __future__ import annotations

import os

from fights.present.editor.records import (  # re-exported: the record half's pure part moved there
    RATING_JOBS,
    NEW_ACTION,
    TOGGLE_DEFAULTS,
    NEW_AREA,
    AIM_RANGE,
    new_sheet_data,
    TIER_SLACK,
    pct,
    render_stats,
    _stats_damage,
    _stats_effects,
    _stats_peers,
    render_rating,
    render_extras,
    lint_text,
    info_text,
    Edit,
    VISIBILITY_PATHS,
    action_row_shown,
    area_shown,
    step_list_shown,
    apply_action_field,
    area_follows,
    apply_char_field,
    rating_input,
    roster_sheets,
    rating_extras,
    run_rating,
    rating_progress_text,
    RATING_BUSY,
    RATING_FIX,
    fighter_for,
    peers_of,
    run_stats,
    check_new_fighter,
    new_fighter_asks,
    add_sheet,
    fighter_copy,
    fighter_users,
    creature_users,
    drop_owner,
    creature_sources,
    creature_ids,
    check_new_creature,
    new_creature_asks,
    new_creature,
    add_creature,
    creature_copy,
    unique_id,
    new_action,
    remove_action,
    merge_char_json,
)


def start_rating_tracker() -> None:
    """Start multiprocessing's resource tracker for the rating's worker processes, on POSIX only.

    The rating's worker processes need multiprocessing's resource tracker on POSIX, and it can't start once the app
    has taken over stderr. Windows has none (ensure_running() fails there on _posixsubprocess).
    """
    if RATING_JOBS > 1 and os.name == "posix":
        from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only with jobs

        resource_tracker.ensure_running()
