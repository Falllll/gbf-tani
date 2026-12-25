"""Dry-run: read the game's data while the player plays, and print what the bot WOULD do.
No clicks, no JavaScript in the page. Used to check the rules before the bot drives anything.
"""
import os
import time

from gbf_tani.solomonis import rules
from gbf_tani.solomonis.state import Expedition


class Advisor:
    def __init__(self, log_path=None):
        self.state = Expedition()
        self.log_file = None
        if log_path:
            os.makedirs(os.path.dirname(log_path), exist_ok=True)
            self.log_file = open(log_path, "a", encoding="utf-8")

    def say(self, text):
        line = f"[t{self.state.turn:>2}] {text}"
        print(line, flush=True)
        if self.log_file:
            self.log_file.write(f"{time.strftime('%H:%M:%S')} {line}\n")
            self.log_file.flush()

    def feed(self, path, request, response):
        try:
            changed = self.state.apply(path, request, response)
        except Exception as e:  # one odd response must not stop the reading
            self.say(f"⚠️ Gagal baca {path}: {type(e).__name__}: {e}")
            return
        if not changed:
            return
        s = self.state
        if "books" in changed:
            self._advise_books()
        if "event" in changed:
            self._advise_event()
        if "shop" in changed:
            self._advise_shop()
        if "battle_start" in changed:
            self._advise_battle(start=True)
        elif "battle_hp" in changed:
            self._advise_battle(start=False)
        if changed & {"map", "move"} and s.map_loaded and not s.event_choices and not s.book_offer:
            self._advise_route()
        if "party" in changed and s.party:
            low = [f"{m['hp']}/{m['max_hp']}" for m in s.party if m["hp"] < m["max_hp"] * 0.5]
            if low:
                self.say(f"❤️ HP rendah: {', '.join(low)}")

    # --- advice -----------------------------------------------------------------

    def _advise_route(self):
        s = self.state
        cur = s.nodes.get(s.current)
        if cur is None or (cur.id, s.turn) == getattr(self, "_last_route", None):
            return
        self._last_route = (cur.id, s.turn)
        m = s.miasma or {}
        miasma = ""
        if m.get("is_miasmic"):
            miasma = f" | miasma lvl {m.get('level')} countdown {m.get('miasma_stop_countdown')}"
        self.say(f"📍 Di node {cur.id} ({cur.label}){' [MIASMA]' if cur.shrinking else ''} | koin {s.coins}{miasma}")
        bosses = [n for n in s.nodes.values() if n.type == 1]
        for b in bosses:
            where = "di sini" if b.id == cur.id else f"jarak {rules.distance(s, cur.id, b.id)}"
            self.say(f"   👹 Boss di node {b.id}, {where}")
        path, reason = rules.plan_route(s)
        if not path:
            self.say(f"   🧭 {reason}")
            return
        nxt = s.nodes[path[0]]
        steps = " → ".join(f"{n}({s.nodes[n].label})" for n in path)
        self.say(f"   🧭 Bot bakal jalan ke node {nxt.id} ({nxt.label}, arah {_direction(cur, nxt)}) | {reason}")
        self.say(f"      rencana: {steps}")

    def _advise_books(self):
        s = self.state
        best, scored = rules.pick_book(s.book_offer, s.owned)
        self.say("📘 Pilihan buku:")
        for book, score, label in scored:
            mark = "👉" if book is best else "  "
            gold = "★" * book.rarity
            self.say(f"   {mark} [{score:>5}] {gold} {book.text}  ({label})")

    def _advise_event(self):
        s = self.state
        choice, reason = rules.pick_event(s.event_choices, s)
        titles = " / ".join(c.get("title", "?") for c in s.event_choices)
        self.say(f"❓ Event: {titles}")
        if choice is None:
            self.say(f"   🤷 {reason}")
        else:
            self.say(f"   👉 Pilih '{choice.get('title')}' — {reason}")

    def _advise_shop(self):
        s = self.state
        buys = rules.shop_buys(s.shop, s)
        self.say(f"🛒 Shop (koin {s.coins}):")
        if not buys:
            self.say("   gak beli apa-apa")
        for it, reason in buys:
            name = it.get("name") or it.get("item_name") or "?"
            self.say(f"   👉 beli {name} ({it.get('price')}) — {reason}")

    def _advise_battle(self, start):
        b = self.state.battle
        if b is None or not b.foes:
            return
        for pos, f in b.foes.items():
            if f["hp"] <= 0:
                continue
            mine = [h for h in b.history if h[1] == pos]
            action, reason = rules.battle_action(f["name"], f["hp"], f["hpmax"], mine)
            pct = f["hp"] / f["hpmax"] if f["hpmax"] else 0
            prefix = "⚔️ Battle" if start else f"   turn {b.turn}"
            self.say(f"{prefix}: {f['name']} HP {pct:.0%} → {action} ({reason})")


def _direction(a, b):
    dx, dy = b.x - a.x, b.y - a.y
    horiz = "kanan" if dx > 20 else "kiri" if dx < -20 else ""
    vert = "bawah" if dy > 20 else "atas" if dy < -20 else ""
    return "-".join(p for p in (horiz, vert) if p) or "dekat"
