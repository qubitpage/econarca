"""Every kind of work and business, in two levels: a field (construction, farming, technology...) and its trades.
One list feeds the profession on a passport, the trade of a business page, the trade of a listing and the directory filters."""
import re
from pathlib import Path

SECTORS = []        # [(key, name, picture, [(trade key, trade name), ...])]
TRADE = {}          # trade key -> (name, field key)
FIELD = {}          # field key -> (name, picture, [trade keys])


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def _load():
    for line in (Path(__file__).parent / "trades_list.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            key, pic, name = line[1:].split("|")
            SECTORS.append((key, name, pic, []))
            FIELD[key] = (name, pic, [])
            continue
        k = slug(line)
        if k in TRADE:
            raise ValueError("trade listed twice: " + line)
        TRADE[k] = (line, SECTORS[-1][0])
        SECTORS[-1][3].append((k, line))
        FIELD[SECTORS[-1][0]][2].append(k)


_load()


def names():
    """Every text that needs a translation."""
    return [s[1] for s in SECTORS] + [t[1] for s in SECTORS for t in s[3]]


def clean(key):
    return key if key in TRADE else ""


def label(key):
    return TRADE[key][0] if key in TRADE else ""


def field_of(key):
    return TRADE[key][1] if key in TRADE else ""


# professions from before the full list, and the field each belongs to, so older passports still match a field filter
LEGACY = {"farmer": "farming", "builder": "construction", "trades": "installations", "craft": "crafts", "remote": "it", "shop": "retail",
          "food": "food", "courier": "vehicles", "trader": "logistics", "seller": "retail"}


def keys_for(field, trade=""):
    """The profession or trade keys a filter stands for; None means no filter."""
    if trade in TRADE:
        return [trade]
    if field in FIELD:
        return FIELD[field][2] + [k for k, f in LEGACY.items() if f == field]
    return None
