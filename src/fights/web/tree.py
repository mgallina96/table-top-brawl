"""Protocol v2's view: a presenter's component tree as JSON, the patch from one tree to the next, the footer's keys.

`Serializer.screen(presenter)` turns a view into nodes: per component its kind (`k`, the kit class's name), its key
(`id`: its own id, else its parent's key and its place, `parent/2`), its style (`style`), classes (`cls`), parts
(`parts`), focus style (`fs`), tooltip (`tip`), whether it reports its size (`rs`) and takes the focus (`f`), its
own fields, and its children (`c`; for a tab set, a switcher and a section only what is shown). Rich `Text` goes
as lines of spans (`spans.text_lines()`): each span `[text, style]` with only what the text sets (`fg`, `bg`
resolved through MONOKAI; `b`, `i`, `u`, `s`, `d` dim, `r` reverse), the rest the client's.

`diff(old, new)` gives the ops from the tree a client holds to the next: `set` (a node's changed fields, `del` those
gone), `replace` (a node whose children changed in number, kind or key, sent whole), `log` (a log's lines: how
many dropped from the front, the lines written since), `ground` (a map's marks appended, ground_op()), `cells` (a
map's cells that changed, `[x, y, glyph, fg, bg, flags]`), `floor` (the same for its 3D view's floor, web-map-3d).
An unchanged node sends nothing.

The footer's keys are worked out here (`footer_bindings()`): the bindings Textual's Footer shows, in its order.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

from rich.text import Text

from fights.present import keys as KY
from fights.present import kit as K
from fights.present.style import as_text
from fights.web import spans as SP

if TYPE_CHECKING:
    from collections.abc import Iterable

    from fights.present.presenter import Presenter, Program

# the keys a focused widget binds itself (Textual 8.2's merged BINDINGS, in order): they shadow the screen's in the
# footer (a list's left and right are its ScrollView's: a round robin's matchdays don't show while it is focused)
LIST_KEYS = (
    "up",
    "down",
    "left",
    "right",
    "home",
    "end",
    "pageup",
    "pagedown",
    "ctrl+pageup",
    "ctrl+pagedown",
    "enter",
)
WIDGET_KEYS = {
    "options": LIST_KEYS,
    "selection": (*LIST_KEYS, "space"),
    "button": ("enter",),
    "scroll": (
        "up",
        "down",
        "left",
        "right",
        "home",
        "end",
        "pageup",
        "pagedown",
        "ctrl+home",
        "ctrl+end",
        "ctrl+pageup",
        "ctrl+pagedown",
    ),
    "input": (
        "left",
        "shift+left",
        "ctrl+left",
        "ctrl+shift+left",
        "right",
        "shift+right",
        "ctrl+right",
        "ctrl+shift+right",
        "backspace",
        "home,ctrl+a",
        "end,ctrl+e",
        "shift+home",
        "shift+end",
        "delete,ctrl+d",
        "enter",
        "ctrl+w",
        "ctrl+u",
        "ctrl+f",
        "ctrl+k",
        "ctrl+x",
        "ctrl+c",
        "ctrl+v",
    ),
    "code": (  # TextArea.BINDINGS (8.2): ctrl+e there puts the app's Export first in the footer
        "up",
        "down",
        "left",
        "right",
        "ctrl+left",
        "ctrl+right",
        "home,ctrl+a",
        "end,ctrl+e",
        "pageup",
        "pagedown",
        "ctrl+shift+left",
        "ctrl+shift+right",
        "shift+home",
        "shift+end",
        "shift+up",
        "shift+down",
        "shift+left",
        "shift+right",
        "f6",
        "f7",
        "backspace",
        "ctrl+w,ctrl+backspace,alt+backspace",
        "delete,ctrl+d",
        "alt+delete",
        "ctrl+x,super+x",
        "ctrl+c,super+c",
        "ctrl+v",
        "ctrl+u,super+backspace",
        "ctrl+k",
        "ctrl+shift+k",
        "ctrl+z,super+z",
        "ctrl+y,super+y",
    ),
}
APP_KEYS = (KY.Binding("ctrl+c", "help_quit", show=False),)  # under every program's bindings, as the TUI had it
MAP_KIND = "map"
CODE_KEPT = ("escape",)  # the keys a code editor sends on (with the program's priority bindings), not its own
TEXT_CACHE_SIZE = 8192  # wire texts kept (a view is built again after every event; its texts mostly aren't new)
_TEXTS: dict[tuple, list] = {}


FOCUS_KINDS: tuple[tuple[type, str], ...] = (  # a subclass before its class (a selection list is a list)
    (K.SelectionList, "selection"),
    (K.OptionList, "options"),
    (K.Button, "button"),
    (K.Input, "input"),
    (K.CodeEditor, "code"),
    (K.Map, MAP_KIND),
)


def focus_kind(c: K.Component | None) -> str | None:
    """The widget kind of a focused component, as the footer's keys read it (`options`, `input`, `scroll` ...)."""
    if isinstance(c, K.Pane):
        return focus_kind(c.body[0]) if c.is_list else ("scroll" if c.scroll else None)
    return next((kind for cls, kind in FOCUS_KINDS if isinstance(c, cls)), None)


def footer_bindings(
    presenter: Presenter, program_bindings: Iterable[KY.Binding], view: K.Component | None = None
) -> list[KY.Binding]:
    """The bindings Textual's Footer shows, in its order.

    The focused widget's own keys first (they shadow the screen's, unless the screen's is a priority binding), then
    the screen's, then the app's; the shown ones, one per action. `view`: the presenter's, when the caller has it.
    """
    comp = presenter.focused_component()
    kind = focus_kind(comp)
    chain: list[list[KY.Binding]] = []
    open_choice = isinstance(comp, K.Select) and comp.expanded
    if open_choice:  # the open overlay has the focus: SelectOverlay's keys
        chain.append([*(KY.Binding(k, f"_widget_{k}", show=False) for k in LIST_KEYS),
                      KY.Binding("escape", "dismiss", "Dismiss menu")])  # fmt: skip
    elif kind in WIDGET_KEYS:
        chain.append([KY.Binding(k, f"_widget_{k}", show=False) for k in WIDGET_KEYS[kind]])
    if kind == MAP_KIND:  # the map's own bindings (Go there, Stay, Recentre, Overview)
        own = comp.bindings if isinstance(comp, K.Map) else ()
        state = presenter.maps.get(comp.id or "") if comp is not None else None
        chain.append(KY.merged_bindings(state.keys if state is not None else (), own))  # its owner's keys over them
    chain.extend(KY.scoped_chain(presenter, view))  # the panes holding the focus, innermost first
    chain.append(list(presenter.BINDINGS))
    chain.append([*program_bindings, *APP_KEYS])
    if presenter.MODAL:
        chain = chain[: 1 + (1 if open_choice or kind in WIDGET_KEYS else 0)]
    active: dict[str, KY.Binding] = {}
    for bindings in chain:
        for b in bindings:
            for key in b.keys:
                if key in active:
                    if b.priority and not active[key].priority:
                        active[key] = b
                else:
                    active[key] = b
    seen: dict[str, KY.Binding] = {}
    for b in active.values():
        if b.show and b.action not in seen:
            seen[b.action] = b
    return list(seen.values())


def header_titles(view: K.Root, program: Program) -> tuple[str, str]:
    """The header's title and sub-title: the program's, the view's header's when it gives them."""
    header = next((c for c in K.walk(view) if isinstance(c, K.Header)), None)
    sub = header.sub_title if header is not None and header.sub_title is not None else program.SUB_TITLE
    title = header.title if header is not None and header.title is not None else program.TITLE
    return title, sub


def text(value: Text | str) -> list:
    """A Rich text (a str read as markup) as lines of spans (spans.text_lines()), kept for the next view."""
    t = as_text(value)
    key = (t.plain, tuple(t.spans), str(t.style))
    if (hit := _TEXTS.get(key)) is not None:
        return hit
    if len(_TEXTS) >= TEXT_CACHE_SIZE:
        _TEXTS.clear()
    _TEXTS[key] = out = SP.text_lines(t)
    return out


def cards_json(cards: Iterable[K.FighterCard]) -> list[dict]:
    """A fighters' bar's cards for the client, each without what it leaves at its default."""
    out = []
    for c in cards:
        own = {f.name: getattr(c, f.name) for f in dataclasses.fields(c) if getattr(c, f.name) != f.default}
        out.append({k: [list(x) for x in v] if isinstance(v, tuple) else v for k, v in own.items()})
    return out


def beside_field(value: object) -> tuple[str, list]:
    """What a motion's frame gives another component (kit.Map's `beside`): the node's field and its value there."""
    return ("cards", cards_json(value)) if isinstance(value, tuple) else ("text", text(value))  # type: ignore[arg-type]


def text_flags(value: Text | str) -> dict:
    """A Rich text's own drawing flags: `nw` (no wrap) and `el` (cut with an ellipsis)."""
    if isinstance(value, str):
        return {}
    out = {}
    if value.no_wrap:
        out["nw"] = 1
    if value.overflow == "ellipsis":
        out["el"] = 1
    return out


CUT_KEPT = 24  # the maps' texts whose cells a serializer keeps (each level's text and its floor, a few maps)


class Serializer:
    """A presenter's view as protocol v2's nodes (see the module's docstring).

    `versions` and `held` are the session's: each field's version and the value the client holds, so a value the
    presenter set raises its field's version (the client replaces what it shows) and an edit's value doesn't.
    """

    def __init__(self, program: Program, versions: dict[str, int], held: dict[str, str]) -> None:
        """A serializer for `program`'s screens, with the session's field versions."""
        self.program = program
        self.versions = versions
        self.held = held
        self.logs: dict[int, tuple[K.LogBuffer, dict[int, list]]] = {}  # each buffer's lines on the wire, by index
        self.cut: list[tuple[object, list]] = []  # the maps' texts last cut into cells, with the cells (map_cells())

    def screen(self, presenter: Presenter, view: K.Root | None = None) -> dict:
        """The tree of `presenter`'s view (`view`: when the caller has it)."""
        self.presenter = presenter
        self.view = presenter.view() if view is None else view
        return self.node(self.view, "root")

    def node(self, c: K.Component, key: str) -> dict:
        """Component `c` (keyed `key` when it has no id) and what it shows."""
        cid = c.id or key
        out: dict = {"k": type(c).__name__, "id": cid}
        if c.style:
            out["style"] = c.style
        if c.classes:
            out["cls"] = c.classes
        if c.parts:
            out["parts"] = c.parts
        if c.focus_style:
            out["fs"] = c.focus_style
        if c.tooltip:
            out["tip"] = c.tooltip
        if K.reports_size(c):
            out["rs"] = 1
        if c.focusable:
            out["f"] = 1
        self.fields(c, out)
        kids = self.shown(c)
        if kids:
            out["c"] = [self.node(x, f"{cid}/{i}") for i, x in enumerate(kids)]
        return out

    def shown(self, c: K.Component) -> tuple[K.Component, ...]:
        """The children sent: what a tab set, a switcher or a section shows; every child of the others."""
        if isinstance(c, (K.Tabs, K.Switcher, K.Collapsible)):
            return c.shown_children
        return c.children

    def fields(self, c: K.Component, out: dict) -> None:  # noqa: PLR0912, PLR0915  one case per kind
        """The kind's own fields of `c` into `out`."""
        p = self.presenter
        match c:
            case K.Pane():
                out |= {"title": c.border_title, "sub": c.subtitle} | ({"scroll": 1} if c.scroll else {})
                if c.keys:
                    out["keys"] = c.keys
                if c.is_list:
                    out["list"] = 1
            case K.Static():
                out["text"] = text(c.text)
                out |= text_flags(c.text)
            case K.Log():
                self.log(c, out)
            case K.Button():
                out |= {"label": c.label, "variant": c.variant} | ({"compact": 1} if c.compact else {})
            case K.OptionList():
                out["options"] = [option(o) for o in c.options]
                out["hl"] = c.highlighted
                if isinstance(c, K.SelectionList):
                    out["sel"] = list(c.selected)
            case K.Input():
                self.field(c, out)
            case K.Select():
                out |= {
                    "options": [list(o) for o in c.options],
                    "value": c.value,
                    "prompt": c.prompt,
                    "blank": 1 if c.allow_blank else 0,
                    "open": 1 if c.expanded else 0,
                    "label": c.label,
                    "hl": p.highlighted.get(c.id or ""),
                } | ({"compact": 1} if c.compact else {})
            case K.Checkbox():
                out |= {"label": c.label, "value": 1 if c.value else 0} | ({"compact": 1} if c.compact else {})
            case K.Tree():
                out |= {"nodes": [tree_node(n) for n in c.nodes], "cursor": c.cursor}
            case K.Tabs():
                out |= {"panes": [[t.id, t.label] for t in c.panes], "active": c.active_id}
            case K.Switcher():
                out["current"] = c.current
            case K.Collapsible():
                out |= {"title": c.title, "collapsed": 1 if c.collapsed else 0}
            case K.CodeEditor():
                self.code(c, out)
            case K.Header():
                title, sub = header_titles(self.view, self.program)
                out |= {"title": title, "sub": sub}
            case K.FighterBar():
                out["cards"] = cards_json(c.cards)
                if c.faces:  # fighter-faces: a patch has them only when one comes or goes
                    out["faces"] = c.faces
            case K.Footer():
                rows = footer_bindings(p, self.program.BINDINGS, self.view)
                out["keys"] = [[KY.key_display(b), b.description, b.keys[0]] for b in rows]
            case K.Map():
                self.map_fields(c, out)
            case K.Level():
                self.level(c, out)
            case K.Panes():
                out |= panes_json(c)

    def map_fields(self, c: K.Map, out: dict) -> None:
        """A map: what its view is made from, and what it draws (its levels do, on a map with more than one)."""
        out |= {
            "map_id": c.map_id,
            "shade": c.shade if isinstance(c.shade, str) else [list(x) for x in sorted(c.shade)],
            "home": as_list(c.home),
            "actor": as_list(c.actor),
            "name": c.name,
            "jumps": [list(x) for x in c.jumps],
            "cursor": as_list(c.cursor),
            "cursor_look": c.cursor_look,
            "look": as_list(c.look),
            "view_keys": c.view_keys or {},
            "free_keys": c.free_keys or {},
            "tip": as_list(c.tip),
            "rulers": c.rulers,
            "offscreen": c.offscreen,
            "opens": c.opens,
        }
        if c.fixed_zoom:
            out |= {"zoom": c.zoom, "fixed_zoom": True}  # a still, the icon preview: the zoom keys leave it alone
        if c.guides:
            out["guides"] = True  # icon-preview: the grid and the baselines over the map
        if any(p.ground is not None for p in c.levels or (c,)):  # a layers client's
            out["picking"] = bool(c.picking)  # side-overlay: shown for a pick, whatever the key says
        if not c.levels:
            out["origin"] = list(c.origin)
            self.level_fields(c, out)

    def level(self, c: K.Level, out: dict) -> None:
        """A level of a map: where it is, and what it draws once it is in (MapState.whole)."""
        out |= {"z": c.z, "name": c.name, "size": list(c.size), "origin": list(c.origin)}
        if c.text:
            self.level_fields(c, out)

    def level_fields(self, c: K.MapLayers, out: dict) -> None:
        """What one level draws: its cells, who is on the others, its callouts, its ground layers, its 3D floor."""
        out |= {
            "cells": self.map_cells(c.text),
            "elsewhere": [list(x) for x in c.elsewhere],
            "calls": calls_json(c.calls),
        }
        if c.ground is not None:  # web-ground-layers: the marks and the fog, for the client to draw
            out |= {
                "ground": [list(m) for m in c.ground],
                "round": int(c.round),  # stacking-marks: the marks' age is measured against it
                "fresh_from": int(c.fresh_from),  # the first entry the change shown made (its arrival animates)
                "raised": [list(x) for x in c.raised],
                "living": [list(x) for x in c.living],
                "lying": [list(x) for x in c.lying],
                "covered": [list(x) for x in c.covered],  # web-map-3d
                "fog": dict(c.fog) if c.fog else None,
                "mark_style": dict(c.mark_style or {}),
                "liquid": {k: [list(x) for x in cells] for k, cells in (c.liquid or {}).items()},  # liquid-surfaces
                "wet": wet_json(c.wet),  # wet-surfaces
                "spills": {k: [list(x) for x in cells] for k, cells in (c.spills or {}).items()},  # spills
                "flames": [list(x) for x in c.flames],  # standing-flames
                "cold": [list(x) for x in c.cold],  # gore-effects
                "gore": bool(c.gore),  # gore-effects: the client draws the gore effects
                "gore_overkill": bool(c.gore_overkill),  # overkill-unbound: its raised caps
                "gore_most_covered": float(c.gore_most_covered),  # web-map-3d: the stains on the cards
                "gore_spare_face": float(c.gore_spare_face),
                "rips": {f: [list(r) for r in rips] for f, rips in (c.rips or {}).items()},  # torn-clothes
                "tearing": float(c.tearing),
                "shoes_slip": float(c.shoes_slip),
                "paths": [{"kind": k, "cells": [list(x) for x in cells]} for k, cells in c.paths],
                "figures": [list(f) for f in c.figures],  # creature-icons
                "icons": {
                    n: [[cls, tag, dict(a), bool(d)] for cls, tag, a, d in s] for n, s in (c.icons or {}).items()
                },
                "baselines": {n: float(b) for n, b in (c.baselines or {}).items()},  # glyph-icons
                "upright": list(c.upright),  # one-cell humanoids: a person's height in 3D
                "portraits": dict(c.portraits or {}),  # fighter-portraits
                "portrait_of": dict(c.portrait_of or {}),
                "falls": {f: list(x) for f, x in (c.falls or {}).items()},  # map-3d-ragdoll
                "lost": {f: list(x) for f, x in (c.lost or {}).items()},  # dismemberment
                "twitches": {f: list(x) for f, x in (c.twitches or {}).items()},
            }
        if c.light is not None:  # web-dynamic-lighting: the client's light pass
            out["light"] = light_json(c.light)
        if c.floor is not None:
            out["floor"] = self.map_cells(c.floor)
        if c.solids is not None:  # web-map-3d: with the floor, what the 3D view draws besides
            out["solids"] = solids_json(c.solids)

    def map_cells(self, value: Text | str) -> list:
        """A map's drawn text as rows of `[glyph, fg, bg, flags]` (spans.cells()), kept by the text they are cut from.

        A presenter gives the same Text while its map is unchanged, so a message that leaves the map alone cuts none.
        """
        for kept, cells in self.cut:
            if kept is value:
                return cells
        cells = map_cells(value)
        self.cut = [*self.cut[1 - CUT_KEPT :], (value, cells)]
        return cells

    def field(self, c: K.Input, out: dict) -> None:
        """A text field: its value and version, placeholder, type, limits, suggestions, validity and selection."""
        cid = c.id or ""
        p = self.presenter
        if self.held.get(cid) != c.value:  # the presenter set it: the client's value is replaced
            self.versions[cid] = self.versions.get(cid, 0) + 1
            self.held[cid] = c.value
        valid = c.valid if c.valid_range is not None or cid not in p.validated else c.checks_out
        out |= {"value": c.value, "v": self.versions.get(cid, 0), "ph": c.placeholder, "type": c.type}
        if c.compact:
            out["compact"] = 1
        if c.password:
            out["pw"] = 1
        if c.max_length:
            out["ml"] = c.max_length
        if c.suggestions:
            out["sug"] = list(c.suggestions)
        if not valid:
            out["invalid"] = 1
        if p.field_selected == cid and c.value:
            out["selall"] = 1

    def code(self, c: K.CodeEditor, out: dict) -> None:
        """A code editor: its text (the presenter's latest) and version, the keys it sends on, its wrapping."""
        value = self.presenter.values.get(c.id or "", c.text)
        priority = [b.key for b in (*self.program.BINDINGS, *self.presenter.BINDINGS) if b.priority]
        out |= {
            "text": value if isinstance(value, str) else c.text,
            "v": c.version,
            "keep": sorted({*CODE_KEPT, *(k for b in priority for k in b.split(","))}),
        }
        if c.soft_wrap:
            out["wrap"] = 1
        if c.language:
            out["lang"] = c.language

    def log(self, c: K.Log, out: dict) -> None:
        """A log: its lines (each text's lines; a text once turned into spans is kept by its index), how to follow."""
        buf = c.buffer
        kept = self.logs.get(id(buf))
        if kept is None or kept[0] is not buf:
            kept = self.logs[id(buf)] = (buf, {})
        cache = kept[1]
        base = buf.written - len(buf.lines)
        lines: list = []
        for i, t in enumerate(buf.lines):
            if (wire := cache.get(base + i)) is None:
                wire = cache[base + i] = text(t)
            lines.extend(wire)
        for gone in [i for i in cache if i < base]:
            del cache[gone]
        out |= {"lines": lines, "base": base, "n": buf.written, "follow": c.follow, "mw": c.min_width}
        out["counts"] = [len(cache[base + i]) for i in range(len(buf.lines))]
        if c.wrap:
            out["wrap"] = 1
        if c.selectable:
            out["selectable"] = 1


def panes_json(c: K.Panes) -> dict:
    """The fight's panes: their roles, the page's keys, what of the layout is the host's (kit.Panes)."""
    return {
        "layout": c.layout,
        "roles": c.roles,
        "switches": c.switches,
        "acts": list(c.acts),
        "opens": list(c.opens),
        "home": list(c.home),
        "names": c.names,
        "beside": c.beside,
        "strip": c.strip,
        "fight": c.fight,
        "back": c.back,
    }


def option(o: K.Option) -> list:
    """An option on the wire: `[id, lines, disabled, tooltip, flags]`."""
    return [o.id, text(o.label), 1 if o.disabled else 0, o.tooltip, text_flags(o.label)]


def tree_node(n: K.TreeNode) -> list:
    """A tree node on the wire: `[id, lines, children, expanded, can expand]`."""
    return [n.id, text(n.label), [tree_node(x) for x in n.children], 1 if n.expanded else 0, 1 if n.can_expand else 0]


def wet_json(wet: dict | None) -> dict:
    """A map's shallow wet floors on the wire (wet-surfaces, layers.wet_cells()): its cells as lists, the rest."""
    wet = wet or {}
    out: dict = {k: [list(x) for x in wet.get(k, ())] for k in ("water", "oil")}
    out["fg"] = dict(wet.get("fg") or {})
    out["shift"] = list(wet.get("shift") or (0, 0))
    out["light"] = bool(wet.get("light"))
    return out


def calls_json(calls: Iterable[tuple]) -> list[list]:
    """A map's callouts (layers.calls_of()) as `[col, row, text, fg, bg]`."""
    out = []
    for col, row, text, style in calls:
        wire = SP.cells(Text.assemble((text[:1], style)), width=1)[0][0]
        out.append([col, row, text, wire[1], wire[2]])
    return out


def solids_json(solids: dict) -> dict:
    """A map's standing cells on the wire (web-map-3d, layers.solid_field()): its tuples as lists."""
    return {
        "at": list(solids["at"]),
        "shapes": [list(s) for s in solids["shapes"]],
        "cells": [list(r) for r in solids["cells"]],
        "open": [list(c) for c in solids["open"]],
        "up": [list(c) for c in solids["up"]],
    }


def light_json(light: dict) -> dict:
    """A map's `light` (layers.light_field()) as JSON: its tuples as lists, its model and its look as they are."""
    lit = light["lit"]
    return {
        "bounds": list(light["bounds"]),
        "opaque": [list(c) for c in light["opaque"]],
        "cover": [list(c) for c in light["cover"]],
        "lights": [list(c) for c in light["lights"]],
        "dark": bool(light["dark"]),
        "lit": None if lit is None else [list(c) for c in lit],
        "model": light["model"],
        "look": light["look"],
    }


def as_list(value: Iterable | None) -> list | None:
    """`value` as JSON has it, None kept."""
    return None if value is None else list(value)


def map_cells(value: object) -> list:
    """A map's drawn text as rows of `[glyph, fg, bg, flags]` (spans.cells())."""
    return SP.cells(as_text(value), width=SP.CELL)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------- the patch

MAP_NODES = frozenset(("Map", "Level"))  # the nodes that hold a map's cells


def diff(old: dict, new: dict, screen: int = 0) -> list[dict] | None:
    """The ops from tree `old` to tree `new` (None: the roots differ, send the view whole)."""
    if old["k"] != new["k"] or old["id"] != new["id"]:
        return None
    ops: list[dict] = []
    _diff(old, new, ops, screen)
    return ops


def _diff(old: dict, new: dict, ops: list[dict], screen: int) -> None:
    """The ops of one node and its children (`old` and `new` have the same kind and key)."""
    oc, nc = old.get("c", ()), new.get("c", ())
    if len(oc) != len(nc) or any(a["k"] != b["k"] or a["id"] != b["id"] for a, b in zip(oc, nc, strict=True)):
        ops.append({"op": "replace", "s": screen, "id": new["id"], "node": new})
        return
    changed = {k: v for k, v in new.items() if k != "c" and old.get(k) != v}
    gone = [k for k in old if k != "c" and k not in new]
    if new["k"] == "Log" and "lines" in changed:
        log_op(old, new, changed, ops, screen)
    if new["k"] in MAP_NODES:
        if "ground" in changed:
            ground_op(old, new, changed, ops, screen)
        for name in ("cells", "floor"):  # web-map-3d: the 3D view's floor patched as the cells are
            if name in changed and name in old and (cells := cell_diff(old[name], new[name])):
                del changed[name]
                ops.append({"op": name, "s": screen, "id": new["id"], "cells": cells})
    if changed or gone:
        op: dict = {"op": "set", "s": screen, "id": new["id"], "f": changed}
        if gone:
            op["del"] = gone
        ops.append(op)
    for a, b in zip(oc, nc, strict=True):
        _diff(a, b, ops, screen)


def log_op(old: dict, new: dict, changed: dict, ops: list[dict], screen: int) -> None:
    """A log's new lines as a `log` op (the texts gone from its front dropped, those written since appended).

    A log's texts never change once written (they are kept by their index), so the lines of the texts both trees
    hold are the same: only the counts at the front and the end differ. A log cleared or cut shorter in another way
    keeps the whole `lines` in the `set`.
    """
    drop_texts = new["base"] - old["base"]
    keep_texts = old["n"] - new["base"]
    if drop_texts < 0 or keep_texts < 0 or new["n"] < old["n"]:
        return
    drop = sum(old["counts"][:drop_texts])
    kept = sum(new["counts"][:keep_texts])
    ops.append({"op": "log", "s": screen, "id": new["id"], "drop": drop, "add": new["lines"][kept:]})
    del changed["lines"]


def ground_op(old: dict, new: dict, changed: dict, ops: list[dict], screen: int) -> None:
    """A map's new marks as a `ground` op (web-mapview: marks sent by appending), as log_op() does for a log.

    A ground entry never changes once sent while the window and the level stay, and the marks only grow
    (stacking-marks), so when the old `ground` is a prefix of the new one only the entries past it are sent. Anything
    else (a pan, a level shown, an undo) keeps the whole `ground` in the `set`.
    """
    have, want = old.get("ground"), new["ground"]
    if not isinstance(have, list) or not isinstance(want, list) or len(want) <= len(have):
        return
    if want[: len(have)] != have:
        return
    ops.append({"op": "ground", "s": screen, "id": new["id"], "add": want[len(have) :]})
    del changed["ground"]


def cell_diff(a: list, b: list) -> list[list] | None:
    """The cells of map grid `b` that differ from `a` as `[x, y, glyph, fg, bg, flags]` (None: another shape)."""
    if len(a) != len(b) or any(len(ra) != len(rb) for ra, rb in zip(a, b, strict=True)):
        return None
    return [
        [x, y, *cb]
        for y, (ra, rb) in enumerate(zip(a, b, strict=True))
        for x, (ca, cb) in enumerate(zip(ra, rb, strict=True))
        if ca != cb
    ]


def grid_diff(a: list, b: list) -> list[list]:
    """The cells of `b` that differ from `a` (the same shape, or `a` smaller), as `[x, y, glyph, fg, bg, flags]`."""
    return [
        [x, y, *cell]
        for y, row in enumerate(b)
        for x, cell in enumerate(row)
        if y >= len(a) or x >= len(a[y]) or a[y][x] != cell
    ]


def apply(tree: dict, ops: list[dict]) -> dict:
    """The tree a client holds after `ops` (what the client's store does; for tests). `tree` is changed in place."""
    index = {n["id"]: n for n in walk(tree)}
    for op in ops:
        node = index.get(op["id"])
        if node is None:
            continue
        if op["op"] == "replace":
            node.clear()
            node.update(op["node"])
            index.update({n["id"]: n for n in walk(node)})
        elif op["op"] == "set":
            node.update(op["f"])
            for k in op.get("del", ()):
                node.pop(k, None)
        elif op["op"] == "log":
            node["lines"] = node["lines"][op["drop"] :] + op["add"]
        elif op["op"] == "ground":
            node["ground"] = list(node.get("ground") or []) + op["add"]
        elif op["op"] in {"cells", "floor"}:
            for x, y, *cell in op["cells"]:
                node["cells" if op["op"] == "cells" else "floor"][y][x] = cell
    return tree


def walk(node: dict):  # noqa: ANN201  an iterator of nodes
    """Every node of a wire tree, itself first."""
    yield node
    for child in node.get("c", ()):
        yield from walk(child)


def find(tree: dict, nid: str) -> dict | None:
    """The node keyed `nid` in a wire tree, or None."""
    return next((n for n in walk(tree) if n["id"] == nid), None)


def plain(lines: list) -> str:
    """Wire text lines as plain text (lines joined by newlines)."""
    return "\n".join("".join(t for t, _ in line) for line in lines)
