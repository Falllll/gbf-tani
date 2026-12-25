"""Event choices for Allotropic Microcosm (Faldi's answers, 24 Dec 2026, numbering = gbf.wiki list).

pick_event(choices, state) -> (choice or None, reason). Matching is on the choice button titles,
which are the same every run; the event number from the wiki list is in each reason.
"""
import re

RED_HP = 0.30          # "darah merah"
VAMPIRE_MIN_HP = 0.30
TURTLE_MIN_BOOKS = 5
CATHEDRAL_RICH = 500   # coins to buy "Receive protection" (300) and keep a buffer
BAHAMUT_MIN_HP = 100_000


def _t(c):
    return (c.get("title") or "").lower()


def _find(usable, pattern):
    """First usable choice whose TITLE matches pattern."""
    return next((c for c in usable if re.search(pattern, _t(c))), None)


def _leave(usable):
    return _find(usable, r"^(leave|turn back|retreat|run|run away|escape|give up|stop|refuse|"
                         r"say goodbye|leave the village|stay uninvolved)")


def _count(state, pattern):
    """How many accepted choices at this node had a title matching pattern (counted from server replies)."""
    counts = state.event_counts.get(state.current, {})
    return sum(n for title, n in counts.items() if re.search(pattern, title))


def _take(state, choice, reason, key=None, full_auto=False):
    if full_auto:
        state.force_full_auto = True
    return choice, reason


def _discard_books(state):
    from gbf_tani.solomonis.rules import classify_book  # local import: rules imports this module
    return state.discard_books(classify_book)


OFFENSIVE_LABELS = {"damage umum", "normal attack", "skill"}   # not "charge attack"


def _offensive_books(state):
    """Guidebook effects that raise damage (amplify, ATK, bonus DMG, NA, skill…), C.A. books excluded."""
    from gbf_tani.solomonis.rules import classify_book
    return sum(b.num for b in state.owned.values() if classify_book(b, {})[1] in OFFENSIVE_LABELS)


def pick_event(choices, state):
    usable = [c for c in choices if not c.get("is_disabled")]
    if not usable:
        return None, "gak ada pilihan yang bisa dipilih"
    titles = " | ".join(_t(c) for c in usable)
    all_titles = " | ".join(_t(c) for c in choices)
    texts = " ".join(state.event_texts).lower()
    hp = state.party_hp_ratio()
    phase = state.phase()
    leave = _leave(usable)

    # --- answers the player set in the GUI (catalog.py) win over the rules below -------------
    from gbf_tani.solomonis.catalog import pick_override
    chosen = pick_override(usable, all_titles, texts, getattr(state, "event_answers", None), _find, _leave)
    if chosen is not None:
        choice, reason, flags = chosen
        state.force_full_auto = "full_auto" in flags
        state.force_attack = "attack" in flags
        return choice, reason

    # --- S14 Super Ultimate Bahamut -------------------------------------------------
    if "bahamut" in texts or re.search(r"extremity|rejection", titles):
        if re.search(r"extremity", titles):
            safe = not state.in_miasma_soon()
            pick = _find(usable, r"extremity") if safe else _find(usable, r"rejection")
            return pick, "S14 Bahamut: " + ("jauh dari miasma → 999 koin" if safe else "dekat miasma → Rejection")
        strong = state.party and all(m["max_hp"] >= BAHAMUT_MIN_HP for m in state.party)
        fight = next((c for c in usable if c.get("is_quest_check")), None)
        if strong and fight is not None:
            return _take(state, fight, "S14 Bahamut: HP semua ≥100k → lawan", full_auto=True)
        if leave is not None:
            return leave, "S14 Bahamut: party belum kuat (HP < 100k) → tinggal"

    # --- 3 Colosseum ---------------------------------------------------------------------
    if re.search(r"challenge the champion", titles):
        if phase == 2:
            return _find(usable, r"challenge the champion"), "3 Colosseum: fase 2 → lawan champion"
        return _find(usable, r"run away") or leave, "3 Colosseum: fase 1 → kabur"

    # --- 6 Campfire ---------------------------------------------------------------------
    if re.search(r"delicious meal", titles):
        return _find(usable, r"delicious meal"), "6 Api unggun: masak (revive + full heal)"

    # --- 8 Academy of Magic: buy both scrolls -------------------------------------------------
    if re.search(r"buy (a|the|second) scroll|buy second scroll", titles):
        pick = _find(usable, r"buy (a|the|second) scroll|buy second scroll")
        return pick, "8 Akademi: beli semua scroll (ally penuh → jadi buku)"

    # --- 11 Gap in the device → nearest chest ---------------------------------------------
    if re.search(r"enter the gap", titles):
        good, why = state.chest_jump_is_good()
        if good:
            return _find(usable, r"enter the gap"), f"11 Celah: {why} → masuk"
        return leave, f"11 Celah: {why} → tinggal"

    # --- 12 Mushroom ---------------------------------------------------------------------------
    if re.search(r"exterminate", titles):
        if state.has_dead() or (hp is not None and hp < RED_HP):
            talk = _find(usable, r"talk")
            if talk is not None:
                return talk, "12 Jamur: party sekarat → ajak ngobrol (full heal)"
        return _find(usable, r"exterminate"), "12 Jamur: basmi (Lvl 30)"

    # --- 14 Tome --------------------------------------------------------------------------------
    if re.search(r"open the tome|turn the page", titles):
        return _find(usable, r"turn the page|open the tome"), "14 Tome: buka terus sampai dapat buku"

    # --- 15 Dog / bird ------------------------------------------------------------------------------
    if re.search(r"play with the dog", titles):
        return _find(usable, r"play with the dog"), "15 Main sama anjing"

    # --- 16 Ruby Turtle ---------------------------------------------------------------------------
    if "ruby" in texts and re.search(r"^fight|\| fight", titles):
        dmg = _offensive_books(state)
        if dmg > 10 and state.unsealed_weapons >= 2:
            state.force_attack = True
            return _find(usable, r"^fight"), (f"16 Ruby Turtle: {dmg} buku damage + "
                                              f"{state.unsealed_weapons} senjata kebuka → ATTACK")
        ready = len(state.owned) >= TURTLE_MIN_BOOKS or state.unsealed > 0
        if ready:
            return _take(state, _find(usable, r"^fight"), "16 Ruby Turtle: buku ≥5 / udah buka senjata → full auto",
                         full_auto=True)
        return leave, "16 Ruby Turtle: buku < 5 dan belum buka apa-apa → tinggal"

    # --- 17 Michanikos bison ----------------------------------------------------------------------
    if "bison" in texts or ("michanikos" in texts and re.search(r"^run|\| run", titles)):
        if phase == 2 and _find(usable, r"^fight") is not None:
            return _take(state, _find(usable, r"^fight"), "17 Bison: fase 2 → full auto", full_auto=True)
        return _find(usable, r"^run") or leave, "17 Bison: fase 1 → kabur"

    # --- 18 Ancient ruins / 24 forest weapon / 26 graveyard / 25 coffin / 27 vault --------------
    if re.search(r"enter the ruins|go deeper", titles):
        return _find(usable, r"go deeper|enter the ruins"), "18 Reruntuhan: maju terus sampai senjata kebuka"
    if re.search(r"pull out the weapon|try again", titles):
        return _find(usable, r"try again|pull out the weapon"), "24 Senjata hutan: tarik terus (buka 2 senjata)"
    if re.search(r"reach for", titles):
        pick = _find(usable, r"reach for (the first|a different) weapon")
        taken = _count(state, r"^reach for")
        if pick is not None and taken < 2:
            return pick, f"26 Kuburan senjata: ambil ({taken + 1}/2)"
        return leave, "26 Kuburan senjata: udah 2x"
    if re.search(r"open the coffin", titles):
        return _find(usable, r"open the coffin"), "25 Peti mati: buka"
    if re.search(r"explore the depths", titles):
        return _find(usable, r"explore the depths"), "27 Gudang harta: masuk dalam"

    # --- S10 Volcano forge (two random options; preference order) ---------------------------
    forge = [(r"create something", "unseal 2 summon"), (r"forge something", "unseal 2 senjata"),
             (r"approach the edge", "ganti 2 buku"), (r"mine some piemontite", "600 koin")]
    if any(re.search(p, titles) for p, _ in forge):
        for p, what in forge:
            pick = _find(usable, p)
            if pick is not None:
                return pick, f"S10 Bengkel: {what}"

    # --- 2 Mine (keep mining once) / 38 Ruborite ------------------------------------------------
    if re.search(r"keep mining", titles):
        if _count(state, r"^keep mining") < 1:
            return _find(usable, r"keep mining"), "2 Tambang: lanjut 1x"
        return _find(usable, r"^stop") or leave, "2 Tambang: udah lanjut 1x → stop"
    if re.search(r"do some mining", titles):
        return _find(usable, r"do some mining"), "38 Ruborite: gali"
    if re.search(r"^mine\b|\| mine\b", titles):
        return _find(usable, r"^mine\b"), "2 Tambang: gali"

    # --- 20 Mana spring --------------------------------------------------------------------------
    if re.search(r"\brest\b", titles):
        if state.has_dead() or (hp is not None and hp < 0.7):
            return _find(usable, r"\brest\b"), "20 Mata air: istirahat (ada yang mati / HP < 70%)"
        if _find(usable, r"absorb") is not None:
            return _find(usable, r"absorb"), "20 Mata air: HP aman → buku Regen"

    # --- 21 Apothecary: drink everything -----------------------------------------------------------
    if re.search(r"drink", titles):
        return _find(usable, r"drink"), "21 Apothecary: minum semua"

    # --- 22 Crystal cave ----------------------------------------------------------------------------
    if re.search(r"everyone's blood", titles):
        return _find(usable, r"everyone's blood"), "22 Gua kristal: darah semua (2 buku)"

    # --- 28 Vampire --------------------------------------------------------------------------------
    if re.search(r"summon an ally", titles):
        if hp is None or hp > VAMPIRE_MIN_HP:
            return _find(usable, r"summon an ally"), "28 Vampir: ambil ally"
        return leave, f"28 Vampir: HP {hp:.0%} ≤ 30% → tinggal"

    # --- 29 Lab --------------------------------------------------------------------------------------
    if re.search(r"experimental medicine|completed medicine", titles):
        return _find(usable, r"^escape|^run") or leave, "29 Lab: kabur"

    # --- 30 Bandit -----------------------------------------------------------------------------------
    if re.search(r"^obey|\| obey", titles):
        return _find(usable, r"^fight"), "30 Bandit: lawan (200 koin)"

    # --- 31 Light / 32 Pen ---------------------------------------------------------------------------
    if re.search(r"hold the book to the light", titles):
        return _find(usable, r"hold the book"), "31 Cahaya: copy buku (layar pilih buku: belum dipetakan)"
    if re.search(r"take the pen", titles):
        return _find(usable, r"take the pen"), "32 Pena: ambil"

    # --- 33 Dubious concoction / 34 Soldier ----------------------------------------------------------
    if re.search(r"fight the man", titles):
        return _find(usable, r"fight the man"), "33 Dubious: lawan"
    if re.search(r"use the concoction|tear away", all_titles):
        use = _find(usable, r"use the concoction")
        return (use, "34 Prajurit: pakai concoction") if use is not None else (leave, "34 Prajurit: gak punya item → tinggal")

    # --- 35 Helpful Michanikos / 13 Altar ---------------------------------------------------------
    if re.search(r"hold out the guidebook", titles):
        return _find(usable, r"hold out"), "35 Michanikos: ambil buku"
    if re.search(r"reach out for the altar", titles):
        return _find(usable, r"reach out"), "13 Altar: pilih buku Rare"

    # --- 39 Blacksmith -----------------------------------------------------------------------------------
    if re.search(r"give him", all_titles):
        ore = _find(usable, r"give him ruborite")
        if ore is not None:
            return ore, "39 Pandai besi: kasih ruborite (2 senjata)"
        if state.coins < 300 and _find(usable, r"give him your coins") is not None:
            return _find(usable, r"give him your coins"), "39 Pandai besi: koin < 300 → kasih semua koin"
        return leave, "39 Pandai besi: koin ≥ 300 → simpan koinnya"

    # --- 40 White rabbit -------------------------------------------------------------------------------
    if re.search(r"save the rabbit", titles):
        if phase == 2:
            return _find(usable, r"save the rabbit"), "40 Kelinci: fase 2 → selamatkan (Leo Noir Lvl 100)"
        return _find(usable, r"stay uninvolved") or leave, "40 Kelinci: fase 1 → diam aja"
    if re.search(r"accept its thanks", titles):
        return _find(usable, r"accept"), "40 Kelinci: terima"

    # --- 41 Blood seller / 42 Prison key goblin / 43 Woman ----------------------------------------------
    if re.search(r"buy the item", titles):
        return _find(usable, r"buy the item"), "41 Penjual darah: beli"
    if re.search(r"buy the key", all_titles):
        return _find(usable, r"^fight") or leave, "42 Goblin kunci: lawan"
    if re.search(r"fight the monster", titles):
        return _find(usable, r"fight the monster"), "43 Wanita dikejar: lawan"

    # --- Specials ----------------------------------------------------------------------------------------
    if re.search(r"show your strength", titles):
        return _find(usable, r"show your strength"), "S1 Researcher: lawan Rock Winger"
    if re.search(r"receive wisdom", titles):
        return _find(usable, r"receive wisdom"), "S2 Floating Castle: buku unik"
    if re.search(r"hot spring", titles):
        return _find(usable, r"hot spring"), "S3 Hot spring"
    if re.search(r"close your eyes", titles):
        return _find(usable, r"close your eyes"), "S5 Padang bunga"
    if re.search(r"receive protection|^pray|\| pray", titles + " | " + all_titles):
        protect = _find(usable, r"receive protection")
        if protect is not None and state.coins >= CATHEDRAL_RICH:
            return protect, "S6 Katedral: koin banyak → perlindungan"
        if len(_discard_books(state)) >= 2 and _find(usable, r"^pray") is not None:
            return _find(usable, r"^pray"), "S6 Katedral: ada 2 buku buat dibuang → pray"
        return _find(usable, r"say goodbye") or leave, "S6 Katedral: gak perlu → pamit"
    if re.search(r"forge ahead|enter the cave|use an item", titles):
        pick = _find(usable, r"use an item") or _find(usable, r"forge ahead|enter the cave")
        return pick, "S12 Gua gunung: maju terus"
    if re.search(r"use the prison key|sneak past", titles):
        return _find(usable, r"use the prison key") or _find(usable, r"sneak past"), "S13 Penjara: kunci / nyelinap"

    # --- simple ones ---------------------------------------------------------------------------------------
    simple = [
        (r"have your fortune told", "1 Fortune teller"),
        (r"^fight", "4/19/… Event battle: lawan"),
        (r"^resist", "5 Reaper: lawan"),
        (r"receive training", "7 Old woman: lawan"),
        (r"touch the spring", "9 Mata air cursed"),
        (r"^refuse", "10 Goblin: tolak"),
        (r"touch the strange flower", None),   # handled by the caller (needs owned books)
        (r"punish the man", "36 Info seller: hajar"),
        (r"use the scroll", "37 Kuil: ally"),
        (r"collect ore", "38 Ruborite: ambil dari tanah"),
        (r"search near the entrance", "27 Gudang harta"),
    ]
    for pattern, reason in simple:
        pick = _find(usable, pattern)
        if pick is not None and reason:
            return pick, reason
    if len(usable) == 1:
        return usable[0], "cuma ada 1 pilihan"
    return None, "event belum dikenal"
