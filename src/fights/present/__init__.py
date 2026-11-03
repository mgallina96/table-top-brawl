"""Presenters: a screen's state, keys and view in plain Python, drawn by a host (Textual today, the web next).

`kit` is what a screen shows (plain data), `events` what happens to it, `behave` how the interactive components
answer keys (Textual's behaviour, written once for the hosts that don't have Textual's widgets), `keys` the binding
rows, panel keys and the key router, `focus` the focus order, `presenter` the `Presenter`, its `Context` and the
`Program` a host runs. `fights.present` imports neither Textual, nor `fights.ui`, nor `fights.web`
(`tests/test_layout.py`); the Textual adapter is `fights.ui.presenter_host`, the test harness `tests/present.py`.
"""
