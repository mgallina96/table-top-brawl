"""The web front end (web spike, wave 0 of next_features/10_web_v3_roadmap.md): a read-only replay viewer.

server.py serves the committed client bundle (static/) and protocol v0 on /ws; replay.py is the replay presenter;
spans.py puts Rich text on the wire; theme.py exports Textual's textual-dark tokens at build time. Spike code: waves 1
to 3 reshape it. The package never imports Textual itself (theme.py, a build-time tool, aside).
"""
