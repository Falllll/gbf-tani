"""Expedition state rebuilt from the game's server responses (see net.py)."""
import time
from dataclasses import MISSING, dataclass, field, fields

NODE_TYPES = {
    0: "kosong", 1: "Boss", 2: "Battle", 3: "Strong Foe", 4: "Ruler", 5: "Event", 6: "Chest",
    7: "Heal", 8: "Shop", 9: "Teleporter", 10: "Special", 11: "Terrifying Foe",
}
SPECIAL_INCIDENTS = {8: "Researcher", 5: "Portal", 6: "Portal", 7: "Portal", 1: "Cult Founder", 2: "Cultist", 3: "Cultist"}


@dataclass
class Node:
    id: int
    type: int
    x: int
    y: int
    adj: list
    shrinking: bool = False
    visited: bool = False
    special: int = None

    @property
    def label(self):
        if self.type == 10 and self.special in SPECIAL_INCIDENTS:
            return SPECIAL_INCIDENTS[self.special]
        return NODE_TYPES.get(self.type, f"type{self.type}")


@dataclass
class Book:
    status_id: int
    name: str
    rarity: int
    stackable: bool
    num: int = 1

    @property
    def text(self):
        return self.name.replace("@@", "").replace("<br>", " ")


@dataclass
class Battle:
    foes: dict = field(default_factory=dict)   # pos -> {"name", "hp", "hpmax"}
    turn: int = 1
    raid_id: str = None
    mc_share: float = None       # best share of a foe's max HP taken by ONE MC hit in this battle
    turn_share: float = None     # best share of max HP one ATTACK turn took in this battle
    history: list = field(default_factory=list)  # [(turn, pos, hp_before, hp_after, hpmax)]
    lost: bool = False           # whole party fell ("lose" in the battle data) → only "Next" is left


@dataclass
class Expedition:
    nodes: dict = field(default_factory=dict)
    current: int = None
    turn: int = 0
    coins: int = 0
    miasma: dict = field(default_factory=dict)
    shrink_counts: list = field(default_factory=list)   # nodes the miasma took per move (recent last)
    party: list = field(default_factory=list)        # [{"hp", "max_hp", "is_pc", "npc", "char"}] in party order
    party_tab_open: bool = False                     # party status tab on the map slid out
    npc_names: dict = field(default_factory=dict)    # character id (e.g. "3040161000") -> name, from deck data
    event_answers: dict = field(default_factory=dict)  # GUI setup: event key -> answer index (0 = auto)
    book_prefs: dict = field(default_factory=dict)     # GUI setup: {"priority": [ids], "keep": [ids], "discard": [ids]}
    party_deck: dict = None      # last party-deck response (weapon grid, summons, allies) → GUI scan
    aap: int = None              # start popup: AAP now / AAP one expedition costs (user_aap_recovery_info)
    aap_cost: int = None
    popup_evoker: str = None     # start popup: Evoker of the party group it shows (deck_combination_list)
    popup_group: str = None      # start popup: shown group id (one group per Evoker)
    popup_groups: list = field(default_factory=list)   # group ids in the order of the popup's emblems
    last_sort: list = None                           # user_npc_id order the server accepted last
    owned: dict = field(default_factory=dict)        # status_id -> Book
    book_offer: list = field(default_factory=list)   # [Book] waiting for a pick
    event_texts: list = field(default_factory=list)
    event_choices: list = field(default_factory=list)  # [{"choice_id","title","text","is_disabled"}]
    shop: list = field(default_factory=list)
    shop_lists: dict = field(default_factory=dict)   # "1" books / "2" items → item_list
    shop_tab: str = None
    shop_open: bool = False
    used_shops: set = field(default_factory=set)
    battle: Battle = None
    map_loaded: bool = False
    dungeon_status: int = None
    ally_offer: dict = None      # {"npc_list": [...], "full": bool}
    send_back: dict = None       # {"deck": deck_npc (1-5), "join": image id} — party full, pick who leaves
    boss_defeated: bool = False   # first boss beaten → phase 2
    battle_at_boss: bool = False  # the current / last battle started on a boss node
    erase_list: list = field(default_factory=list)  # held books in the order the erase page lists them
    last_book_list: str = None    # "held" (this run's books → erase page) / "carry" (start-of-run pick)
    book_list_time: float = 0.0
    erase_pending: bool = False   # spring event: "erase a guidebook effect" page is next / open
    npc_chars: dict = field(default_factory=dict)   # user_npc_id → character id (party_status shows skin ids)
    weapon_offer: dict = None    # {"weapons": {pos: locked}, "count": n}
    summon_offer: dict = None    # raw scenario (screen not mapped yet)
    carryover_choices: list = field(default_factory=list)
    pending_warp: int = None
    event_counts: dict = field(default_factory=dict)   # node -> {key: times} for "twice"/"once more" rules
    force_full_auto: bool = False                      # set by an event rule for the coming battle
    force_attack: bool = False                         # set by an event rule: just ATTACK in the coming battle
    unsealed_weapons: int = 0
    teleport_pairs: dict = field(default_factory=dict)  # teleporter node -> partner (seen this run)
    researcher_done: bool = False
    need_refresh: bool = False                          # reload the map so fake portals disappear
    unsealed: int = 0                                  # weapons/summons unsealed this run
    recent: list = field(default_factory=list)         # last visited nodes (anti ping-pong)
    change_pending: bool = False  # "choose a guidebook effect to change" screen (strange flower)
    discard_patterns: list = field(default_factory=list)  # from settings: books to change first
    map_id: int = None
    knowledge: object = None     # Knowledge (learned special events), set by the driver
    attack_damage: list = field(default_factory=list)  # total HP removed by one ATTACK turn (absolute), recent first
    mc_hit_share: dict = field(default_factory=dict)   # foe level -> [share of max HP per MC hit], recent first
    turn_share_by_level: dict = field(default_factory=dict)  # foe level -> [ATTACK-turn share], recent first
    version: int = 0             # bumps on every applied response
    last_path: str = ""

    # --- reading responses --------------------------------------------------

    # kept across expeditions (setup, learned data); every other field starts fresh with a new run
    KEEP_ON_NEW_RUN = ("npc_names", "event_answers", "book_prefs", "party_deck", "npc_chars",
                       "discard_patterns", "knowledge", "attack_damage", "mc_hit_share", "version", "turn_share_by_level",
                       "last_path", "aap", "aap_cost", "popup_evoker", "popup_group", "popup_groups")

    def new_run(self):
        """A new expedition started: forget the last run (books, map, phase, shops, party…)."""
        for f in fields(self):
            if f.name in self.KEEP_ON_NEW_RUN:
                continue
            if f.default_factory is not MISSING:
                setattr(self, f.name, f.default_factory())
            else:
                setattr(self, f.name, f.default)

    def apply(self, path, request, response):
        """Update from one server response. Returns a set of what changed (for the advisor)."""
        if not isinstance(response, dict) and not isinstance(response, list):
            return set()
        self.version += 1
        self.last_path = path
        if isinstance(response, dict) and "dungeon_status" in response:
            self.dungeon_status = response["dungeon_status"]
        changed = set()
        if path == "/rest/arcarum3/start_dungeon":
            self.new_run()
            if self.aap is not None and self.aap_cost is not None:
                self.aap = max(0, self.aap - self.aap_cost)   # the start popup's AAP was before paying
            changed.add("new_run")
        if path.startswith("/arcarum3/dungeon/content/index"):
            dungeon = (response.get("option") or {}).get("dungeon") if isinstance(response, dict) else None
            if dungeon:
                self._load_map(dungeon)
                changed.add("map")
        elif path == "/rest/arcarum3/dungeon/move_node":
            self.current = response.get("after_current_node_id", self.current)
            self.recent = ([self.current] + self.recent)[:6]
            self.event_texts = []
            if self.current in self.nodes and "node_type" in response:
                self.nodes[self.current].type = response["node_type"]
            self._common(response)
            changed.add("move")
        elif path == "/rest/arcarum3/dungeon/finish_node_event":
            node = self.nodes.get(self.current)
            if node is not None and node.type == 10 and node.special == 8:
                self.researcher_done = True
                self.need_refresh = True
            if node is not None:
                if response.get("is_delete_node"):
                    node.type = 0
                if response.get("is_visited_node"):
                    node.visited = True
            self._common(response)
            self.event_choices = []
            self.event_texts = []
            self.force_full_auto = False
            self.force_attack = False
            changed.add("move")
        elif path.startswith("/rest/arcarum3/dungeon/proceed_node_event") or \
                path == "/rest/arcarum3/dungeon/incident_choose":
            if path.endswith("select_warp") and isinstance(request, dict):
                if request.get("select") == 1 and self.pending_warp:
                    self.current = self.pending_warp
                    changed.add("move")
                self.pending_warp = None
            if path.endswith("spacebook_status_add") and isinstance(request, dict):
                self._picked_books(request.get("status_ids") or [])
                changed.add("owned")
            # "send a character back" screen lasts until the next event reply (its scenario sets it again)
            self.send_back = None
            # unlock_npc = ally taken; unlock_npc_alt_add_spacebook_status = "effect instead" (party full)
            if path.endswith("unlock_npc") or "unlock_npc_alt" in path:
                self.ally_offer = None
            if path.endswith("unlock_weapon"):
                self.weapon_offer = None
                n = len((request or {}).get("weapon_positions") or []) or 1
                self.unsealed += n
                self.unsealed_weapons += n
            if path.endswith("unlock_summon"):
                self.summon_offer = None
                self.unsealed += len((request or {}).get("summon_positions") or []) + \
                    len((request or {}).get("sub_summon_positions") or []) or 1
            if path == "/rest/arcarum3/dungeon/incident_choose":
                # count only choices the server accepted (a click that missed is not a "time taken")
                cid = (request or {}).get("choice_id") if isinstance(request, dict) else None
                chosen = next((c for c in self.event_choices if c.get("choice_id") == cid), None)
                if chosen is not None:
                    title = (chosen.get("title") or "").lower()
                    counts = self.event_counts.setdefault(self.current, {})
                    counts[title] = counts.get(title, 0) + 1
                self.event_choices = []
            if path.endswith("spacebook_status_change"):
                self.change_pending = False
            self._common(response)
            changed |= self._scenarios(response.get("action_scenario_list") or [])
        elif path == "/rest/arcarum3/dungeon/party_status" and isinstance(response, list):
            self._set_party(response)
            changed.add("party")
        elif path == "/rest/arcarum3/party/update_sort_npc_deck" and isinstance(request, dict):
            order = [n for n in request.get("newdeck") or []]
            if isinstance(response, dict) and response.get("success") and order:
                pc = [m for m in self.party if m["is_pc"]]
                npcs = {m["npc"]: m for m in self.party if not m["is_pc"]}
                self.party = pc + [npcs[n] for n in order if n in npcs] + \
                    [m for n, m in npcs.items() if n not in order]
                self.last_sort = order
                changed.add("party_sorted")
        elif path in ("/rest/arcarum3/dungeon/open_party_status_tab", "/rest/arcarum3/dungeon/close_party_status_tab"):
            self.party_tab_open = path.endswith("open_party_status_tab")
            changed.add("party_tab")
        elif path == "/rest/replicard/user_aap_recovery_info" and isinstance(response, dict):
            try:
                self.aap, self.aap_cost = int(response.get("aap")), int(response.get("consume_aap"))
            except (TypeError, ValueError):
                self.aap = self.aap_cost = None
            changed.add("aap")
        elif path.startswith("/rest/arcarum3/party/deck_combination_list") and isinstance(response, dict):
            # start popup: the parties of the Evoker it shows (one group per Evoker, emblems in group order)
            self.popup_groups = [str(g.get("id")) for g in response.get("group") or []]
            self.popup_group = path.rstrip("/").rsplit("/", 1)[-1]
            self.popup_evoker = next(
                (str(n.get("base_npc_id")) for d in (response.get("deck_list") or {}).values()
                 for n in ((d or {}).get("npc") or {}).values() if (n or {}).get("is_fix_evoker_npc")), None)
            changed.add("popup_party")
        elif path.startswith("/rest/arcarum3/party/deck") and isinstance(response, dict):
            self.party_deck = response.get("deck") or {}
            changed.add("party_deck")
            for npc in ((response.get("deck") or {}).get("npc") or {}).values():
                master = (npc or {}).get("master") or {}
                if master.get("id") and master.get("name"):
                    self.npc_names[str(master["id"])] = master["name"]
        elif path == "/rest/arcarum3/dungeon/spacebook_status_list":
            items = response.get("status_list") or []
            if all("user_status_id" in b for b in items):   # books held in this run
                self.owned = {b.status_id: b for b in map(_book, items)}
                self.erase_list = [_book(b) for b in items]
                self.last_book_list, self.book_list_time = "held", time.time()
                changed.add("owned")
            else:                                             # Blank Guidebook list from the previous run
                self.carryover_choices = [_book(b) for b in items]
                self.last_book_list, self.book_list_time = "carry", time.time()
        elif path.startswith("/rest/arcarum3/dungeon/dungeon_shop_lineup"):
            # tab 1 = guidebook effects, tab 2 = items (scrolls); each reply = that tab's current list
            tab = path.rstrip("/").rsplit("/", 1)[-1]
            self.shop_lists[tab] = response.get("item_list") or []
            self.shop_tab = tab
            self.shop = self.shop_lists[tab]
            self.shop_open = True
            if self.current is not None:
                self.used_shops.add(self.current)
            changed.add("shop")
        elif path == "/rest/arcarum3/dungeon/purchase_dungeon_shop_item":
            self.coins = response.get("after_coin", self.coins)
            changed.add("coins")
        elif path == "/rest/arcarum3/dungeon/finish_dungeon_shop":
            self.shop_open, self.shop, self.shop_lists, self.shop_tab = False, [], {}, None
            changed.add("shop")
        elif path == "/rest/raid/start.json":
            self._battle_start(response)
            changed.add("battle_start")
        elif path.startswith("/rest/raid/") and path.endswith("_result.json"):
            before = sum(f["hp"] for f in self.battle.foes.values()) if self.battle else 0
            per_foe = {pos: f["hp"] for pos, f in self.battle.foes.items()} if self.battle else {}
            if self._battle_update(response):
                changed.add("battle_hp")
                dealt = before - sum(f["hp"] for f in self.battle.foes.values())
                if path.endswith("normal_attack_result.json") and dealt > 0:
                    self.attack_damage = ([dealt] + self.attack_damage)[:8]
                    self._turn_share(per_foe)
        return changed

    def _load_map(self, d):
        self.nodes = {
            n["node_id"]: Node(n["node_id"], n["node_type"], n["position_x"], n["position_y"],
                               list(n.get("adjacent_node_ids") or []), bool(n.get("is_shrinking")),
                               bool(n.get("is_visited")), n.get("special_incident_id"))
            for n in d.get("node_list") or []
        }
        self.current = d.get("current_node_id")
        self.map_id = d.get("map_id")
        self.turn = d.get("total_turn") or 0
        self.coins = d.get("possession_arcarum3_dungeon_point") or 0
        self.miasma = (d.get("miasma_info") or {}).get("after") or {}
        self.party_tab_open = bool(d.get("is_open_party_status_tab"))
        self.map_loaded = True

    def _set_party(self, members):
        self.party = [{"hp": int(m.get("hp") or 0), "max_hp": int(m.get("max_hp") or 1),
                       "is_pc": m.get("is_pc"), "npc": m.get("user_npc_id"),
                       # party_status gives the image (skin) id; the ally offer gave the real one
                       "char": self.npc_chars.get(m.get("user_npc_id"))
                       or str(m.get("image_id") or "").split("_")[0]} for m in members]

    def _common(self, r):
        if "total_turn" in r:
            self.turn = r["total_turn"]
        info = r.get("miasma_info")
        if info:
            self.miasma = info.get("after") or self.miasma
            if info.get("shrink_node_ids"):
                self.shrink_counts = (self.shrink_counts + [len(info["shrink_node_ids"])])[-6:]
            for nid in info.get("shrink_node_ids") or []:
                try:
                    nid = int(nid)            # the server sends them as strings ("49")
                except (TypeError, ValueError):
                    continue
                if nid in self.nodes:
                    self.nodes[nid].shrinking = True

    def _scenarios(self, scenarios):
        changed = set()
        for s in scenarios:
            kind = s.get("scenario_type")
            if kind == 1 and s.get("text"):
                self.event_texts.append(s["text"].replace("<br>", " "))
                self.event_texts = self.event_texts[-6:]
            elif kind == 2:
                self.event_choices = s.get("choice_ids") or []
                changed.add("event")
            elif kind == 3:
                action = s.get("action_type")
                if s.get("after_party_status"):    # 300 heal / 301 damage (miasma step, event)
                    self._set_party(s["after_party_status"])
                    changed.add("party")
                if action == 403:                 # spring: erase one held guidebook effect (book page)
                    self.erase_pending = True
                    changed.add("erase")
                if action == 202 and s.get("npc_list"):
                    for n in s["npc_list"]:
                        if n.get("user_npc_id") and n.get("image_id"):
                            self.npc_chars[n["user_npc_id"]] = str(n["image_id"]).split("_")[0]
                    self.ally_offer = {"npc_list": s["npc_list"], "full": bool(s.get("is_npc_full_member"))}
                    changed.add("ally")
                elif action == 200 and s.get("deck_weapon"):
                    weapons = (s["deck_weapon"] or {}).get("weapons") or {}
                    self.weapon_offer = {"locked": {int(k): bool(v.get("is_position_locked"))
                                                    for k, v in weapons.items() if isinstance(v, dict)},
                                         "names": {int(k): ((v.get("master") or {}).get("name") or "?")
                                                   for k, v in weapons.items() if isinstance(v, dict)},
                                         "count": int(s.get("unlock_count") or 1)}
                    changed.add("unseal_weapon")
                elif action == 203 and s.get("deck_npc"):
                    # party full: "Choose a Character to Send Back" for the ally who joins
                    self.send_back = {"deck": s["deck_npc"], "join": str(s.get("join_npc_image_id") or "")}
                    changed.add("send_back")
                elif action == 201 or s.get("deck_summon"):
                    self.summon_offer = s
                    changed.add("unseal_summon")
                if action == 407:
                    self.change_pending = True
                    changed.add("change")
                if s.get("status_list"):
                    books = [_book(b) for b in s["status_list"]]
                    if action == 401:      # offer: pick N
                        self.book_offer = books
                        changed.add("books")
                    elif action == 400:    # obtained
                        for b in books:
                            if b.status_id in self.owned:
                                self.owned[b.status_id].num += 1
                            else:
                                self.owned[b.status_id] = b
                        changed.add("owned")
                    elif action == 402:    # removed
                        for b in books:
                            old = self.owned.get(b.status_id)
                            if old is not None and old.num > 1:
                                old.num -= 1
                            else:
                                self.owned.pop(b.status_id, None)
                        changed.add("owned")
                for nid in s.get("delete_node_ids") or []:
                    if nid in self.nodes:
                        self.nodes[nid].type = 0
                for nid in s.get("visited_node_ids") or []:
                    if nid in self.nodes:
                        self.nodes[nid].visited = True
                if action == 6 and s.get("warp_node_id"):
                    # teleporter offer: only a destination until the player confirms (select_warp select=1)
                    self.pending_warp = s["warp_node_id"]
                    if self.current is not None:
                        self.teleport_pairs[self.current] = self.pending_warp
                        self.teleport_pairs[self.pending_warp] = self.current
                elif action == 5 and s.get("warp_node_id"):
                    self.current = s["warp_node_id"]
                    self.pending_warp = None
                    changed.add("move")
        return changed

    def _picked_books(self, status_ids):
        for sid in status_ids:
            book = next((b for b in self.book_offer if b.status_id == sid), None)
            if book is None:
                continue
            if sid in self.owned:
                self.owned[sid].num += 1
            else:
                self.owned[sid] = book
        self.book_offer = []

    def _battle_start(self, r):
        boss = r.get("boss") or {}
        raid_id = str(r.get("raid_id"))
        old = self.battle
        node = self.nodes.get(self.current)
        if old is None or old.raid_id != raid_id:
            self.battle_at_boss = node is not None and node.type == 1
        self.battle = Battle(turn=int(r.get("turn") or 1), raid_id=raid_id)
        if old is not None and old.raid_id == raid_id:
            self.battle.history = old.history  # same fight after ATTACK + reload
            self.battle.mc_share = old.mc_share
            self.battle.turn_share = old.turn_share
        # reloading a lost battle shows it again with every character unavailable
        self.battle.lost = bool(r.get("is_all_unavailable")) or (old is not None and old.raid_id == raid_id
                                                                 and old.lost)
        for i, p in enumerate(boss.get("param") or []):
            self.battle.foes[i] = {"name": (p.get("name") or {}).get("en", "?"),
                                   "hp": int(p.get("hp") or 0), "hpmax": int(p.get("hpmax") or 1)}

    def _battle_update(self, r):
        if self.battle is None:
            return False
        before = {pos: f["hp"] for pos, f in self.battle.foes.items()}
        for s in _flatten(r.get("scenario") or []):
            if s.get("cmd") == "lose":
                self.battle.lost = True
            if s.get("cmd") == "boss_gauge" and s.get("pos") in self.battle.foes:
                self.battle.foes[s["pos"]]["hp"] = int(s.get("hp") or 0)
        self._mc_hits(r)
        turn = (r.get("status") or {}).get("turn")
        for pos, f in self.battle.foes.items():
            if f["hp"] != before[pos]:
                self.battle.history.append((self.battle.turn, pos, before[pos], f["hp"], f["hpmax"]))
        if turn:
            self.battle.turn = int(turn)
        return True

    def _mc_hits(self, r):
        """Share of a foe's max HP taken by one MC hit (first hit incl. its echo/concurrent damage)."""
        for s in _flatten(r.get("scenario") or []):
            if s.get("cmd") != "attack" or s.get("from") != "player" or s.get("pos") != 0:
                continue
            dmg = s.get("damage")
            hits = []
            if isinstance(dmg, dict):
                for v in dmg.values():
                    hits.extend(_flatten(v if isinstance(v, list) else [v]))
            elif isinstance(dmg, list):
                hits.extend(_flatten(dmg))
            by_count = {}
            for h in hits:
                key = (h.get("attack_count"), h.get("pos"))
                by_count[key] = by_count.get(key, 0) + int(h.get("value") or 0)
            for (_, foe_pos), value in by_count.items():
                foe = self.battle.foes.get(foe_pos)
                if not foe or not foe["hpmax"] or value <= 0:
                    continue
                share = value / foe["hpmax"]
                self.battle.mc_share = max(self.battle.mc_share or 0, share)
                level = foe_level(foe["name"])
                if level is not None:
                    self.mc_hit_share[level] = ([share] + self.mc_hit_share.get(level, []))[:6]

    def _turn_share(self, hp_before):
        """Share of max HP one ATTACK turn took (normal_attack_result: MC + allies' attacks, their passives
        and charge attacks; skills cast by hand / full auto come in their own ability_result, not here).
        A foe that died counts only the HP it had left, so a kill never inflates the number."""
        for pos, foe in self.battle.foes.items():
            hp0 = hp_before.get(pos)
            if hp0 is None or not foe["hpmax"] or foe["hp"] <= 0 or hp0 <= foe["hp"]:
                continue
            share = (hp0 - foe["hp"]) / foe["hpmax"]
            self.battle.turn_share = max(self.battle.turn_share or 0, share)
            level = foe_level(foe["name"])
            if level is not None:
                self.turn_share_by_level[level] = ([share] + self.turn_share_by_level.get(level, []))[:6]

    def turn_share_for(self, level):
        """Typical ATTACK-turn share against a foe of this level (median of earlier turns)."""
        shares = self.turn_share_by_level.get(level)
        if not shares:
            return None
        return sorted(shares)[len(shares) // 2]

    def mc_share_for(self, level):
        """Typical share of max HP one MC hit takes off a foe of this level (median of earlier battles)."""
        shares = self.mc_hit_share.get(level)
        if not shares:
            return None
        return sorted(shares)[len(shares) // 2]

    # --- helpers --------------------------------------------------------------

    def expected_attack_damage(self):
        """Typical HP removed by one ATTACK turn, from recent battles (median), or None."""
        if not self.attack_damage:
            return None
        return sorted(self.attack_damage)[len(self.attack_damage) // 2]

    def phase(self):
        """1 until the first boss (the one in the middle of the miasma, "prepare for the boss") is beaten,
        2 after it (shop → last boss). A boss node on the map is still phase 1 — Faldi."""
        return 2 if self.boss_defeated else 1

    def current_special(self):
        node = self.nodes.get(self.current)
        return node.special if node is not None and node.type == 10 else None

    def amplify_books(self):
        """How many 'Amplify …' guidebook effects are held (stacks counted)."""
        return sum(b.num for b in self.owned.values() if "amplify" in b.text.lower())

    def in_miasma_soon(self):
        """Current node in the miasma, next to it, or the miasma about to stop/arrive."""
        node = self.nodes.get(self.current)
        if node is None:
            return True
        if node.shrinking or any(self.nodes[a].shrinking for a in node.adj if a in self.nodes):
            return True
        countdown = (self.miasma or {}).get("miasma_stop_countdown")
        return isinstance(countdown, int) and countdown <= 3

    def teleport_partner(self, nid):
        """Partner of a teleporter: seen this run, or the only other teleporter on the map."""
        if nid in self.teleport_pairs:
            return self.teleport_pairs[nid]
        node = self.nodes.get(nid)
        if node is None or node.type != 9:
            return None
        others = [n.id for n in self.nodes.values() if n.type == 9 and n.id != nid]
        return others[0] if len(others) == 1 else None

    def nearest(self, node_type):
        """(node, distance) of the nearest node of a type from the current node, by steps."""
        seen, frontier, dist = {self.current}, [self.current], 0
        while frontier:
            dist += 1
            nxt = []
            for nid in frontier:
                for a in self.nodes[nid].adj if nid in self.nodes else []:
                    if a in seen or a not in self.nodes:
                        continue
                    seen.add(a)
                    if self.nodes[a].type == node_type:
                        return self.nodes[a], dist
                    nxt.append(a)
            frontier = nxt
        return None, None

    def chest_jump_is_good(self):
        """Gap event → nearest chest: worth it if the chest is outside the miasma with many battles/events around.
        While heading for a goal (Researcher / real portal) only if the chest is closer to that goal."""
        chest, _ = self.nearest(6)
        if chest is None:
            return False, "chest gak ketemu"
        from gbf_tani.solomonis.rules import route_target, shortest_path
        target, name = route_target(self)
        if target is not None:
            here = shortest_path(self, self.current, target.id)
            there = shortest_path(self, chest.id, target.id)
            if there is not None and (here is None or len(there) < len(here)):
                return True, f"chest {chest.id} lebih dekat ke {name}"
            return False, f"lagi menuju {name}, chest {chest.id} gak searah"
        if chest.shrinking:
            return False, f"chest {chest.id} di dalam miasma"
        around, frontier, seen = 0, [chest.id], {chest.id}
        for _ in range(2):
            nxt = []
            for nid in frontier:
                for a in self.nodes[nid].adj:
                    if a in seen or a not in self.nodes:
                        continue
                    seen.add(a)
                    n = self.nodes[a]
                    if n.shrinking:
                        return False, f"chest {chest.id} dekat miasma"
                    if n.type in (2, 5, 6):
                        around += 1
                    nxt.append(a)
            frontier = nxt
        if around >= 3:
            return True, f"chest {chest.id} aman, {around} battle/event di sekitarnya"
        return False, f"chest {chest.id} sepi ({around} battle/event)"

    def discard_books(self, classify):
        """Owned books worth changing away: bad effects, the setup's discard list or book_change patterns.
        Books on the setup's keep list are never included. classify = rules.classify_book."""
        keep = {int(x) for x in self.book_prefs.get("keep") or []}
        discard = {int(x) for x in self.book_prefs.get("discard") or []}
        return [b for b in self.owned.values() if b.status_id not in keep and (
            b.status_id in discard or classify(b, {})[0] < 0
            or any(p.lower() in b.text.lower() for p in self.discard_patterns))]

    def npc_party(self):
        """Allies in party order: index 0-2 = main, 3-4 = sub (same order as the Reorder Party popup)."""
        return [m for m in self.party if not m["is_pc"]]

    def party_hp_ratio(self):
        if not self.party:
            return None
        return min(m["hp"] / m["max_hp"] for m in self.party)

    def has_dead(self):
        return any(m["hp"] <= 0 for m in self.party)


def foe_level(name):
    import re
    m = re.search(r"lvl\s*(\d+)", (name or "").lower())
    return int(m.group(1)) if m else None


def _flatten(items):
    for it in items:
        if isinstance(it, list):
            yield from _flatten(it)
        elif isinstance(it, dict):
            yield it


def _book(b):
    return Book(b.get("status_id"), b.get("name") or "", int(b.get("rarity") or 1),
                bool(b.get("is_duplication_possible")), int(b.get("num") or 1))
