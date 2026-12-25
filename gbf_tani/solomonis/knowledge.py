"""What the bot has learned across runs, kept in data/solomonis/specials.json.

Special events (node_type 10, special_incident_id 4 / 9-18) always sit on the same node of a given map.
The map data already tells which special_incident_id a node has; this file adds the event's name
(learned the first time its choices are seen) and where it was seen, so rules can refer to it.
"""
import json
import os
import re

SPECIALS_FILE = os.path.join("data", "solomonis", "specials.json")


class Knowledge:
    def __init__(self, path=SPECIALS_FILE):
        self.path = path
        self.specials = {}
        try:
            with open(path, encoding="utf-8") as f:
                self.specials = {int(k): v for k, v in json.load(f).items()}
        except (OSError, ValueError):
            self.specials = {}

    def get(self, special_id):
        return self.specials.get(special_id)

    def name(self, special_id):
        info = self.specials.get(special_id)
        return info.get("title") if info else None

    def learn(self, special_id, map_id, node_id, choices):
        """Record a special event's title (first non-Leave choice). Returns True if something new was saved."""
        if special_id is None:
            return False
        title = next((c.get("title") for c in choices if c.get("choice_id") != 1), None)
        info = self.specials.setdefault(special_id, {})
        new = False
        if title and not info.get("title"):
            info["title"] = title
            cid = next((c.get("choice_id") for c in choices if c.get("choice_id") != 1), None)
            if cid:
                info["event_no"] = (int(cid) // 10000) % 100
            new = True
        fight = any(c.get("is_quest_check") for c in choices if c.get("choice_id") != 1)
        if info.get("fight") != fight and (fight or "fight" not in info):
            info["fight"] = fight
            new = True
        seen = info.setdefault("seen", {})
        nodes = seen.setdefault(str(map_id), [])
        if node_id not in nodes:
            nodes.append(node_id)
            new = True
        if new:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({str(k): v for k, v in sorted(self.specials.items())}, f, ensure_ascii=False, indent=1)
        return new


BOOKS_FILE = os.path.join("data", "solomonis", "books.json")
MAX_BOOK_ID = 200      # guidebook ids seen so far are 1-121; bigger ids in old files were weapon skills
CURSE_RARITY = 99      # curse effects come with rarity 99
# every cursed guidebook effect (gbf.wiki Evoking_Solomonis, Cursed Guidebooks). Ones the bot hasn't met yet
# get a placeholder id (negative) so they can be set to Discard before they ever show up.
WIKI_CURSES = (
    "20% hit to max HP",
    "Take DMG each turn",
    "100% hit to multiattack rate",
    "At end of turn: Random debuffs to each ally",
    "Foes' attacks and debuffs can't miss (Can't be stacked)",
    "At battle start: DMG immunity to foe (30 hits) (Can't be stacked)",
    "Chance of 1-turn extension to skill cooldowns for all allies at end of turn",
    "Sephira coin drop amount upon clearing battles -30%",
    "Omen cancel requirements on ruler spaces and boss spaces are increased",
    "Become weak to all elements (Can't be stacked)",
    "At battle start: Confuse effect to a random ally",
)


def norm_name(text):
    """Book text as a match key: no @@ line marks, single spaces, lower case."""
    return re.sub(r"\s+", " ", (text or "").replace("@@", "")).strip().lower()


class BookLibrary:
    """Every guidebook effect the bot has seen (status_id → name, rarity, stackable), for the GUI book editor."""

    def __init__(self, path=BOOKS_FILE):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.books = {int(k): v for k, v in json.load(f).items() if int(k) < MAX_BOOK_ID}
        except (OSError, ValueError):
            self.books = {}
        self._dirty = False
        known = {norm_name(v["name"]) for v in self.books.values()}
        next_id = min([0] + list(self.books)) - 1
        for name in WIKI_CURSES:
            if norm_name(name) not in known:
                self.books[next_id] = {"name": name, "rarity": CURSE_RARITY,
                                       "stackable": "can't be stacked" not in name.lower(), "placeholder": True}
                next_id -= 1

    def name_of(self, status_id):
        info = self.books.get(int(status_id))
        return info["name"] if info else None

    def learn(self, books):
        """books: iterable of state.Book. Saves when something new shows up."""
        for b in books:
            if b.status_id is None or b.status_id in self.books or b.status_id >= MAX_BOOK_ID:
                continue
            if any(v.get("placeholder") and norm_name(v["name"]) == norm_name(b.text) for v in self.books.values()):
                continue   # already listed under its placeholder (its Discard/Keep setting is matched by name)
            self.books[b.status_id] = {"name": b.text, "rarity": b.rarity, "stackable": b.stackable}
            self._dirty = True
        if self._dirty:
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in sorted(self.books.items()) if not v.get("placeholder")}, f,
                      ensure_ascii=False, indent=1)
        self._dirty = False
