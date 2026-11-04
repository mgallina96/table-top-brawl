"""The world form's people without Textual (`web-editor-scenarios`): the NPC fields' tables, the stock line, the
dialogue's outline.

The section is `fights.present.editor.wdform.WorldArea`'s; re-exported by `fights.ui.editor.npcs`.
"""  # noqa: D205  two lines

from __future__ import annotations

import re

from rich.text import Text

from fights.engine import schema as S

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


def set_key(d: dict, key: str, value: object) -> None:
    """`key` of `d` set (a blank value removes it, unless it is always written)."""
    if value not in ("", None) or key in KEEP_BLANK:
        d[key] = value
    else:
        d.pop(key, None)


def shop(n: dict) -> dict:
    """The NPC's shop (made when it isn't an object)."""
    if not isinstance(n.get("shop"), dict):
        n["shop"] = {}
    return n["shop"]


def set_home(n: dict, wid: str, value: str) -> None:
    """A field of the NPC's home."""
    if not isinstance(n.get("home"), dict):
        n["home"] = {}
    if wid == "wd-nat":
        cells = [int(v) for v in value.split(",") if v.strip().isdigit()]
        set_key(n["home"], "at", cells if value.strip() else "")
    else:
        set_key(n["home"], HOME[wid], value)
