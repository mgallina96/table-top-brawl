"""The world form's people (npcs-and-shops): the NPC list, the NPC shown, its shop and its dialogue's outline.

`NpcSection` sits at the end of the world form (ui/editor/worlds.py's `WorldForm`, its parent): a list of the world's
NPCs (added, removed), the one shown with its id, name, sheet or creature, home (a place, then a preset of its
scenario, or a cell and a side), attitude, pronoun and where it is at night, a shop block (markup, discount, money,
haggle dc, the stock as one line of text, `painkillers x2; hip flask x3 daily`, and its hours), and a read-only
outline of its dialogue (each node, the
start of its line, its choices and where they go). The dialogue itself is edited in the JSON tab; the world lint's
messages show live in the problems pane, as for the rest of the form. Every change goes through the form's edit().
"""

from __future__ import annotations

import copy
import re
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Label, Select, Static

from fights.engine import schema as S

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.ui.editor.worlds import WorldForm

TEXT = {"wd-nid": "id", "wd-nname": "name", "wd-nsheet": "sheet", "wd-ncreature": "creature"}  # the NPC's own text
HOME = {"wd-nplace": "place", "wd-npreset": "preset", "wd-nside": "side"}  # the home's text fields
SHOP_NUMBERS = {"wd-smarkup": "markup", "wd-sdiscount": "discount", "wd-smoney": "money", "wd-sdc": "haggle_dc"}
SELECTS = {
    "wd-nattitude": ("attitude", S.ATTITUDES),
    "wd-npronoun": ("pronoun", S.PRONOUNS),
    "wd-nnight": ("night", S.NIGHT_PRESENCE),
}
SHOP_SELECTS = {"wd-shours": ("hours", S.SHOP_HOURS)}  # a shop's choices (blank: the default, unwritten)
KEEP_BLANK = ("id", "name")
COUNT = re.compile(r"x(\d+)")
LINE_START = 32  # the characters of a node's line the outline shows


def stock_text(stock: object) -> str:
    """A shop's stock as one line: "painkillers x2; hip flask x3 daily"."""
    out = []
    for s in stock if isinstance(stock, list) else []:
        if isinstance(s, dict) and isinstance(s.get("object"), str):
            out.append(" ".join([s["object"], f"x{s.get('count', 1)}", *(["daily"] if s.get("daily") else [])]))
    return "; ".join(out)


def parse_stock(text: str) -> list[dict]:
    """A stock line as stock_text() writes it: each part an object's name, `xN` (default 1) and `daily`."""
    out = []
    for part in (p.strip() for p in text.split(";")):
        words = part.split()
        if not words:
            continue
        entry: dict = {}
        if words[-1].lower() == "daily":
            words.pop()
            entry["daily"] = True
        n = 1
        if words and (m := COUNT.fullmatch(words[-1].lower())):
            words.pop()
            n = int(m.group(1))
        if words:
            out.append({"object": " ".join(words), "count": n} | entry)
    return out


def outline(dialogue: object) -> Text:
    """A dialogue as the form outlines it: each node, the start of its line, its choices and where they go."""
    out = Text()
    if not isinstance(dialogue, dict):
        return Text("(no dialogue: write one in the JSON tab)", "dim")
    start = dialogue.get("start")
    for n in dialogue.get("nodes") or []:
        if not isinstance(n, dict):
            continue
        line = str(n.get("line", ""))
        short = line if len(line) <= LINE_START else line[:LINE_START] + "…"
        out.append(f"{n.get('id')}", "bold").append(" (start)" if n.get("id") == start else "", "green")
        out.append(f'  "{short}"\n', "italic")
        for c in n.get("choices") or []:
            if isinstance(c, dict):
                where = f"→ {c['go']}" if c.get("go") else "→ (end)"
                effects = ", ".join(str(e.get("effect")) for e in c.get("effects") or [] if isinstance(e, dict))
                out.append(f"  · {c.get('text')} {where}")
                out.append(f"  [{effects}]\n" if effects else "\n", "dim")
    return out


def number(text: str) -> object:
    """A typed number: an int, a float, or the text as it is (the lint says what is wrong)."""
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            continue
    return text


class NpcSection(Vertical):
    """The world form's people: the NPC list and the NPC shown (its parent is the WorldForm)."""

    at_npc = 0

    @property
    def form(self) -> WorldForm:
        """The world form this section belongs to."""
        return self.parent  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        """The list, the NPC's fields, the home, the shop block, the dialogue's outline."""
        yield Label("People (NPCs)", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="wd-npc", prompt="(no NPC)", compact=True)
            yield Button("+ NPC", id="wd-nadd", compact=True, tooltip="Add a person of the world")
            yield Button("remove", id="wd-nremove", compact=True, tooltip="Remove the NPC shown")
        with Vertical(id="wd-npcbox"):
            for wid, label, hint in (
                ("wd-nid", "id", "The NPC's id (snake_case, unique among the NPCs)"),
                ("wd-nname", "name", "The NPC's name, as the fight screen shows it"),
                ("wd-nsheet", "sheet", "A sheet (a path, like a roster's), or blank and a creature"),
                ("wd-ncreature", "creature", "A common creature's id, or blank and a sheet"),
                ("wd-nplace", "home place", "The place the NPC lives in"),
                ("wd-npreset", "home preset", "The preset of its scenario the NPC stands in for (or a cell and side)"),
                ("wd-nat", "home cell", "x,y: the NPC's own cell (with a side, and no preset)"),
                ("wd-nside", "home side", "The NPC's side on its own cell"),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            for wid, label, (_, values) in (
                (w, k, SELECTS[w])
                for w, k in (("wd-nattitude", "attitude"), ("wd-npronoun", "pronoun"), ("wd-nnight", "at night"))
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Select([(v, v) for v in values], id=wid, prompt="(default)", compact=True)
            yield Label("Shop (blank: none)", classes="cphead")
            for wid, label, hint in (
                ("wd-smarkup", "markup", "Sells at value times this, rounded up (at least 1; blank: 1.5)"),
                ("wd-sdiscount", "discount", "Buys at value times this, rounded down (0 to 1; blank: 0.5)"),
                ("wd-smoney", "money", "The shop's money, back to this every new day"),
                ("wd-sdc", "haggle dc", "What a haggle (d10 + WIT) must reach (blank: 8)"),
                ("wd-sstock", "stock", "painkillers x2; hip flask x3 daily (daily: refilled every new day)"),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            with Horizontal(classes="tnline"):
                yield Label("hours")
                yield Select(
                    [(v, v) for v in S.SHOP_HOURS],
                    id="wd-shours",
                    prompt="(default: day)",
                    compact=True,
                    tooltip="When the shop trades: day, night or always",
                )
            yield Button("no shop", id="wd-noshop", compact=True, tooltip="Remove the NPC's shop")
            yield Label("Dialogue (edit it in the JSON tab)", classes="cphead")
            yield Static("", id="wd-outline")

    # ------------------------------------------------------------------ what is shown
    def npcs(self, d: dict | None = None) -> list[dict]:
        """The world's NPCs (those that are objects)."""
        v = (self.form.data if d is None else d).get("npcs")
        return [n for n in v if isinstance(n, dict)] if isinstance(v, list) else []

    def npc(self, d: dict | None = None) -> dict | None:
        """The NPC shown (in `d`, default the record)."""
        items = self.npcs(d)
        return items[min(self.at_npc, len(items) - 1)] if items else None

    def refresh_npcs(self) -> None:
        """The list and the NPC shown (none: the box hidden)."""
        ids = [n.get("id") for n in self.npcs()]
        sel = self.query_one("#wd-npc", Select)
        sel.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)])
        if ids:
            self.at_npc = min(self.at_npc, len(ids) - 1)
            sel.value = str(self.at_npc)
        n = self.npc()
        box = self.query_one("#wd-npcbox", Vertical)
        box.display = n is not None
        if n is None:
            return
        home = n.get("home") if isinstance(n.get("home"), dict) else {}
        shop = n.get("shop") if isinstance(n.get("shop"), dict) else {}
        for wid, key in TEXT.items():
            self.put(wid, n.get(key))
        for wid, key in HOME.items():
            self.put(wid, home.get(key))
        self.put("wd-nat", ",".join(str(v) for v in home["at"]) if isinstance(home.get("at"), list) else "")
        for wid, key in SHOP_NUMBERS.items():
            self.put(wid, shop.get(key))
        self.put("wd-sstock", stock_text(shop.get("stock")))
        for wid, (key, values) in SELECTS.items():
            self.put_select(wid, n.get(key), values)
        for wid, (key, values) in SHOP_SELECTS.items():
            self.put_select(wid, shop.get(key), values)
        self.query_one("#wd-outline", Static).update(outline(n.get("dialogue")))

    def put_select(self, wid: str, value: object, values: tuple[str, ...]) -> None:
        """A select's value from a record's (not one of `values`: blank), set only when it differs."""
        box = self.query_one(f"#{wid}", Select)
        if value in values:
            if box.value != value:
                box.value = value
        elif not box.is_blank():
            box.clear()

    def put(self, wid: str, value: object) -> None:
        """An input's text from a value (None: blank), set only when it differs."""
        text = "" if value is None else str(value)
        box = self.query_one(f"#{wid}", Input)
        if box.value != text:
            box.value = text

    # ------------------------------------------------------------------ editing
    def on_npc(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the NPC shown, one undo step of the form."""
        self.form.edit(lambda d: change(n) if (n := self.npc(d)) is not None else None, rows=rows)

    @staticmethod
    def set_key(d: dict, key: str, value: object) -> None:
        """`key` of `d` set (a blank value removes it, unless it is always written)."""
        if value not in ("", None) or key in KEEP_BLANK:
            d[key] = value
        else:
            d.pop(key, None)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field typed: the NPC's, its home's, its shop's."""
        ev.stop()
        if self.form.editor.world is None or ev.value != ev.input.value or self.npc() is None:
            return
        wid, value = ev.input.id or "", ev.value
        if wid in TEXT:
            self.on_npc(lambda n: self.set_key(n, TEXT[wid], value))
            if wid == "wd-nid":
                self.refresh_list()
        elif wid in HOME or wid == "wd-nat":
            self.on_npc(lambda n: self.set_home(n, wid, value))
        elif wid in SHOP_NUMBERS:
            self.on_npc(lambda n: self.set_key(self.shop(n), SHOP_NUMBERS[wid], number(value) if value else ""))
        elif wid == "wd-sstock":
            self.on_npc(lambda n: self.set_key(self.shop(n), "stock", parse_stock(value) or ""))

    def set_home(self, n: dict, wid: str, value: str) -> None:
        """A field of the NPC's home."""
        if not isinstance(n.get("home"), dict):
            n["home"] = {}
        if wid == "wd-nat":
            cells = [int(v) for v in value.split(",") if v.strip().isdigit()]
            self.set_key(n["home"], "at", cells if value.strip() else "")
        else:
            self.set_key(n["home"], HOME[wid], value)

    @staticmethod
    def shop(n: dict) -> dict:
        """The NPC's shop (made when it isn't an object)."""
        if not isinstance(n.get("shop"), dict):
            n["shop"] = {}
        return n["shop"]

    def refresh_list(self) -> None:
        """The NPC list's labels."""
        ids = [n.get("id") for n in self.npcs()]
        sel = self.query_one("#wd-npc", Select)
        sel.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)])
        if ids:
            sel.value = str(min(self.at_npc, len(ids) - 1))

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The NPC shown picked, an attitude or a pronoun."""
        ev.stop()
        if self.form.editor.world is None or ev.value != ev.select.value:
            return
        blank = ev.select.is_blank()
        if ev.select.id == "wd-npc":
            if not blank and int(str(ev.value)) != self.at_npc:
                self.at_npc = int(str(ev.value))
                self.refresh_npcs()
        elif ev.select.id in SELECTS and self.npc() is not None:
            key = SELECTS[ev.select.id][0]
            value = "" if blank else str(ev.value)
            if (self.npc() or {}).get(key, "") != value:
                self.on_npc(lambda n: self.set_key(n, key, value))
        elif ev.select.id in SHOP_SELECTS and self.npc() is not None:
            key = SHOP_SELECTS[ev.select.id][0]
            value = "" if blank else str(ev.value)
            if ((self.npc() or {}).get("shop") or {}).get(key, "") != value:
                self.on_npc(lambda n: self.set_key(self.shop(n), key, value))

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ NPC, remove, no shop."""
        ev.stop()
        if self.form.editor.world is None:
            return
        if ev.button.id == "wd-nadd":
            self.add_npc()
        elif ev.button.id == "wd-nremove" and self.npc() is not None:
            at = min(self.at_npc, len(self.npcs()) - 1)
            self.form.edit(lambda d: self.drop(d, at))
            self.refresh_npcs()
        elif ev.button.id == "wd-noshop":
            self.on_npc(lambda n: n.pop("shop", None))
            self.refresh_npcs()

    @staticmethod
    def drop(d: dict, at: int) -> None:
        """NPC `at` off the world (an emptied list removed)."""
        d["npcs"].pop(at)
        if not d["npcs"]:
            d.pop("npcs")

    def add_npc(self) -> None:
        """+ NPC: a new NPC (a free id, the first common creature, the first place's first preset), shown."""
        taken = {n.get("id") for n in self.npcs()}
        k = 1
        while f"npc{k}" in taken:
            k += 1
        place = next((p for p in self.form.doc.places() if isinstance(p.get("id"), str)), {})
        creature = next(iter(c.get("id") for c in self.form.editor.scenario_form.creature_templates()), "man")
        new = {
            "id": f"npc{k}",
            "name": f"Npc {k}",
            "creature": creature,
            "home": {"place": place.get("id", ""), "preset": "barman"},
        }
        self.at_npc = len(self.npcs())
        self.form.edit(lambda d: d.setdefault("npcs", []).append(copy.deepcopy(new)))
        self.refresh_npcs()
