"""The editor's record forms as the kit's components, generated from the field specs (`web-editor-records`).

What `FieldRow`, `CondList`, `StepBlock` and `StepList` compose in Textual, as data: a row per `Field` (a `Static`
label, 22 cells, then the components of its kind, `compact` as the editor builds them), each with an id from the
field's path, styled as `EditorApp.CSS` styles them. A field's state is a `FieldState`: its codec `Parts` (and a
condition list's rows), written from the record when it opens and changed by its components' events; `value()` reads
it back through `fights.present.editor.codec`. `FormIndex` finds the field (and the part) behind a component's id.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.present import kit as K
from fights.present.editor import codec as CD
from fights.present.editor.fields import STAT_SPECS

if TYPE_CHECKING:
    from fights.present.editor.fields import Field

# EditorApp.CSS, as the components' styles and parts
LABEL = {"width": "22", "color": "$text-muted"}  # .flabel
LINE = {"height": "auto"}  # .line, .fieldrow
WIDE = {"width": "1fr"}  # .line Input, .line Select
SMALL = {"width": "12"}  # Input.small
STAT_BOX = {"width": "7", "margin": "0 1 0 0"}  # .line Input.stat
RANGE_BOX = {"width": "10", "margin": "0 1 0 0"}  # .line Input.range
PLACEHOLDER = {"placeholder": {"color": "$text-disabled", "text-style": "italic"}}
CHOICE = {
    "label": {"color": "$text-disabled", "text-style": "italic"},  # SelectCurrent Static#label
    "label-value": {"color": "$foreground", "text-style": "none"},  # SelectCurrent.-has-value Static#label
    "overlay": {"scrollbar-size-vertical": "2"},  # SelectOverlay: Textual's (EditorApp has no `*` rule making it 1)
}
TICK = {
    "button": {"color": "$text-muted", "background": "transparent"},
    "label": {"color": "$text-muted"},
    "button-on": {"color": "$text-success", "text-style": "bold"},
    "label-on": {"color": "$foreground", "text-style": "bold"},
}
TICK_BOX = {"width": "6", "background": "transparent"}  # .line > Tick
GRID_TICK = {"width": "1fr", "background": "transparent"}  # .ticks Tick
TICKS = {"grid-size": "4", "grid-gutter": "0 1", "height": "auto", "width": "1fr"}  # .ticks
COND_LIST = {"width": "1fr", "height": "auto"}  # .condlist
STEPS = {"height": "auto"}  # .steplist, .stepblock, .stephead: a section's step list as tall as its steps (a Column's
# 1fr is no height at all inside a section in the browser, and the rest of the screen in Textual)
STEP_HEAD = STEPS | {"background": "$boost"}  # .stephead: a step's title line, a faint band over its fields
STEP_TITLE = {"width": "1fr"}  # .steptitle: the rest of its line, the x after it (auto would leave the x no room)
STEP_TITLE_FOCUS = {  # .steptitle:focus: a section title's focused look (CollapsibleTitle:focus)
    "background": "$block-cursor-background",
    "color": "$block-cursor-foreground",
}
COND_ROW = {"height": "1"}  # .condrow
COND_SELECT = {"width": "22"}  # .condrow Select
COND_INPUT = {"width": "12", "margin": "0 0 0 1"}  # .condrow Input.small
COND_BUTTON = {"margin": "0 0 0 1", "min-width": "3"}  # .condrow Button
SECTION = {"height": "auto", "padding": "0"}  # Collapsible { padding-bottom: 0 }: Textual zeroes every side
SECTION_PARTS = {"contents": {"padding": "0 0 0 1"}}  # Collapsible > Contents
HIDDEN = {"display": "none"}
DEL, ADD = "del", "add"  # a condition row's x, a condition list's + add condition


def slug(path: str) -> str:
    """A field path as an id's part (`requires.min_stat` -> `requires-min_stat`)."""
    return path.replace(".", "-")


@dataclass
class FieldState:
    """One field of an open form: its spec, its components' values (codec Parts), a condition list's rows."""

    f: Field
    base: str  # the ids' stem: the row is `row-<base>`, its components `f-<base>` and `f-<base>-<part>`
    parts: CD.Parts
    rows: list[CD.CondRowParts] = field(default_factory=list)  # conds / gives: a row per entry
    stats: tuple = ()  # gives: the stats a row's check offers

    @property
    def row_id(self) -> str:
        """The row's id."""
        return f"row-{self.base}"

    def cid(self, part: str = CD.VALUE) -> str:
        """The id of the component showing `part` (VALUE: the field's one component)."""
        return f"f-{self.base}" if part == CD.VALUE else f"f-{self.base}-{part}"

    def value(self, templates: list[dict] | None) -> object:
        """The field's value as the record holds it (None: absent; ValueError while half typed)."""
        if self.f.kind in CD.CONDS:
            self.parts.values[CD.VALUE] = CD.cond_list_value([r.values for r in self.rows], self.stats)
        return CD.from_parts(self.f, self.parts, templates)


def field_state(f: Field, v: object, base: str, templates: list[dict] | None) -> FieldState:
    """Field `f` showing value `v` (FieldRow.write()), its ids from `base`."""
    parts = CD.to_parts(f, v, templates)
    st = FieldState(f, base, parts)
    if f.kind in CD.CONDS:
        st.stats = tuple(STAT_SPECS) if f.kind == "gives" else ()
        st.rows = [CD.cond_row_parts(e, list(f.choices), st.stats) for e in (v or [])]  # type: ignore[union-attr]
    return st


class FormIndex:
    """Which field (and which of its parts) each component id of the shown forms stands for."""

    def __init__(self, opened: dict[str, bool] | None = None) -> None:
        """Nothing indexed; `opened`: the presenter's open choices (their overlays), by id."""
        self.opened = opened if opened is not None else {}
        self.parts: dict[str, tuple[FieldState, str]] = {}  # component id -> (field, part)
        self.cond: dict[str, tuple[FieldState, int, str]] = {}  # a condition row's component -> (field, row, key)

    def clear(self) -> None:
        """Forget every id (the forms are built again)."""
        self.parts.clear()
        self.cond.clear()

    def add(self, st: FieldState, part: str) -> str:
        """Index `st`'s component for `part`; its id."""
        cid = st.cid(part)
        self.parts[cid] = (st, part)
        return cid


def set_part(st: FieldState, part: str, value: object) -> None:
    """A component's new value into the field's parts (a holding's own object, a pack's, kept as they are)."""
    st.parts.values[part] = value


# ---------------------------------------------------------------------- the rows


def field_row(
    st: FieldState, index: FormIndex, templates: list[dict] | None, *, shown: bool = True, rolled: bool = True
) -> K.Column:
    """A field's row (FieldRow): the label and its kind's components, hidden when not `shown`.

    `rolled`: a roll decides a condition list's entries (their margin boxes shown).
    """
    f = st.f
    line = K.Row(
        K.Static(f.label, id=f"lbl-{st.base}", style=LABEL),
        *components(st, index, templates, rolled=rolled),
        classes="line",
        style=LINE,
    )
    return K.Column(
        line, id=st.row_id, classes=f"fieldrow kind-{f.kind}", style=LINE | ({} if shown else HIDDEN), tooltip=f.help
    )


def text_input(
    st: FieldState, index: FormIndex, part: str, *, placeholder: str, integer: bool, style: dict, tooltip: str
) -> K.Input:
    """A compact text (or integer) field showing `part`."""
    return K.Input(
        id=index.add(st, part),
        value=str(st.parts.values.get(part, "")),
        placeholder=placeholder,
        type=K.INTEGER if integer else "text",
        compact=True,
        parts=PLACEHOLDER,
        style=style,
        tooltip=tooltip,
    )


def choice(
    st: FieldState,
    index: FormIndex,
    part: str,
    options: list[tuple[str, str]],
    *,
    prompt: str = "Select",
    blank: bool = True,
    style: dict | None = None,
    tooltip: str = "",
) -> K.Select:
    """A compact choice showing `part` (an unusual value offered as an extra option, as FieldRow keeps it)."""
    value = str(st.parts.values.get(part, CD.BLANK) or CD.BLANK)
    opts = list(options)
    known = {v for _, v in opts}
    opts += [e for e in st.parts.extra if e[1] == value and e[1] not in known]
    cid = index.add(st, part)
    return K.Select(
        id=cid,
        expanded=index.opened.get(cid, False),
        options=tuple(opts),
        value=value,
        prompt=prompt,
        allow_blank=blank,
        compact=True,
        parts=CHOICE,
        style=style or WIDE,
        tooltip=tooltip or st.f.help,
    )


def tick(st: FieldState, index: FormIndex, part: str, label: str = "", style: dict | None = None) -> K.Checkbox:
    """A compact tick box showing `part`."""
    return K.Checkbox(
        id=index.add(st, part),
        label=label,
        value=bool(st.parts.values.get(part)),
        compact=True,
        parts=TICK,
        style=style or TICK_BOX,
        tooltip=st.f.help,
    )


def components(  # noqa: PLR0911  one branch per kind
    st: FieldState, index: FormIndex, templates: list[dict] | None, *, rolled: bool
) -> list[K.Component]:
    """The components of a field's kind (FieldRow.compose())."""
    f, k = st.f, st.f.kind
    if k in CD.TICKS:
        return [tick(st, index, CD.VALUE)]
    if k == "holding":
        return [choice(st, index, CD.VALUE, CD.holding_choices(st.parts, templates), prompt="nothing")]
    if k in CD.TEXTS:
        return [
            text_input(st, index, CD.VALUE, placeholder=CD.placeholder(f), integer=False, style=WIDE, tooltip=f.help)
        ]
    if k == "int":
        return [text_input(st, index, CD.VALUE, placeholder="none", integer=True, style=SMALL, tooltip=f.help)]
    if k in CD.CHOICES:
        return [choice(st, index, CD.VALUE, CD.choice_options(f), prompt="none", blank=f.blank)]
    if k == "size":
        return [choice(st, index, CD.VALUE, CD.choice_options(f), blank=False)]
    if k == "span":
        return [
            choice(st, index, end, CD.choice_options(f), prompt=f"any {end}", tooltip=f"{end} size")
            for end in CD.SPAN_ENDS
        ]
    if k == "hurt":
        return [
            text_input(st, index, "hp", placeholder="HP", integer=True, style=SMALL, tooltip=f.help),
            choice(st, index, CD.HURT_STAT, [(c, c) for c in STAT_SPECS], prompt="no check", tooltip="check: the stat"),
            text_input(st, index, "dc", placeholder="dc", integer=True, style=SMALL, tooltip="dc"),
        ]
    if k in CD.SMALL:
        stat = k == "minstat"
        box = STAT_BOX if stat else RANGE_BOX
        tip = (lambda key: f"{key} needed (empty = any)") if stat else (lambda key: f"to-hit {key} (empty = no change)")
        if k == "keyed":
            tip = str
        return [
            text_input(st, index, key, placeholder=key, integer=True, style=box, tooltip=tip(key))
            for key in CD.small_keys(f)
        ]
    if k == "multi":
        return [
            K.Grid(
                *(tick(st, index, c, c, GRID_TICK) for c in f.choices),
                id=f"ticks-{st.base}",
                classes="ticks",
                style=TICKS,
            )
        ]
    if k in CD.CONDS:
        return [cond_list(st, index, rolled=rolled and k != "gives")]
    return []


def cond_list(st: FieldState, index: FormIndex, *, rolled: bool) -> K.Column:
    """A condition list (CondList): a row per entry, then `+ add condition`."""
    rows: list[K.Component] = [cond_row(st, index, i, r, rolled=rolled) for i, r in enumerate(st.rows)]
    add = f"f-{st.base}-{ADD}"
    index.cond[add] = (st, -1, ADD)
    rows.append(K.Button(id=add, label="+ add condition", compact=True, classes="add"))
    return K.Column(*rows, id=f"conds-{st.base}", classes="condlist", style=COND_LIST)


def cond_row(st: FieldState, index: FormIndex, i: int, row: CD.CondRowParts, *, rolled: bool) -> K.Row:
    """One condition row (CondRow): the condition, its margin, its turns, a check's stat and dc, the x."""
    vals = row.values

    def cid(key: str) -> str:
        out = f"f-{st.base}-{i}-{key}"
        index.cond[out] = (st, i, key)
        return out

    margin_shown = CD.cond_margin_shown(vals, rolled=rolled, stats=st.stats)
    items: list[K.Component] = [
        K.Select(
            id=cid("cond"),
            expanded=index.opened.get(f"f-{st.base}-{i}-cond", False),
            options=row.cond_options,
            value=vals["cond"],
            prompt="condition",
            compact=True,
            parts=CHOICE,
            style=COND_SELECT,
        ),
        K.Input(
            id=cid("min_margin"),
            value=vals["min_margin"],
            placeholder="any margin",
            type=K.INTEGER,
            compact=True,
            parts=PLACEHOLDER,
            style=COND_INPUT | ({} if margin_shown else HIDDEN),
            tooltip="min_margin: hit margin needed for this condition (empty = any hit)",
        ),
        K.Input(
            id=cid("turns"),
            value=vals["turns"],
            placeholder="std turns",
            type=K.INTEGER,
            compact=True,
            parts=PLACEHOLDER,
            style=COND_INPUT,
            tooltip="turns: how long it lasts (empty = the condition's default)",
        ),
    ]
    if st.stats:
        items += [
            K.Select(
                id=cid("stat"),
                expanded=index.opened.get(f"f-{st.base}-{i}-stat", False),
                options=row.stat_options,
                value=vals["stat"],
                prompt="no check",
                compact=True,
                parts=CHOICE,
                style=COND_SELECT,
                tooltip="check: the stat the person rolls (d10 + stat) to avoid it (empty = no check)",
            ),
            K.Input(
                id=cid("dc"),
                value=vals["dc"],
                placeholder="dc",
                type=K.INTEGER,
                compact=True,
                parts=PLACEHOLDER,
                style=COND_INPUT,
                tooltip="check: meeting this dc avoids it",
            ),
        ]
    items.append(
        K.Button(
            id=cid(DEL), label="x", compact=True, classes="del", style=COND_BUTTON, tooltip="remove this condition"
        )
    )
    return K.Row(*items, id=f"cond-{st.base}-{i}", classes="condrow", style=COND_ROW)


def section(sid: str, title: str, body: list[K.Component], *, collapsed: bool, shown: bool = True) -> K.Collapsible:
    """A form's section (Collapsible)."""
    return K.Collapsible(
        id=sid,
        title=title,
        collapsed=collapsed,
        body=tuple(body),
        style=SECTION | ({} if shown else HIDDEN),
        parts=SECTION_PARTS,
    )
