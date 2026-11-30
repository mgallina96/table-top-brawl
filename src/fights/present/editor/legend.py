"""The legend dialog on the presenter (`web-editor-maps`): one legend entry's cell effects, spent name and light.

`LegendDetail` is the Textual `LegendDetailScreen` (with its `EffectRow`s and their condition lists) as a modal
presenter: Apply pops the whole new entry (only the keys whose value changed rewritten, the others the entry's own),
Cancel and Esc pop None; the schema's messages for the entry show live and block Apply.
"""

from __future__ import annotations

import copy

from rich.text import Text

from fights.engine import schema as S
from fights.engine.vocab import CONDITIONS, DAMAGE_TYPES, EFFECT_WHEN, PUSH_DIRS
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.editor import codec as CD
from fights.present.editor import forms as FM
from fights.present.editor import maps as MP
from fights.present.presenter import ERROR, Presenter

# LegendDetailScreen.DEFAULT_CSS, as the components' styles
LDBOX = {
    "width": "104",
    "height": "auto",
    "max-height": "90%",
    "border": "thick $primary",
    "background": "$surface",
    "padding": "0 1",
}
EFFECTS = {"height": "auto", "max-height": "32", "scrollbar-size-vertical": "2"}
EFFECT_ROW = {"height": "auto", "border": "round $secondary", "margin": "0 0 1 0"}
ELINE = {"height": "auto"}
ELABEL = {"width": "11", "color": "$text-muted"}
EWHEN = {"width": "14"}
ESTAT = {"width": "16", "margin": "0 0 0 1"}
EDC = {"width": "8", "margin": "0 0 0 1"}
ETICK = {"width": "18", "margin": "0 0 0 1", "background": "transparent"}
EDAMAGE = {"width": "18"}
EDTYPE = {"width": "14", "margin": "0 0 0 1"}
EALSO = {"width": "22", "margin": "0 0 0 1"}
ETEXT = {"width": "1fr", "margin": "0 0 0 1"}
EAVOID = {"width": "1fr"}
EPUSH = {"width": "10"}
EPDIR = {"width": "12", "margin": "0 0 0 1"}
LDLINE = {"height": "auto", "margin": "1 0 0 0"}
LDLABEL = {"width": "13", "color": "$text-muted"}
LDINPUT = {"width": "1fr"}
LIGHT = {"width": "10"}
COLOR = {"width": "14", "margin": "0 0 0 2"}
SWATCH = {"width": "6", "margin": "0 0 0 1"}
ERRORS = {"color": "$error", "height": "auto"}
BUTTONS = {"height": "auto", "margin": "1 0 0 0"}
BUTTON = {"margin": "0 2 0 0"}
HEADING = (
    ": what the cell does, its name once spent, its light (Apply writes it, one undo step; nothing is saved before "
    "ctrl+s)"
)


def effect_values(e: dict | None) -> dict:
    """An effect as its row shows it (EffectRow's widgets): its texts, picks, tick and condition rows."""
    e = e if isinstance(e, dict) else {}
    chk = e.get("check") if isinstance(e.get("check"), dict) else {}
    conds = e.get("conditions") if isinstance(e.get("conditions"), list) else []
    push = e.get("push") if isinstance(e.get("push"), dict) else {}
    return {
        "effect": e,
        "when": str(e.get("when") or EFFECT_WHEN[0]),
        "stat": str(chk.get("stat") or K.BLANK),
        "dc": str(chk.get("dc", "")),
        "conds": [CD.cond_row_parts(c, tuple(CONDITIONS)).values for c in conds],
        "damage": str(e.get("damage", "") or ""),
        "dtype": str(e.get("damage_type") or K.BLANK),
        "also": CD.text_of("parts", e.get("damage_also")),
        "text": str(e.get("text", "") or ""),
        "once": bool(e.get("once")),
        "avoid": str(e.get("avoid_text", "") or ""),
        "pcells": str(push.get("cells", "")),
        "pdir": str(push.get("dir") or K.BLANK),
    }


def effect_read(row: dict) -> dict:
    """A row's effect in file terms (keys in EFFECT_ORDER, defaults and empties left out; EffectRow.read())."""
    out: dict = {"when": row["when"]}
    try:
        dc = int(row["dc"]) if row["dc"].strip() else None
    except ValueError:
        dc = None
    if row["stat"] != K.BLANK or dc is not None:
        out["check"] = {"stat": None if row["stat"] == K.BLANK else row["stat"], "dc": dc}
    try:
        conds = CD.cond_list_value(row["conds"])
    except ValueError:
        conds = None
    if conds:
        out["conditions"] = conds
    if row["damage"].strip():
        out["damage"] = row["damage"].strip()
    if row["dtype"] != K.BLANK:
        out["damage_type"] = row["dtype"]
    if row["also"].strip():
        try:
            out["damage_also"] = CD.typed_value("parts", row["also"])
        except ValueError:
            out["damage_also"] = row["also"]  # half typed: the schema's message says so and Apply waits
    if row["text"].strip():
        out["text"] = row["text"].strip()
    if row["once"]:
        out["once"] = True
    if row["avoid"].strip():
        out["avoid_text"] = row["avoid"].strip()
    if row["pcells"].strip():
        out["push"] = push_read(row)
    out.update({k: v for k, v in row["effect"].items() if k not in MP.EFFECT_ORDER})
    return out


def push_read(row: dict) -> dict:
    """A row's push in file terms: its cells (as typed when they aren't a number: the schema says so) and direction."""
    try:
        cells: object = int(row["pcells"])
    except ValueError:
        cells = row["pcells"]  # half typed: the schema's message says so and Apply waits
    return {"cells": cells, "dir": None if row["pdir"] == K.BLANK else row["pdir"]}


class LegendDetail(Presenter):
    """A legend entry's effects, spent name, light and its colour (see the module's docstring)."""

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (KY.Binding("escape", "cancel", "Cancel"),)

    def __init__(self, glyph: str, entry: dict) -> None:
        """The dialog for entry `entry` of `glyph` (a copy is edited)."""
        super().__init__()
        self.glyph, self.entry = glyph, copy.deepcopy(entry)
        e = self.entry
        self.rows = [effect_values(x) for x in (e.get("effects") if isinstance(e.get("effects"), list) else [])]
        self.spent = str(e.get("spent_name", "") or "")
        self.light = "" if e.get("light") is None else str(e["light"])
        self.color = str(e.get("light_color", "") or "")
        self.focused = "ld-effects"  # the first focusable (ModalScreen focuses it on mount)

    # ------------------------------------------------------------------ what it says

    def result(self) -> dict:  # noqa: PLR0912  one case per key it writes
        """The entry with the dialog's values: a key whose value reads back as loaded keeps its own form."""
        e = copy.deepcopy(self.entry)
        old = e.get("effects") if isinstance(e.get("effects"), list) else []
        new = []
        for r in self.rows:  # an untouched effect keeps its own key order
            x = effect_read(r)
            new.append(copy.deepcopy(r["effect"]) if r["effect"] and MP.effect_canon(r["effect"]) == x else x)
        if old != new:
            if new:
                e["effects"] = new
            else:
                e.pop("effects", None)
        spent = self.spent.strip() or None
        if spent != (e.get("spent_name") or None):
            if spent:
                e["spent_name"] = spent
            else:
                e.pop("spent_name", None)
        try:
            light = int(self.light) if self.light.strip() else None
        except ValueError:
            light = e.get("light")
        if light != e.get("light"):
            if light is None:
                e.pop("light", None)
            else:
                e["light"] = light
        color = self.color.strip() or None
        if color != e.get("light_color"):
            if color is None:
                e.pop("light_color", None)
            else:
                e["light_color"] = color
        return e

    def problems(self) -> list[str]:
        """The schema's messages for the entry as the dialog has it now."""
        return S.errors(S.LegendEntry, self.result())

    # ------------------------------------------------------------------ the view

    def view(self) -> K.Root:
        """The heading, a row per effect, the spent name and light fields, the errors and the buttons."""
        e = self.entry
        heading = Text.assemble((f"`{self.glyph}` {e.get('name', '?')}", "bold"), HEADING)
        effects = K.Pane(
            id="ld-effects",
            body=(
                *(self.effect_row(i, r) for i, r in enumerate(self.rows)),
                K.Button(id="ld-add", label="+ add effect", compact=True, tooltip="a new effect (when they enter)"),
            ),
            scroll=True,
            classes="",
            style=EFFECTS,
        )
        color = self.color.strip()
        swatch = Text("    ", style=f"on {color}") if S.COLOUR.fullmatch(color) else Text("")
        box = K.Column(
            K.Static(heading),
            effects,
            K.Row(
                K.Static("spent name", style=LDLABEL),
                K.Input(
                    id="ld-spent",
                    value=self.spent,
                    placeholder="the cell's name once every 'once' effect is spent (a sprung trap)",
                    compact=True,
                    parts=FM.PLACEHOLDER,
                    style=LDINPUT,
                ),
                classes="ldline",
                style=LDLINE,
            ),
            K.Row(
                K.Static("light", style=LDLABEL),
                K.Input(
                    id="ld-light",
                    value=self.light,
                    placeholder="no light",
                    type=K.INTEGER,
                    compact=True,
                    parts=FM.PLACEHOLDER,
                    style=LIGHT,
                    tooltip=f"it lights the cells it sees within this many cells (1-{S.LIGHT_MAX}); drawn only, "
                    "no rule",
                ),
                K.Input(
                    id="ld-color",
                    value=self.color,
                    placeholder="#rrggbb",
                    compact=True,
                    parts=FM.PLACEHOLDER,
                    style=COLOR,
                    tooltip="the light's colour (empty: the default warm light)",
                ),
                K.Static(swatch, id="ld-swatch", style=SWATCH),
                classes="ldline",
                style=LDLINE,
            ),
            K.Static("\n".join(self.problems()), id="ld-errors", style=ERRORS),
            K.Row(
                K.Button(id="ld-apply", label="Apply", variant="primary", style=BUTTON),
                K.Button(id="ld-cancel", label="Cancel", style=BUTTON),
                id="ld-buttons",
                style=BUTTONS,
            ),
            id="ldbox",
            style=LDBOX,
        )
        return K.Root(box, style={"align": "center middle"})

    def effect_row(self, i: int, r: dict) -> K.Column:
        """One effect (EffectRow): when, check and once; damage and text; conditions; push; avoid text."""
        stat_opts = [(s, s) for s in MP.STAT_SPECS]
        if r["stat"] != K.BLANK and r["stat"] not in MP.STAT_SPECS:
            stat_opts.append((r["stat"], r["stat"]))
        when_opts = [(w, w) for w in EFFECT_WHEN]
        if r["when"] not in EFFECT_WHEN:
            when_opts.append((r["when"], r["when"]))
        p = f"ef-{i}-"

        def inp(key: str, value: str, placeholder: str, style: dict, tip: str, **kw: object) -> K.Input:
            return K.Input(
                id=p + key,
                value=value,
                placeholder=placeholder,
                compact=True,
                parts=FM.PLACEHOLDER,
                style=style,
                tooltip=tip,
                **kw,  # type: ignore[arg-type]
            )

        conds: list[K.Component] = []
        for j, c in enumerate(r["conds"]):
            q = f"{p}c{j}-"
            conds.append(
                K.Row(
                    K.Select(
                        id=q + "cond",
                        expanded=self.opened.get(q + "cond", False),
                        options=CD.cond_row_parts(c.get("cond") or None, tuple(CONDITIONS)).cond_options,
                        value=c["cond"],
                        prompt="condition",
                        compact=True,
                        parts=FM.CHOICE,
                        style=FM.COND_SELECT,
                    ),
                    K.Input(
                        id=q + "min_margin",
                        value=c["min_margin"],
                        placeholder="any margin",
                        type=K.INTEGER,
                        compact=True,
                        parts=FM.PLACEHOLDER,
                        style=FM.COND_INPUT | FM.HIDDEN,
                    ),
                    K.Input(
                        id=q + "turns",
                        value=c["turns"],
                        placeholder="std turns",
                        type=K.INTEGER,
                        compact=True,
                        parts=FM.PLACEHOLDER,
                        style=FM.COND_INPUT,
                        tooltip="turns: how long it lasts (empty = the condition's default)",
                    ),
                    K.Button(
                        id=q + "del",
                        label="x",
                        compact=True,
                        classes="del",
                        style=FM.COND_BUTTON,
                        tooltip="remove this condition",
                    ),
                    classes="condrow",
                    style=FM.COND_ROW,
                )
            )
        conds.append(K.Button(id=p + "cadd", label="+ add condition", compact=True, classes="add"))
        return K.Column(
            K.Row(
                K.Static("when", style=ELABEL),
                K.Select(
                    id=p + "when",
                    expanded=self.opened.get(p + "when", False),
                    options=tuple(when_opts),
                    value=r["when"],
                    allow_blank=False,
                    compact=True,
                    parts=FM.CHOICE,
                    style=EWHEN,
                    tooltip="enter: they step onto it on their own turn; stay: they end their own turn on it; "
                    "shoved: they are pushed or dragged onto it",
                ),
                K.Select(
                    id=p + "stat",
                    expanded=self.opened.get(p + "stat", False),
                    options=tuple(stat_opts),
                    value=r["stat"],
                    prompt="no check",
                    compact=True,
                    parts=FM.CHOICE,
                    style=ESTAT,
                    tooltip="a check: d10 + this stat meeting the DC avoids it (empty: no check)",
                ),
                inp("dc", r["dc"], "DC", EDC, "the check's difficulty", type=K.INTEGER),
                K.Checkbox(
                    id=p + "once",
                    label="once (a trap)",
                    value=r["once"],
                    compact=True,
                    parts=FM.TICK,
                    style=ETICK,
                    tooltip="spent on a cell the first time it triggers there, check met or not",
                ),
                K.Button(id=p + "del", label="x", compact=True, classes="edel", tooltip="remove this effect"),
                classes="eline",
                style=ELINE,
            ),
            K.Row(
                K.Static("does", style=ELABEL),
                inp("damage", r["damage"], "no damage (1d4)", EDAMAGE, "damage dice (NdS)"),
                K.Select(
                    id=p + "dtype",
                    expanded=self.opened.get(p + "dtype", False),
                    options=[(t, t) for t in DAMAGE_TYPES],
                    value=r["dtype"],
                    prompt="blunt",
                    compact=True,
                    parts=FM.CHOICE,
                    style=EDTYPE,
                    tooltip="the damage's type (empty: blunt)",
                ),
                inp("also", r["also"], "no extra part (1d4 fire)", EALSO, "extra parts: dice and a damage type each"),
                inp(
                    "text",
                    r["text"],
                    "what the narrator says (no digits)",
                    ETEXT,
                    "what the narrator hears when it applies",
                ),
                classes="eline",
                style=ELINE,
            ),
            K.Row(
                K.Static("conditions", style=ELABEL),
                K.Column(*conds, classes="condlist", style=FM.COND_LIST),
                classes="eline elist",
                style=ELINE,
            ),
            K.Row(
                K.Static("push", style=ELABEL),
                inp(
                    "pcells",
                    r["pcells"],
                    "no push",
                    EPUSH,
                    "pushes them this many cells (as a shove: stopped by walls and fighters, over an edge they fall); "
                    "not on a shoved effect",
                    type=K.INTEGER,
                ),
                K.Select(
                    id=p + "pdir",
                    expanded=self.opened.get(p + "pdir", False),
                    options=[(d, d) for d in PUSH_DIRS],
                    value=r["pdir"],
                    prompt="direction",
                    compact=True,
                    parts=FM.CHOICE,
                    style=EPDIR,
                    tooltip="which way: n is up the map",
                ),
                classes="eline",
                style=ELINE,
            ),
            K.Row(
                K.Static("avoided", style=ELABEL),
                inp(
                    "avoid",
                    r["avoid"],
                    "when the check is met (jumps clear)",
                    EAVOID,
                    "what the narrator hears when a trap's check is met",
                ),
                classes="eline",
                style=ELINE,
            ),
            id=f"effect-{i}",
            classes="effectrow",
            style=EFFECT_ROW,
        )

    # ------------------------------------------------------------------ events

    def row_of(self, cid: str) -> tuple[dict, str] | None:
        """The effect row and the key an id `ef-<i>-<key>` names, or None."""
        if not cid.startswith("ef-"):
            return None
        i, _, key = cid.removeprefix("ef-").partition("-")
        if not i.isdigit() or int(i) >= len(self.rows):
            return None
        return self.rows[int(i)], key

    def on_changed(self, event: EV.Changed) -> None:
        """A field or a pick: into the dialog's state."""
        cid, value = event.target, event.value
        if cid == "ld-spent":
            self.spent = value
        elif cid == "ld-light":
            self.light = value
        elif cid == "ld-color":
            self.color = value
        elif (hit := self.row_of(cid)) is not None:
            row, key = hit
            if key.startswith("c") and "-" in key:
                j, _, part = key[1:].partition("-")
                if j.isdigit() and int(j) < len(row["conds"]):
                    row["conds"][int(j)][part] = value
            elif key in ("when", "stat", "dc", "damage", "dtype", "also", "text", "avoid", "pcells", "pdir"):
                row[key] = value

    def on_toggled(self, event: EV.Toggled) -> None:
        """An effect's once."""
        if (hit := self.row_of(event.target)) is not None and hit[1] == "once":
            hit[0]["once"] = event.on
        self.selected.pop(event.target, None)

    def on_pressed(self, event: EV.Pressed) -> None:
        """Remove an effect, add one, a condition added or removed, Apply (refused while there is a message), Cancel."""
        cid = event.target
        if cid == "ld-add":
            self.rows.append(effect_values({"when": "enter"}))
        elif cid == "ld-apply":
            if found := self.problems():
                self.notify("Fix the entry first: " + found[0], ERROR)
                return
            if self.ctx is not None:
                self.ctx.pop(self.result())
        elif cid == "ld-cancel":
            self.action_cancel()
        elif (hit := self.row_of(cid)) is not None:
            row, key = hit
            if key == "del":
                self.rows.remove(row)
                self.focused = "ld-effects"  # the first focusable (ModalScreen focuses it on mount)
            elif key == "cadd":
                row["conds"].append(CD.cond_row_parts(None, tuple(CONDITIONS)).values)
            elif key.startswith("c") and key.endswith("-del"):
                j = key[1:].partition("-")[0]
                if j.isdigit() and int(j) < len(row["conds"]):
                    del row["conds"][int(j)]
                    self.focused = cid.rpartition("-c")[0] + "-cadd"

    def action_cancel(self) -> None:
        """Esc: popped with None."""
        if self.ctx is not None:
            self.ctx.pop(None)
