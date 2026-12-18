"""The web front end, the programs' only one since v3: the host serving presenter programs to browser tabs.

host.py runs a program's presenters for a tab; server.py serves the committed client bundle (static/) and the
protocol on /ws; tree.py and spans.py put the presenters' views and Rich text on the wire; replay.py is the fight
folder viewer, iconlab.py the icon preview. theme.json holds the one theme's tokens (Textual's textual-dark, frozen at
the cut-over; web/client/src/theme.css holds the same values).
"""
