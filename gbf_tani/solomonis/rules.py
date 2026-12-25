"""Decisions for Solomonis, following Faldi's rules (docs/solomonis/research_notes.md, sections 5, 6, 8, 12).

Every function returns (choice, reason) so the advisor/bot can log why.
"""
import re

from gbf_tani.solomonis import events

# ---------------------------------------------------------------------------
# Guidebook picks (section 8)
# ---------------------------------------------------------------------------

TIER_SCORES = [
    # (score, label, patterns) — first match wins, checked in this order
    (100, "ekonomi", [r"sephira coin", r"\bcoins?\b", r"crest", r"guidebook effect", r"additional guidebook"]),
    (90, "turn cut", [r"turn cut", r"cooldown.*\bcut\b", r"\bcut\b.*cooldown"]),
    (30, "charge attack", [r"charge attack", r"\bc\.a\.", r"charge bar", r"chain burst"]),
    (50, "normal attack", [r"normal attack", r"multiattack", r"double attack", r"triple attack"]),
    (40, "skill", [r"\bskill"]),
    (20, "bertahan", [r"dmg taken", r"mitigat", r"dmg reduction", r"\bdef\b", r"regen", r"heal"]),
    (70, "damage umum", [r"amplify", r"\batk \+", r"elemental atk", r"dmg cap", r"bonus (?:elemental )?dmg",
                         r"superior", r"critical"]),
]
RULER_PATTERN = r"ruler|forest area|volcanic area|lake area"
DRAWBACK_PATTERNS = [r"chance to miss", r"\bmiss\b(?!.*won't)", r"hit to dmg", r"dmg taken \+",
                     r"\bcurse\b", r"\bcursed\b(?! guidebook)"]
NO_MISS_PATTERN = r"won't miss"
RARITY_BONUS = 40  # per rarity step above 1 (gold = rarity 3)
# books worth taking only after another one (Faldi, GUI numbers of 25 Dec 2026 in brackets):
# specialty books need "all weapon types as specialty" (59), race books need "all character types" (60)
BOOK_REQUIRES = {
    89: 59,   # [13] Bonus Elemental C.A. DMG to gun/melee/bow/harp/katana-specialty allies
    88: 59,   # [14] Bonus Elemental DMG to sabre/dagger/spear/axe/staff-specialty allies
    34: 60,   # [33] Amplify Human and Geonoid allies' DMG +30%
    37: 60,   # [47] Bonus Elemental DMG to Harvin and Wolvir allies (30%)
    38: 60,   # [63] Primal and Other allies' DMG cap +50%
    35: 60,   # [59] Normal attack hit count for Erune and Levleath allies +1
}
BOOK_NEEDS_NAME = {59: "all weapon types as specialty", 60: "all character types"}
COMBO_MISS_LABEL = "combo miss"   # a "chance to miss" book is only taken while holding "won't miss"
COMBO_TIER_STEP = 10000           # pick_book: keeps 3-star priority > combo miss > the rest apart


EVOKER_BOOK = r"only if .+ is a main ally"   # e.g. "(Only if Fraux is a main ally)"


def classify_book(book, owned):
    """Return (score, label) for one offered book."""
    text = book.text.lower()
    if re.search(EVOKER_BOOK, text):
        return 1000, "buku khusus evoker"
    owned_texts = [b.text.lower() for b in owned.values()]
    if not book.stackable and book.status_id in owned:
        return -500, "sudah punya (gak bisa ditumpuk)"
    if any(re.search(p, text) for p in DRAWBACK_PATTERNS) and not re.search(NO_MISS_PATTERN, text):
        if "miss" in text and any(re.search(NO_MISS_PATTERN, t) for t in owned_texts):
            return 120 + (book.rarity - 1) * RARITY_BONUS, f"{COMBO_MISS_LABEL} (udah punya 'won't miss')"
        return -1000, "ada efek jelek"
    if re.search(RULER_PATTERN, text):
        return 5, "buku area ruler (lemah buat bot)"
    for score, label, patterns in TIER_SCORES:
        if any(re.search(p, text) for p in patterns):
            return score + (book.rarity - 1) * RARITY_BONUS, label
    return 20 + (book.rarity - 1) * RARITY_BONUS, "lainnya"


ERASE_CURSE_RARITY = 99   # curse effects come with rarity 99 (knowledge.CURSE_RARITY)


def in_book_list(book, prefs, mode):
    """Is the book on the setup's priority / keep / discard list (by id, or by name for placeholder curses)?"""
    prefs = prefs or {}
    if book.status_id is not None and book.status_id in {int(x) for x in prefs.get(mode) or []}:
        return True
    from gbf_tani.solomonis.knowledge import norm_name
    return norm_name(book.text) in set(prefs.get(mode + "_names") or [])


def pick_erase(books, owned, prefs=None):
    """Spring "erase a guidebook effect": the held effect worth least — drawbacks / curses first, then the
    setup's discard list, then the lowest value. Returns (index, reason) or (None, reason)."""
    if not books:
        return None, "daftar buku buat dihapus belum kebaca"
    worst = None
    for i, b in enumerate(books):
        others = {k: v for k, v in owned.items() if k != b.status_id}   # judge it as if not held
        _, scored = pick_book([b], others, prefs)
        _book, score, label = scored[0]
        if b.rarity == ERASE_CURSE_RARITY and re.search(r"-\s?\d+%|decrease|reduc|lower", b.text.lower()):
            score, label = -2000, "kutukan yang cuma bikin rugi"
        if b.rarity == ERASE_CURSE_RARITY and in_book_list(b, prefs, "discard"):
            score, label = -5000, "kutukan di daftar Discard"
        if worst is None or score < worst[1]:
            worst = (i, score, f"hapus '{b.text[:60]}' ({label})")
    return worst[0], worst[2]


def pick_carryover(books):
    """Blank Guidebook at the start (Faldi): coins per battle/event first, else ATK / amplify, else best score.
    Returns (index, reason) or (None, reason)."""
    if not books:
        return None, "daftar buku warisan belum kebaca"
    def rank(i_b):
        i, b = i_b
        text = b.text.lower()
        if re.search(r"coin", text) and re.search(r"battle|event", text):
            return (3, b.rarity, -i)
        score, label = classify_book(b, {})
        if label == "damage umum" and re.search(r"amplify|\batk\b", text):
            return (2, score, -i)
        return (1, score, -i)
    idx, book = max(enumerate(books), key=rank)
    return idx, f"warisan: {book.text} ({classify_book(book, {})[1]})"


BOOK_PRIORITY_BASE = 900    # player's priority books: above every normal book, below evoker books (1000)
BOOK_DISCARD_SCORE = -800   # player's discard list: only taken when nothing else is offered


def pick_book(offer, owned, prefs=None):
    """Return (best Book, [(Book, score, label)] sorted best first). prefs = GUI book lists (state.book_prefs)."""
    prefs = prefs or {}
    priority = [int(x) for x in prefs.get("priority") or []]
    discard = {int(x) for x in prefs.get("discard") or []}

    def score(b):
        need = BOOK_REQUIRES.get(b.status_id)
        if need is not None and need not in owned:
            return -1000, f"butuh buku {need} dulu ({BOOK_NEEDS_NAME.get(need, '?')})"
        base, label = classify_book(b, owned)
        if base >= 1000 or base <= -500:      # evoker book / already owned unstackable stay as they are
            return base, label
        if b.status_id in priority:
            return BOOK_PRIORITY_BASE - priority.index(b.status_id), "prioritas setup"
        if b.status_id in discard or in_book_list(b, prefs, "discard"):
            return BOOK_DISCARD_SCORE, "daftar buang setup"
        return base, label

    scored = [(b, *score(b)) for b in offer]
    if any(label.startswith(COMBO_MISS_LABEL) for _b, _s, label in scored):
        # "chance to miss" book while holding "won't miss" (Faldi): taken right after the 3-star priority
        # books (and evoker books), before every other book, priority list included
        def tier(t):
            b, sc, label = t
            if sc >= 1000 or (label == "prioritas setup" and b.rarity == 3):
                return 0
            return 1 if label.startswith(COMBO_MISS_LABEL) else 2
        scored = [(b, sc + (2 - tier((b, sc, label))) * COMBO_TIER_STEP, label) for b, sc, label in scored]
    scored.sort(key=lambda t: -t[1])
    return (scored[0][0] if scored else None), scored


# ---------------------------------------------------------------------------
# Events (section 12)
# ---------------------------------------------------------------------------

# (pattern on any choice title/text, pattern of the choice to take, reason)
EVENT_POLICY = [
    (r"resist", r"resist", "Reaper: lawan, gampang"),
    (r"punish", r"punish", "Info seller: hajar"),
    (r"receive training", r"receive training", "Old woman: lawan"),
    (r"exterminate", r"exterminate", "Jamur: basmi (Lvl 30)"),
    (r"receive wisdom", r"receive wisdom", "Portal: ambil buku unik"),
    (r"draw", r"draw", "Fortune teller: ambil, biasanya bagus"),
    (r"^refuse", r"^refuse", "Goblin: tolak kalau buku udah bagus"),
    (r"use the scroll", r"use the scroll", "Altar: dapat ally"),
    (r"keep mining|continue mining", r"keep mining|continue mining", "Tambang: lanjut sekali"),
    (r"\bmine\b|mining", r"\bmine\b|mining", "Tambang: gali"),
    (r"challenge|fight|battle|confront|defeat", r"challenge|fight|battle|confront|defeat",
     "Event battle: lawan buat buku"),
]


def pick_event(choices, state):
    """Return (choice dict or None, reason)."""
    usable = [c for c in choices if not c.get("is_disabled")]
    if not usable:
        return None, "gak ada pilihan yang bisa dipilih"
    all_text = " ".join(f"{c.get('title', '')} {c.get('text', '')}" for c in usable).lower()
    # answers the player set in the GUI win over every rule (specials, strange flower, events.py)
    from gbf_tani.solomonis.catalog import pick_override
    titles = " | ".join((c.get("title") or "").lower() for c in choices)
    chosen = pick_override(usable, titles, " ".join(state.event_texts).lower(), state.event_answers,
                           events._find, events._leave)
    if chosen is not None:
        choice, reason, flags = chosen
        state.force_full_auto = "full_auto" in flags
        state.force_attack = "attack" in flags
        return choice, reason
    sid = state.current_special()
    node = state.nodes.get(state.current)
    if sid is not None and node is not None and not special_plan(node, state)[0]:
        leave = _find(usable, r"leave")
        if leave is not None:
            return leave, f"{special_plan(node, state)[2]} → tinggalin dulu"
    if sid in SPECIAL_EVENT_IDS | CULTIST_IDS | {CULT_FOUNDER_ID}:
        fight = any(c.get("is_quest_check") for c in usable if c.get("choice_id") != 1)
        leave = _find(usable, r"leave")
        name = (special_info(state, sid) or {}).get("title") or f"special {sid}"
        hp = state.party_hp_ratio()
        if fight and leave is not None and state.phase() == 1:
            return leave, f"{name}: special yang tarung → dihajar nanti di fase 2"
        if fight and leave is not None and hp is not None and hp < FIGHT_STOP_HP:
            return leave, f"{name}: HP party tinggal {hp:.0%} → berhenti"
        if fight:
            choice = next((c for c in usable if c.get("is_quest_check")), None)
            if choice is not None:
                return choice, f"{name}: fase 2 → hajar"
    if re.search(r"strange flower", all_text):
        bad = state.discard_books(classify_book)
        if bad:
            choice = _find(usable, r"touch")
            if choice is not None:
                return choice, f"23 Bunga aneh: ada buku buat dibuang ({bad[0].text[:40]})"
        leave = _find(usable, r"leave")
        if leave is not None:
            return leave, "23 Bunga aneh: gak ada buku jelek/daftar buang → tinggalin"
    return events.pick_event(choices, state)


SUMMON_MIN_HP = 0.45


def _find(choices, pattern):
    pattern = pattern.lstrip("^")
    for c in choices:
        if re.search(pattern, f"{c.get('title', '')}".lower()):
            return c
    for c in choices:
        if re.search(pattern, f"{c.get('title', '')} {c.get('text', '')}".lower()):
            return c
    return None


# ---------------------------------------------------------------------------
# Route (section 5)
# ---------------------------------------------------------------------------

NODE_VALUE = {0: -1, 2: 3, 5: 3, 6: 3, 7: 1, 9: 0, 3: -6, 4: -6, 11: -8, 1: 0}
MAX_DEPTH = 7
MAX_MIASMA_STEPS = 3
SHOP_COINS = 1000
SHOP_BUYING = True


def node_value(node, state, visited_in_path):
    if node.id in visited_in_path:
        return -3
    if node.id in state.recent[:4]:
        return -3  # just came from there: no ping-pong
    if node.type == 10:
        return special_plan(node, state)[1]
    if node.type in FOE_NODE_VALUE:
        return foe_plan(node, state)[1]
    if node.type == 8:
        # the bot can't buy yet → a shop visit is a wasted step (worth 4 again once buying works)
        if SHOP_BUYING and state.coins >= SHOP_COINS and node.id not in state.used_shops:
            return 4
        return -2
    if node.type == 7:
        hp = state.party_hp_ratio()
        return 5 if (state.has_dead() or (hp is not None and hp < 0.6)) else 1
    value = NODE_VALUE.get(node.type, 0)
    if node.type == 0 and node.visited:
        value -= 1
    return value


def _avoid(node, state):
    """Special nodes we don't want to enter: stepping on them often opens no Remain popup (the fight just
    starts), so routes go around them instead of through them."""
    return node.type == 10 and not special_plan(node, state)[0]


CLOSING_SAFE_NODES = 15     # miasma closing on the boss: this few safe nodes left → go to the boss
CLOSING_HP = 0.55           # …or party HP below this (each miasma step ≈ -30%)


def closing_boss(state):
    """Level-2 miasma closing in on the boss (status 3): when the safe area is small or HP is low, the
    boss is the goal (Faldi: "darah dah tipis bukannya langsung ke boss malah maksa ngambil chest").
    The miasma doesn't eat nodes in a clean circle, so guessing the next ones isn't safe — head in.
    Only along a path the party survives (miasma steps it can afford with its HP); no such path → None,
    and the normal planner keeps it out of the miasma instead.
    Returns (boss node, reason, path) or (None, None, None)."""
    info = state.miasma or {}
    if info.get("level") != 2 or info.get("status") != 3 or state.boss_defeated:
        return None, None, None
    boss = state.nodes.get(info.get("center_node_id"))
    if boss is None or boss.type != 1 or state.current not in state.nodes:
        return None, None, None
    safe = sum(1 for n in state.nodes.values() if not n.shrinking)
    hp = state.party_hp_ratio()
    if hp is not None and hp < CLOSING_HP:
        why = f"miasma ngerapet ke boss, HP {hp:.0%} → langsung ke boss"
    elif safe <= CLOSING_SAFE_NODES:
        why = f"miasma ngerapet ke boss, tinggal {safe} node aman → langsung ke boss"
    else:
        return None, None, None
    # to the boss the party only has to arrive alive (no reserve kept: the miasma doesn't reach the boss)
    steps = MAX_MIASMA_STEPS if hp is None else max(0, int((hp - 0.02) / MIASMA_STEP_DMG))
    path = survivable_path(state, state.current, boss.id, steps)
    if not path:
        return None, None, None
    return boss, why, path


def affordable_miasma(hp):
    """Miasma steps the party survives with HP share hp (≈30% each, keeping a reserve)."""
    if hp is None:
        return MAX_MIASMA_STEPS
    return max(0, min(MAX_MIASMA_STEPS, int((hp - MIASMA_HP_RESERVE) / MIASMA_STEP_DMG)))


def survivable_path(state, start, goal, max_miasma):
    """Shortest path start → goal with at most max_miasma steps on miasma nodes (none = []).
    Specials we wouldn't enter are walked around like in shortest_path."""
    eta = miasma_eta(state)
    prev = {(start, 0): None}
    depth = {(start, 0): 0}
    queue = [(start, 0)]
    while queue:
        cur, m = queue.pop(0)
        if cur == goal:
            path, key = [], (cur, m)
            while key[0] != start:
                path.append(key[0])
                key = prev[key]
            return path[::-1]
        for nxt in state.nodes[cur].adj:
            node = state.nodes.get(nxt)
            if node is None or (nxt != goal and _avoid(node, state)):
                continue
            arrive = depth[(cur, m)] + 1
            m2 = m + (1 if node.shrinking or eta.get(nxt, 99) <= arrive else 0)
            if m2 > max_miasma or (nxt, m2) in prev or any((nxt, k) in prev for k in range(m2)):
                continue
            prev[(nxt, m2)] = (cur, m)
            depth[(nxt, m2)] = arrive
            queue.append((nxt, m2))
    return []


def route_target(state):
    """Goal that overrides farming (Faldi): the Floating Castle Researcher first, then the real portal;
    Returns (node, name) or (None, None). (The boss under a closing miasma: closing_boss.)"""
    researcher = [n for n in state.nodes.values() if n.type == 10 and n.special == 8]
    if researcher:
        return researcher[0], "Researcher (S1)"
    portals = [n for n in state.nodes.values() if n.type == 10 and n.special in (5, 6, 7)]
    if state.researcher_done and len(portals) == 1:
        return portals[0], "portal asli (S2)"
    return None, None


MIASMA_STEP_COST = 5


def _path_tiebreak(node, state, is_goal):
    """Small extra cost so that among equally short paths the bot takes the one through battles / events /
    chests, and not through foes it would only Remain on (Faldi: "kenapa gak lewat node battle biasa").
    Never adds up to a whole extra step for a normal path, so the path stays the shortest."""
    if is_goal:
        return 0
    if node.type in FOE_NODE_VALUE and not foe_plan(node, state)[0]:
        return PATH_FOE_PENALTY
    if not node.visited and NODE_VALUE.get(node.type, 0) > 0:
        return -PATH_GOOD_BONUS
    return 0


PATH_FOE_PENALTY = 0.6    # a foe we'd only Remain on: worth almost a step to go around
PATH_GOOD_BONUS = 0.45    # battle / event / chest on the way: two of them pay for a 1-step detour (Faldi:
                          # go straight to the goal, but take a good branch on the way)
PATH_BUFFER_COST = {1: 1.5, 2: 0.5}   # path step next to / 2 nodes from the miasma (while it moves)


def shortest_path(state, start, goal, allow_teleport_from_start=False):
    """Fewest-steps path start→goal (node ids, without start), teleporter pairs as 1-step links,
    miasma nodes cost extra. None if unreachable."""
    import heapq
    if start not in state.nodes or goal not in state.nodes:
        return None
    best = {start: 0}
    prev = {}
    queue = [(0, start)]
    hops = miasma_hops(state)
    eta = miasma_eta(state)
    for nid, e in eta.items():
        if e <= 2:
            hops[nid] = min(hops.get(nid, 9), e)
    while queue:
        cost, nid = heapq.heappop(queue)
        if nid == goal:
            path = []
            while nid != start:
                path.append(nid)
                nid = prev[nid]
            return path[::-1]
        if cost > best.get(nid, float("inf")):
            continue
        links = list(state.nodes[nid].adj)
        partner = state.teleport_partner(nid)
        if partner is not None and (nid != start or allow_teleport_from_start):
            links.append(partner)
        for nxt in links:
            node = state.nodes.get(nxt)
            if node is None or (nxt != goal and _avoid(node, state)):
                continue
            step = (1 + (MIASMA_STEP_COST if node.shrinking else PATH_BUFFER_COST.get(hops.get(nxt), 0))
                    + _path_tiebreak(node, state, nxt == goal))
            if cost + step < best.get(nxt, float("inf")):
                best[nxt] = cost + step
                prev[nxt] = nid
                heapq.heappush(queue, (cost + step, nxt))
    return None


MIASMA_COST = 2.5           # route score per miasma step when HP is fine (a near chest/event pays for it)
MIASMA_COST_LOW_HP = 6
MIASMA_COST_HP = 0.6
MIASMA_CROSS_DEPTH = 2      # a miasma step is allowed as the 1st or 2nd step of a plan only
OUTER_BONUS = 1.5           # before the miasma: outer nodes first (the miasma eats them first)
MIASMA_BUFFER_PENALTY = {1: 3.0, 2: 1.5}   # while the miasma moves: route value lost on a node 1 / 2 steps
                                            # from it (Faldi: keep 2 nodes away, it eats them next)
MIASMA_STEP_DMG = 0.30      # share of max HP one step on a miasma node takes (seen in the game data)
MIASMA_HP_RESERVE = 0.15    # HP share to keep after miasma steps


def miasma_moving(state):
    info = state.miasma or {}
    return bool(info.get("is_miasmic")) and info.get("status") in (1, 3)


MIASMA_TAKES_DEFAULT = 5     # nodes the miasma takes per move before it was seen this run


def miasma_eta(state):
    """While the miasma moves: for each safe node, after how many of our moves it is probably taken.
    It closes from the outside towards its centre (center_position), the farthest nodes first, about as
    many per move as it took on the last moves. {} when it doesn't move or the centre is unknown."""
    info = state.miasma or {}
    if not miasma_moving(state) or info.get("center_position_x") is None:
        return {}
    cx, cy = info["center_position_x"], info.get("center_position_y") or 0
    safe = sorted((n for n in state.nodes.values() if not n.shrinking),
                  key=lambda n: -((n.x - cx) ** 2 + (n.y - cy) ** 2))
    counts = state.shrink_counts or [MIASMA_TAKES_DEFAULT]
    per_move = max(1.0, sum(counts) / len(counts))
    center = info.get("center_node_id")          # level 2: the boss in the middle is never taken
    return {n.id: int(rank // per_move) + 1 for rank, n in enumerate(n for n in safe if n.id != center)}


def miasma_hops(state):
    """Steps from each node to the nearest miasma node while the miasma moves ({} when it doesn't)."""
    if not miasma_moving(state):
        return {}
    dist = {n.id: 0 for n in state.nodes.values() if n.shrinking}
    queue = list(dist)
    while queue:
        cur = queue.pop(0)
        if dist[cur] >= 2:
            continue
        for a in state.nodes[cur].adj:
            if a in state.nodes and a not in dist:
                dist[a] = dist[cur] + 1
                queue.append(a)
    return dist


def miasma_pressure(state, hp):
    """Extra route value before the miasma starts (Faldi: explore outside first until it comes): the
    farther from the middle, the more. Once it moves the bot keeps 2 nodes away instead (no bonus)."""
    info = state.miasma or {}
    if info.get("status") == 2:
        return {}
    safe = [n for n in state.nodes.values() if not n.shrinking]
    if not safe:
        return {}
    center = state.nodes.get(info.get("center_node_id"))
    if center is not None:
        cx, cy = center.x, center.y
    else:
        cx, cy = sum(n.x for n in safe) / len(safe), sum(n.y for n in safe) / len(safe)
    if not info.get("is_miasmic"):
        dist = {n.id: ((n.x - cx) ** 2 + (n.y - cy) ** 2) ** 0.5 for n in safe}
        far = max(dist.values()) or 1
        return {nid: OUTER_BONUS * d / far for nid, d in dist.items()}
    return {}


def plan_route(state):
    """Best path from the current node. Return (path [node ids, without current], reason)."""
    if state.current not in state.nodes:
        return [], "posisi belum diketahui (buka/refresh peta dulu)"
    start = state.nodes[state.current]

    boss, why, path = closing_boss(state)
    if path:
        return path, f"{why} ({len(path)} langkah, cuma lewat miasma yang masih kuat ditahan)"

    hp = state.party_hp_ratio()
    hops = miasma_hops(state)
    target, name = route_target(state)
    if target is not None and target.id != start.id:
        near = min(hops.get(target.id, 9), miasma_eta(state).get(target.id, 99))
        if near <= 2 and state.phase() == 1:
            # Faldi: even S1/S2 aren't worth walking into the miasma; they can wait for phase 2
            name = None
        else:
            path = shortest_path(state, start.id, target.id)
            if path and sum(1 for n in path if state.nodes[n].shrinking) <= affordable_miasma(hp):
                return path, f"menuju {name} lewat jalur tercepat ({len(path)} langkah, teleport kalau perlu)"


    best = ([], float("-inf"))
    # every step on a miasma node costs ~30% HP: allow fewer of them the lower the party's HP is
    max_miasma = affordable_miasma(hp)
    miasma_cost = MIASMA_COST if hp is None or hp >= MIASMA_COST_HP else MIASMA_COST_LOW_HP
    pressure = miasma_pressure(state, hp)
    eta = miasma_eta(state)
    # depth-limited search with pruning by an optimistic bound
    stack = [(start.id, [], 0.0, 0)]
    while stack:
        nid, path, score, miasma = stack.pop()
        # a plan may cross the miasma (1-3 nodes) but must not end inside it (or where it is about to be)
        if path and score > best[1] and not state.nodes[path[-1]].shrinking \
                and eta.get(path[-1], 99) > len(path) + 1:
            best = (path, score)
        if len(path) >= MAX_DEPTH:
            continue
        for nxt in state.nodes[nid].adj:
            node = state.nodes.get(nxt)
            if node is None or (path and nxt == path[-1]) or _avoid(node, state):
                continue
            arrive = len(path) + 1                       # our move number when we step on it
            taken = node.shrinking or eta.get(nxt, 99) <= arrive   # in the miasma by then
            m = miasma + (1 if taken else 0)
            if m > max_miasma:
                continue
            if taken and len(path) >= MIASMA_CROSS_DEPTH:
                continue          # cross the miasma only close by, for something right behind it (Faldi)
            discount = 0.85 ** len(path)
            value = node_value(node, state, set(path) | {start.id})
            if value > 0:
                value += pressure.get(nxt, 0)
            # Faldi: keep 2 nodes away from the miasma — nodes it reaches soon after we'd be there
            # (or right next to it now) lose value
            soon = eta.get(nxt, 99) - arrive
            close = min(hops.get(nxt, 9), soon if soon > 0 else 9)
            gain = value * discount - (miasma_cost if taken else MIASMA_BUFFER_PENALTY.get(close, 0))
            stack.append((nxt, path + [nxt], score + gain, m))
    if best[0] and best[1] <= 0:
        # nothing worth doing within reach (e.g. cleared area after the first boss): head for the
        # nearest worthwhile node by the shortest path instead of shuffling between empty nodes
        goals = [n for n in state.nodes.values()
                 if n.id != start.id and not n.shrinking and node_value(n, state, set()) > 1]
        paths = [p for p in (survivable_path(state, start.id, n.id, max_miasma) for n in goals)
                 if p and eta.get(p[-1], 99) > len(p) + 2]     # not where the miasma gets right after
        if paths:
            path = min(paths, key=len)
            goal = state.nodes[path[-1]]
            return path, f"sekitar sini kosong → ke {goal.label} terdekat (node {goal.id}, {len(path)} langkah)"
    if not best[0] and start.shrinking:
        path = _bfs(state, start.id, lambda n: not n.shrinking)
        if path:
            return path, "lagi di dalam miasma → jalan tercepat keluar"
    if not best[0]:
        return [], "gak ada jalan"
    return best[0], f"rute {len(best[0])} langkah, skor {best[1]:.1f} (banyakin battle/event/chest, hindari miasma)"


def _bfs(state, start, goal):
    prev = {start: None}
    queue = [start]
    while queue:
        cur = queue.pop(0)
        if cur != start and goal(state.nodes[cur]):
            path = []
            while cur != start:
                path.append(cur)
                cur = prev[cur]
            return path[::-1]
        for nxt in state.nodes[cur].adj:
            if nxt in state.nodes and nxt not in prev:
                prev[nxt] = cur
                queue.append(nxt)
    return []


def teleport_choice(state):
    """At a teleporter whose destination is known (state.pending_warp): (teleport?, reason)."""
    dest = state.nodes.get(state.pending_warp)
    cur = state.nodes.get(state.current)
    if dest is None or cur is None:
        return False, "tujuan teleport gak diketahui"
    target, name = route_target(state)
    if target is not None:
        path = shortest_path(state, cur.id, target.id, allow_teleport_from_start=True)
        if path and path[0] == dest.id:
            return True, f"jalur tercepat ke {name} lewat teleport ({len(path)} langkah)"
        return False, f"ke {name} lebih cepat jalan kaki"
    if dest.shrinking:
        return False, f"tujuan {dest.id} di dalam miasma"
    if state.in_miasma_soon():
        return True, f"lagi di/dekat miasma → teleport ke {dest.id} (aman)"
    here = plan_route(state)
    saved = state.current
    state.current = dest.id
    there = plan_route(state)
    state.current = saved
    score = lambda r: float(r[1].split("skor ")[1].split(" ")[0]) if "skor " in r[1] else float("-inf")
    if score(there) > score(here) + 2:
        return True, f"rute dari {dest.id} lebih bagus ({score(there):.1f} vs {score(here):.1f})"
    return False, f"rute di sini lebih bagus ({score(here):.1f} vs {score(there):.1f})"


def distance(state, a, b):
    path = _bfs(state, a, lambda n: n.id == b)
    return len(path) if path else None


# ---------------------------------------------------------------------------
# Battle (section 6)
# ---------------------------------------------------------------------------

EVENT_NODE_TYPES = {5}  # plus type 10 nodes holding a Special Event (see is_event_node)


def is_event_node(node):
    """Event space, or a special node whose content is an event (not Cultist / Cult Founder / portal battles)."""
    return node is not None and (node.type in EVENT_NODE_TYPES or (node.type == 10 and node.special in SPECIAL_EVENT_IDS))

SPECIAL_EVENT_IDS = {4} | set(range(9, 19))
FIGHT_STOP_HP = 0.5   # inside a fight special in phase 2: stop when the weakest member is below this


CULTIST_IDS = {2, 3}
CULT_FOUNDER_ID = 1


FOE_NODE_VALUE = {3: 4, 11: 5, 4: 3}   # Strong Foe, Terrifying Foe, Ruler when allowed
MIN_PARTY_FOR_STRONG = 4


def strong_fights_allowed(state):
    """Strong / Terrifying / Ruler / cult: only in phase 2 with a party of 4 (Faldi)."""
    return state.phase() == 2 and len(state.party) >= MIN_PARTY_FOR_STRONG


def foe_plan(node, state):
    """For Strong Foe / Terrifying Foe / Ruler nodes: (fight?, route value, reason)."""
    if strong_fights_allowed(state):
        return True, FOE_NODE_VALUE.get(node.type, 3), "fase 2 + party 4 → lawan"
    why = "fase 1" if state.phase() == 1 else f"party baru {len(state.party)} orang"
    return False, -2, f"{why} → lewat aja (Remain)"


def special_plan(node, state):
    """For a type-10 node: (enter?, route value, reason). Faldi's rules:
    - fight specials (learned) and the cult only in phase 2;
    - Cultists (smiling purple) before the Cult Founder (stronger for each Cultist left)."""
    sid, phase = node.special, state.phase()
    if sid in CULTIST_IDS:
        ok = strong_fights_allowed(state)
        return (ok, 7 if ok else -2, "Cultist: fase 2 + party 4")
    if sid == CULT_FOUNDER_ID:
        cultists_left = any(n.type == 10 and n.special in CULTIST_IDS for n in state.nodes.values())
        if strong_fights_allowed(state) and not cultists_left:
            return True, 6, "Cult Founder: Cultist udah habis"
        return False, -3, "Cult Founder: habisin Cultist dulu / tunggu fase 2"
    if sid in SPECIAL_EVENT_IDS:
        info = special_info(state, sid)
        if info is None:
            return True, 5, "special baru: lihat isinya"
        if info.get("fight"):
            return (phase == 2, 6 if phase == 2 else -2, "special tarung: fase 2")
        return True, 4, "special tanpa tarung"
    if sid == 8:
        return True, 12, "Researcher"
    if sid in (5, 6, 7):
        return True, 9, "Portal"
    return True, 4, "special"


def special_info(state, special_id):
    kb = getattr(state, "knowledge", None)
    return kb.get(special_id) if kb is not None and special_id is not None else None


ATTACK_SHARE = 0.30  # one MC hit removing this much of the foe's max HP → just ATTACK
TURN_SHARE_MARGIN = 0.9   # foe HP left ≤ this × one ATTACK turn's share (measured) → ATTACK
# Phase 2 map/event foes are as easy as phase 1 ones (Faldi): Lvl 90 ≈ Lvl 30, Lvl 95 ≈ Lvl 50.
LEVEL_EQUIVALENT = {90: 30, 95: 50}


FIXED_LEVEL_NODE_TYPES = {1, 3, 4, 10, 11}  # boss, strong, ruler, special, terrifying: same level in both phases


def battle_action(foe_name, hp, hpmax, history, from_event=False, expected_damage=None, fixed_level=False,
                  mc_share=None, level_share=None, turn_share=None, level_turn_share=None):
    """Return (action, reason).
    Levels 30/50 (phase 1) and 90/95 (phase 2) are the normal map/event foes.
    Any other level (special events, Terrifying Foe, Ruler, bosses) is judged by damage share."""
    """Return (action, reason).
    action: 'attack' / 'auto_then_attack' (auto 2 s, then ATTACK) / 'auto1_then_attack' / 'full_auto' / 'skills'."""
    m = re.search(r"lvl\s*(\d+)", foe_name.lower())
    level = int(m.group(1)) if m else None
    eff = None if fixed_level else LEVEL_EQUIVALENT.get(level, level)
    lv = f"Lvl {level}" + (f" (≈{eff})" if eff not in (None, level) else "")
    if hp <= 1:
        return "attack", "HP musuh 1 → ATTACK + refresh"
    # Faldi: when one ATTACK turn (MC + allies, measured from earlier turns) takes at least the HP the
    # foe has left → just ATTACK, save the skills. This battle first, else earlier foes of the same level.
    tshare = turn_share if turn_share is not None else level_turn_share
    if tshare is not None and hp / hpmax <= tshare * TURN_SHARE_MARGIN:
        where = "battle ini" if turn_share is not None else "battle lvl sama sebelumnya"
        return "attack", (f"{lv}: sisa HP {hp / hpmax:.0%} ≤ 1 turn ATTACK ±{tshare:.0%} ({where}) "
                          f"→ ATTACK, skill dihemat")
    # Faldi: one MC hit taking ≥30% (≈90% with a triple attack) → just ATTACK.
    # Measured in this battle, else from earlier battles against foes of the SAME level.
    share = mc_share if mc_share is not None else level_share
    measured = "1 pukulan MC" if mc_share is not None else "1 pukulan MC (battle lvl sama sebelumnya)"
    if eff is not None and eff <= 30:
        if from_event:
            return "auto_then_attack", f"{lv} di event → auto 2 detik, lalu ATTACK + refresh"
        return "attack", f"{lv} → ATTACK + refresh"
    if eff == 50:
        if from_event:
            return "full_auto", f"{lv} di event → full auto"
        if share is not None and share >= ATTACK_SHARE:
            return "attack", f"{lv}: {measured} {share:.0%} HP → ATTACK"
        return "full_auto", f"{lv} → full auto"
    # fixed-level foes: special events, Terrifying Foe, Ruler, bosses
    if level is not None and level <= 30:
        if from_event:
            return "auto_then_attack", f"{lv} di event → auto 2 detik, lalu ATTACK + refresh"
        return "attack", f"{lv} → ATTACK + refresh"
    if share is not None and share >= ATTACK_SHARE:
        return "attack", f"{lv}: {measured} {share:.0%} HP → ATTACK"
    extra = f" ({measured} ±{share:.0%})" if share is not None else ""
    return "full_auto", f"{lv} → full auto{extra}"


# ---------------------------------------------------------------------------
# Shop (section 11)
# ---------------------------------------------------------------------------

SCROLL_PATTERN = r"scroll"
# scrolls the bot can finish on its own (Summon Scroll → summon unseal screen, not mapped yet)
SHOP_SCROLLS = (r"weapon scroll", r"fellowship scroll")
SHOP_BOOK_SCORE = 50   # a shop book is bought from this score up


def shop_buys(items, state):
    """Books worth buying from one tab's list, best first, within the coins: [(item, reason)]."""
    from gbf_tani.solomonis.state import _book
    coins = state.coins
    books = [it for it in items if it.get("status_id") and it.get("can_purchase") and it.get("stock_num")
             and int(it.get("rarity") or 1) != ERASE_CURSE_RARITY]
    if not books:
        return []
    _best, scored = pick_book([_book(it) for it in books], state.owned, state.book_prefs)
    by_sid = {it["status_id"]: it for it in books}
    picks = []
    for book, score, label in scored:            # same rules as an offer: setup discard / requirements count
        it = by_sid.get(book.status_id)
        if it is not None and score >= SHOP_BOOK_SCORE and it["price"] <= coins:
            coins -= it["price"]
            picks.append((it, f"buku {label} (skor {score})"))
    return picks


def erase_target(state):
    """A held curse the setup marks Discard (Faldi: the shop's erase is only for an unwanted curse)."""
    for sid, b in state.owned.items():
        if b.rarity == ERASE_CURSE_RARITY and in_book_list(b, state.book_prefs, "discard"):
            return b
    return None


def shop_plan(lists, state, bought=()):
    """Everything to buy this visit, in order: [(tab, item, reason)] within the coins.
    1) guidebook buffs, 2) weapon / fellowship scroll (only at 1000+ coins), 3) Effect Erasure — only for a
    held curse on the Discard list, only at the shop before the last boss (phase 2), and only with the
    coins left after 1) and 2)."""
    fresh = lambda tab: [it for it in lists.get(tab, []) if (tab, it.get("lineup_id")) not in bought]
    plan, coins = [], state.coins
    for it, why in shop_buys(fresh("1"), state):
        plan.append(("1", it, why))
        coins -= it["price"]
    if state.coins >= SHOP_COINS:
        for pattern in SHOP_SCROLLS:               # weapon scroll first, then fellowship
            for it in fresh("2"):
                name = (it.get("name") or it.get("item_name") or "").lower()
                if it.get("can_purchase") and it.get("stock_num") and re.search(pattern, name) \
                        and it.get("price", 0) <= coins:
                    plan.append(("2", it, "scroll (koin ≥ 1000)"))
                    coins -= it["price"]
    # Faldi: erase only at the shop before the last boss (phase 2), with what's left after everything else
    curse = erase_target(state) if state.phase() == 2 else None
    if curse is not None:
        for it in fresh("1"):
            name = (it.get("name") or it.get("item_name") or "").lower()
            if re.search(r"eras", name) and it.get("can_purchase") and it.get("stock_num") \
                    and it.get("price", 0) <= coins:
                plan.append(("1", it, f"hapus kutukan '{curse.text[:50]}' (ada di daftar Discard)"))
                coins -= it["price"]
                break
    return plan


# --- party order (Reorder Party popup on the map) ---------------------------------------------
EVOKER_NAME = re.compile(r"only if (.+?) is a main ally", re.I)
MAIN_SLOTS = 3


def evoker_names(owned):
    """Names from owned evoker books, e.g. "(Only if Fraux is a main ally)" → {"fraux"}."""
    names = set()
    for b in owned.values():
        m = EVOKER_NAME.search(b.text)
        if m:
            names.add(m.group(1).strip().lower())
    return names


def plan_party_swap(allies, name_of, wanted, never_front=(), priority=()):
    """Which two popup slots to swap so every ally named in `wanted` (evoker books) is a main ally.

    allies: state.npc_party() (index 0-2 main, 3-4 sub). name_of(char_id) → name or None.
    never_front: names the player keeps out of the main party. priority: ally names, best first.
    An ally already in main is never moved out (Faldi: "kalo udh di main party jgn pernah dituker").
    Returns (sub_index, main_index, reason) or None.
    """
    names = [(name_of(a["char"]) or "").lower() for a in allies]
    blocked = {n.lower() for n in never_front}
    rank = {n.lower(): i for i, n in enumerate(priority)}
    for sub in range(MAIN_SLOTS, len(allies)):
        if names[sub] not in wanted or names[sub] in blocked:
            continue
        out = [i for i in range(min(MAIN_SLOTS, len(allies))) if names[i] not in wanted]
        if not out:
            return None
        # dead first, then whoever is not / lowest in the ally priority list, then the last main slot
        out.sort(key=lambda i: (allies[i]["hp"] > 0, -rank.get(names[i], len(rank) + 1), -i))
        i = out[0]
        why = "mati" if allies[i]["hp"] <= 0 else "prioritas terendah"
        return sub, i, f"buku evoker {names[sub].title()} → ke main, tuker sama {names[i].title() or '?'} ({why})"
    return None


def plan_lineup_swap(allies, lineup, protected=()):
    """One swap that moves the party toward the player's formation for this phase.

    allies: state.npc_party() (index 0-2 main, 3-4 sub). lineup: 5 character ids for main 1-3 / sub 1-2
    ("" = any). protected: character ids that must stay in main (evoker with its book).
    Returns (slot_a, slot_b, reason) or None when the party already matches (or can't get closer).
    """
    ids = [a["char"] for a in allies]
    n = len(ids)
    target = [None] * n
    # a protected ally (evoker with its book) keeps the main slot it is in; whoever the formation wanted
    # there goes to the rest — otherwise evoker swap and formation swap undo each other forever
    for slot in range(min(MAIN_SLOTS, n)):
        if ids[slot] in protected:
            target[slot] = ids[slot]
    for slot, cid in enumerate(lineup[:n]):
        if cid and cid in ids and target[slot] is None and cid not in target:
            target[slot] = cid
    # slots the formation leaves open: whoever already stands there stays (fewest swaps — Faldi:
    # "langsung ke belakang aja", not a 1-by-1 rotation of the whole row)
    for slot in range(n):
        if target[slot] is None and ids[slot] not in target:
            target[slot] = ids[slot]
    placed = {c for c in target if c}
    rest = [c for c in ids if c not in placed]
    for slot in range(n):
        if target[slot] is None:
            target[slot] = rest.pop(0)
    for slot in range(n):
        if ids[slot] == target[slot]:
            continue
        other = ids.index(target[slot])
        if (ids[slot] in protected and other >= MAIN_SLOTS) or (ids[other] in protected and slot >= MAIN_SLOTS):
            continue                 # never push a protected ally into the sub row
        return slot, other, f"formasi fase → slot {slot + 1} = {target[slot]}"
    return None


def lineup_with_evoker(lineup, evoker, replace):
    """Formation once the evoker book is owned: the evoker moves into main, swapping places with `replace`.

    replace: "slot:0" / "slot:1" / "slot:2" (a main slot) or a character id (that ally's place in the
    formation). Returns the new lineup, or None when it can't be worked out (→ the automatic rule decides).
    """
    line = (list(lineup) + [""] * 5)[:5]
    if not evoker or evoker in line[:MAIN_SLOTS]:
        return line
    if replace.startswith("slot:"):
        target = int(replace.split(":")[1])
    elif replace in line[:MAIN_SLOTS]:
        target = line.index(replace)
    else:
        return None
    old = line.index(evoker) if evoker in line else None
    displaced = line[target]
    line[target] = evoker
    if old is not None:
        line[old] = displaced
    return line


def apply_alternates(lineup, party, alternates, phases=None, phase=None):
    """Formation slot whose ally wasn't recruited → taken by that ally's alternative when we have them.
    alternates: {alternative id: the ally they stand in for}. phases: {alternative id: ["1", "2"]} — an
    alternative only counts in the phases listed (missing = every phase)."""
    if phases and phase is not None:
        alternates = {a: m for a, m in alternates.items() if str(phase) in (phases.get(a) or ["1", "2"])}
    line = list(lineup)
    for slot, cid in enumerate(line):
        if not cid or cid in party:
            continue
        alt = next((a for a, main in alternates.items() if main == cid and a in party and a not in line), None)
        if alt:
            line[slot] = alt
    return line
