"""Event answers the player can change in the GUI (Solomonis tab → Events).

Each entry: key (gbf.wiki number where known, S = special), label, `detect` (regex on the choice titles +
story text), what Auto does (Faldi's rules in events.py / rules.py), and the answers the player can pick.
An answer is (label, title regex of the choice, flags); "LEAVE" = the event's leave / run / refuse button,
"QUEST" = the choice that starts a battle. Flags: "full_auto" → the coming battle runs full auto;
"attack" → the coming battle just presses ATTACK.
Entries are checked top to bottom, so the ones with a very general `detect` are at the end.
"""
import re

AUTO = "Auto"

EVENT_CATALOG = [
    # --- specials (S-number = Faldi's list; rewards from gbf.wiki, Dec 2026) -------------------------
    ("S1", "Researcher · learn where the real Floating Castle portal is", r"show your strength|offer payment",
     "Fight the Rock Winger (Lv 30, easy) — free, shows the real portal",
     [("Show your strength — fight Rock Winger Lv 30, shows the portal", r"show your strength", ("attack",)),
      ("Offer payment — 100 coins, shows the portal", r"offer payment|^pay", ()), ("Leave", "LEAVE", ())]),
    ("S2", "Floating Castle · pick 1 of 3 Unique guidebooks", r"receive wisdom",
     "Receive wisdom",
     [("Receive wisdom — choose 1 of 3 Unique guidebooks", r"receive wisdom", ()), ("Leave", "LEAVE", ())]),
    ("S3", "Hot spring (Volcano) · full heal + books", r"hot spring",
     "Enjoy the hot spring",
     [("Enjoy the hot spring — full HP, cooldowns end, change 2 books or gain 1", r"hot spring", ()),
      ("Leave", "LEAVE", ())]),
    ("S4", "Cult founder · Lv 150 boss", r"fight the cult founder",
     "Phase 2: fight (after the Cultists) · Phase 1: leave for now",
     [("Fight the cult founder — Lv 150, Unique book (lowers foe stats on battle spaces)",
       r"fight the cult founder", ("full_auto",)), ("Leave — can come back later", "LEAVE", ())]),
    ("S5", "Flower clearing (Lake) · full heal + Unique book", r"close your eyes",
     "Close your eyes",
     [("Close your eyes — full HP, cooldowns end, 1 book + Unique book", r"close your eyes", ()),
      ("Leave", "LEAVE", ())]),
    ("S6", "Cathedral (Lake) · swap books / protection", r"receive protection|^pray|\| pray",
     "Protection if 500+ coins · pray if 2+ books to discard · else say goodbye",
     [("Receive protection — 300 coins, Unique book (2 turns: no DMG / no debuffs)", r"receive protection", ()),
      ("Pray — 150 coins, replace 2 books", r"^pray", ()), ("Say goodbye — can come back", r"say goodbye", ())]),
    ("S7", "Burned settlement (Forest) · Lv 100 fight", r"leave the village|fight the monster.*village",
     "Phase 2: fight · Phase 1: leave for now",
     [("Fight the monster — Lv 100, 300 coins, opens a shop", r"^fight the monster", ("full_auto",)),
      ("Leave the village — can come back", r"leave the village", ())]),
    ("S8", "Lustrous Fortress (Lake) · Lv 120 gatekeeper", r"challenge the gatekeeper",
     "Phase 2: fight · Phase 1: retreat for now",
     [("Challenge the gatekeeper — Lv 120, strong book + ally/item", r"challenge the gatekeeper", ("full_auto",)),
      ("Retreat — can come back", r"retreat", ())]),
    ("S9", "Divine vessel trials (Forest) · 3 fights", r"undertake the (first|next) trial|give up on the trials",
     "Phase 2: do the trials · Phase 1: retreat for now",
     [("Undertake the trials — Lv 95 ×3 → Lv 100 → Lv 150, special + Unique book",
       r"undertake the (first|next) trial", ("full_auto",)),
      ("Give up / retreat", r"give up on the trials|retreat", ())]),
    ("S10", "Volcano lip · 2 random offers", r"create something|forge something|approach the edge|mine some piemontite",
     "Create (2 summons) > Forge (2 weapons) > Edge (change books) > Mine (coins)",
     [("Create — −20% HP, unseal 2 summons, curse (−20% max HP)", r"create something", ()),
      ("Forge — −20% HP, unseal 2 weapons, curse (−20% max HP)", r"forge something", ()),
      ("Approach the edge — replace 2 books", r"approach the edge", ()),
      ("Mine piemontite — 3 turns, 600 coins", r"mine some piemontite", ())]),
    ("S11", "Clockseal Tower (Lake) · climb, 4 fights", r"climb the tower",
     "Phase 2: climb (Lv 90 → 95 → 100 → 150) · Phase 1: leave",
     [("Climb the tower — fights Lv 90/95/100/150", r"climb the tower|^fight", ("full_auto",)),
      ("Leave / turn back — can come back", r"^leave|turn back", ())]),
    ("S12", "Cave through the mountain (Forest) · checkpoints", r"forge ahead|enter the cave|use an item",
     "Use the pungent blood if you have it, else go in · keep going forward",
     [("Go forward — random book / coins / heal / scroll, risk of fights", r"forge ahead|enter the cave", ()),
      ("Use an item (pungent blood) — 40 coins, safer checkpoints", r"use an item", ()),
      ("Turn back", r"turn back", ())]),
    ("S13", "Prison (Volcano) · free the prisoners", r"use the prison key|sneak past",
     "Prison key if you have it, else sneak past",
     [("Use the prison key — pass safely, treasure (Unique book or summon)", r"use the prison key", ()),
      ("Sneak past — 20% pass, 80% fight Lv 100 warden", r"sneak past", ()), ("Leave", "LEAVE", ())]),
    ("S14", "Transcendence · Super Ultimate Bahamut", r"bahamut|extremity|rejection",
     "Fight if every member has 100k+ max HP · Extremity (999 coins) only far from miasma",
     [("Fight (full auto)", "QUEST", ("full_auto",)),
      ("Extremity — 999 coins, every ally's HP drops to 1", r"extremity", ()),
      ("Rejection — nothing happens", r"rejection", ()), ("Leave", "LEAVE", ())]),
    # --- normal events ------------------------------------------------------------------------------
    ("1", "Fortune teller · draw a card", r"have your fortune told",
     "Have your fortune told",
     [("Have your fortune told — 100 coins / book / cursed book / heal 30% / −20% HP / unseal",
       r"have your fortune told", ()), ("Leave", "LEAVE", ())]),
    ("2", "Mine · coins, each round riskier", r"keep mining|^mine\b|\| mine\b",
     "Mine, keep mining once, then stop",
     [("Always keep mining — 90% +30 · 75% +60 · 40% +150 · 20% +400 (else lose coins)", r"keep mining|^mine\b", ()),
      ("Mine once, then stop — 90% +30 coins", r"^stop|^mine\b", ()), ("Leave", "LEAVE", ())]),
    ("3", "Colosseum · Lv 95 fight, then the champion", r"challenge the champion",
     "Phase 1: run away · Phase 2: challenge the champion",
     [("Challenge the champion — Lv 100, 300 coins", r"challenge the champion", ("full_auto",)),
      ("Run away — no reward", r"run away", ())]),
    ("4", "Harrowing Gate · Lv 50 / 95 fight", r"\bgate\b",
     "Fight (full auto)",
     [("Fight — Lv 50 (phase 2: Lv 95), pick an ally", r"^fight", ("full_auto",)), ("Leave", "LEAVE", ())]),
    ("19", "Lake monster (Lakelord) · Lv 50 / 95 fight", r"lakelord|beneath the lake",
     "Fight (full auto)",
     [("Fight — Lv 50 (phase 2: Lv 95), book on win", r"^fight", ("full_auto",)),
      ("Turn back — no reward", r"turn back", ())]),
    ("5", "Reaper · contract or fight", r"^resist|\| resist|form the contract",
     "Resist (fight)",
     [("Resist — fight Lv 50 (phase 2: Lv 95), random book", r"^resist", ()),
      ("Form the contract — 1 ally KO'd, Rare book (auto-revive once)", r"form the contract", ()),
      ("Leave", "LEAVE", ())]),
    ("6", "Camp at night · heal", r"delicious meal",
     "Delicious meal",
     [("Delicious meal — revive + full heal, 50% monsters attack", r"delicious meal", ()),
      ("Eat rations and sleep — heal 20%", r"rations", ()), ("Keep exploring — nothing", "LEAVE", ())]),
    ("7", "Old woman · training fight", r"receive training",
     "Receive training (fight)",
     [("Receive training — fight Lv 50 (phase 2: Lv 95), Unique ruler-area book", r"receive training",
       ("full_auto",)), ("Leave", "LEAVE", ())]),
    ("8", "Academy of Magic · buy scrolls", r"buy (a|the|second) scroll",
     "Buy every scroll (ally scroll becomes a book when the party is full)",
     [("Buy the scrolls — 100 coins: unseal a weapon · 150 coins: new ally", r"buy (a|the|second) scroll", ()),
      ("Leave", "LEAVE", ())]),
    ("9", "Cleansing spring · needs a cursed book", r"touch the spring",
     "Touch the spring",
     [("Touch the spring — erase 1 book of your choice", r"touch the spring", ()), ("Leave", "LEAVE", ())]),
    ("10", "Goblin · reroll a book", r"^refuse|\| refuse|offer the guidebook",
     "Refuse",
     [("Refuse — nothing", r"^refuse", ()), ("Offer the guidebook — a random book is changed", r"offer the guidebook", ())]),
    ("11", "Gap in space · teleport to the nearest chest", r"enter the gap",
     "Enter if the nearest chest is safe from miasma and on the way, else leave",
     [("Enter the gap — move to the nearest chest", r"enter the gap", ()), ("Leave", "LEAVE", ())]),
    ("12", "Mushroom monster", r"exterminate",
     "Talk (full heal) if someone is dead / HP < 30%, else exterminate",
     [("Exterminate — easy fight, book on win", r"exterminate", ()),
      ("Talk to it — revive + full heal, cursed book", r"talk", ())]),
    ("13", "Sinister altar · Rare book", r"reach out for the altar",
     "Reach out (pick 1 of 3 Rare books)",
     [("Reach out — choose 1 of 3 Rare books (C.A. seal / slow start / miss chance)", r"reach out", ()),
      ("Leave", "LEAVE", ())]),
    ("14", "Tome in a library · Unique book", r"open the tome|turn the page",
     "Keep opening",
     [("Keep opening — random Unique book", r"turn the page|open the tome", ()), ("Leave", "LEAVE", ())]),
    ("15", "Dog and bird · Rare book", r"play with the dog|play with the bird",
     "Play with the dog",
     [("Play with the dog — Rare book (3-hit DMG every 3 skills)", r"play with the dog", ()),
      ("Play with the bird — Rare book (end-of-turn DMG, Blind)", r"play with the bird", ())]),
    ("16", "Ruby Turtles · Lv 50 ×3, must die together", r"ruby",
     "ATTACK if 10+ damage books and 2+ weapons unsealed · full auto if 5+ books or anything unsealed · else leave",
     [("Fight (full auto) — big gem haul", r"^fight", ("full_auto",)), ("Fight (ATTACK only)", r"^fight", ("attack",)),
      ("Leave", "LEAVE", ())]),
    ("17", "Michanikos chased by a bison", r"bison",
     "Phase 2: fight (full auto) · Phase 1: run",
     [("Fight — Lv 100 Brutal Bison, super-sale ticket", r"^fight", ("full_auto",)), ("Run — nothing", r"^run", ())]),
    ("18", "Ancient ruins · traps", r"enter the ruins|go deeper|explore deeper",
     "Keep going deeper — unseal a weapon, 30–50% lose HP",
     [("Go deeper — unseal a weapon, 30–50% lose HP", r"go deeper|explore deeper|enter the ruins", ()),
      ("Give up", r"give up", ())]),
    ("20", "Mana spring", r"\brest\b|absorb the mana",
     "Rest if someone is dead / HP < 70%, else absorb (Regen book)",
     [("Rest — revive + full heal", r"\brest\b", ()), ("Absorb the mana — Regeneration 1000 HP book", r"absorb", ())]),
    ("21", "Apothecary · medicines", r"drink",
     "Drink every medicine — 80% / 70% / 50% a random book, else a side effect",
     [("Drink — 80% / 70% / 50% a random book, else a side effect", r"drink", ()), ("Leave", "LEAVE", ())]),
    ("22", "Crystal in a cave · blood offering", r"everyone's blood|one person's blood",
     "Everyone's blood (2 books)",
     [("Everyone's blood — −30% HP all, 2 random books", r"everyone's blood", ()),
      ("One person's blood — 1 ally HP→1, a book of your choice", r"one person's blood", ()),
      ("Leave", "LEAVE", ())]),
    ("23", "Strange flower · change a book", r"strange flower",
     "Touch it when a bad / discard-list book can be changed, else leave",
     [("Touch the flower — change 1 book of your choice", r"touch", ()), ("Leave", "LEAVE", ())]),
    ("24", "Weapon in the forest · pull it out", r"pull out the weapon|try again",
     "Pull it out",
     [("Pull it out — −10/20% HP, 30% → 75% → 100% unseal 2 weapons", r"try again|pull out the weapon", ()),
      ("Leave", "LEAVE", ())]),
    ("25", "Stone coffin", r"open the coffin",
     "Open the coffin",
     [("Open the coffin — unseal a weapon, 50% cursed book", r"open the coffin", ()), ("Turn back", "LEAVE", ())]),
    ("26", "Graveyard of weapons", r"reach for",
     "Take a weapon twice, then leave — each: unseal a weapon + cursed book",
     [("Reach for a weapon — unseal a weapon + cursed book (twice max)", r"reach for", ()), ("Leave", "LEAVE", ())]),
    ("27", "Treasure vault", r"explore the depths|search near the entrance",
     "Explore the depths",
     [("Explore the depths — −30% HP, unseal a weapon + 100 coins", r"explore the depths", ()),
      ("Search near the entrance — 100 coins", r"search near the entrance", ()), ("Leave", "LEAVE", ())]),
    ("28", "Vampire · summon an ally", r"summon an ally",
     "Summon an ally unless party HP is 30% or less",
     [("Summon an ally — −30% HP all, pick an ally", r"summon an ally", ()), ("Leave", "LEAVE", ())]),
    ("29", "Researcher's laboratory", r"experimental medicine|completed medicine",
     "Escape",
     [("Escape / run — nothing", r"^escape|^run", ()),
      ("Experimental medicine — a random book is changed", r"experimental medicine", ()),
      ("Completed medicine — 150 coins, change a book", r"completed medicine", ())]),
    ("30", "Bandit steals your coins", r"^obey|\| obey",
     "Fight (200 coins)",
     [("Fight — Lv 30 (phase 2: Lv 90), 200 coins", r"^fight", ()), ("Obey — lose all coins", r"^obey", ())]),
    ("31", "Light through the canopy · copy a book", r"hold the book to the light",
     "Copy a book (copy screen not mapped yet)",
     [("Hold the book to the light — −20% HP, copy a book", r"hold the book", ()), ("Leave", "LEAVE", ())]),
    ("32", "Pen on a desk · curse that turns good", r"take the pen",
     "Take the pen",
     [("Take the pen — curse for 3 battles, then a buff", r"take the pen", ()), ("Leave", "LEAVE", ())]),
    ("33", "Dubious concoction (strange plants)", r"fight the man|pay the man",
     "Fight the man",
     [("Fight the man — Lv 30 (phase 2: Lv 90), book + concoction", r"fight the man", ()),
      ("Pay the man — 200 coins, concoction", r"pay the man", ()), ("Leave", "LEAVE", ())]),
    ("34", "Soldier in a parasitic plant", r"use the concoction|tear away",
     "Use the concoction if you have it, else leave",
     [("Use the concoction — book + Rare book (debuff on attack)", r"use the concoction", ()),
      ("Tear away the vines — cursed book + book + Rare book", r"tear away", ()), ("Leave", "LEAVE", ())]),
    ("35", "Helpful Michanikos · free book", r"hold out the guidebook",
     "Hold out the guidebook",
     [("Hold out the guidebook — a book (2nd visit: pick 1 of 3 Rare/Unique)", r"hold out", ()),
      ("Leave", "LEAVE", ())]),
    ("36", "Information seller", r"punish the man",
     "Punish the man (fight)",
     [("Punish the man — fight Lv 30 (phase 2: Lv 90), leads to the temple (ally)", r"punish the man", ()),
      ("Pay — 100 coins", r"^pay", ()), ("Leave", "LEAVE", ())]),
    ("37", "Hallowed temple · ally", r"use the scroll",
     "Use the scroll (ally)",
     [("Use the scroll — pick an ally", r"use the scroll", ()), ("Leave", "LEAVE", ())]),
    ("38", "Ruborite cavern", r"do some mining|collect ore",
     "Do some mining",
     [("Do some mining — −25% HP, 250 coins + ruborite (blacksmith: 2 weapons)", r"do some mining", ()),
      ("Collect ore from the ground — 100 coins", r"collect ore", ()), ("Leave", "LEAVE", ())]),
    ("39", "Blacksmith · unseal weapons", r"give him",
     "Ruborite if you have it · all coins if under 300 · else leave",
     [("Give ruborite — unseal 2 weapons", r"give him ruborite", ()),
      ("Give all your coins — unseal a weapon", r"give him your coins", ()), ("Leave", "LEAVE", ())]),
    ("40", "White rabbit · Lv 100 fight", r"save the rabbit",
     "Phase 2: save the rabbit · Phase 1: stay uninvolved",
     [("Save the rabbit — Lv 100 Leo Noir, then Rare book (more rare books)", r"save the rabbit",
       ("full_auto",)), ("Stay uninvolved — nothing", r"stay uninvolved", ())]),
    ("41", "Pungent blood seller", r"buy the item",
     "Buy the item",
     [("Buy the item — 100 coins, pungent blood (for the mountain cave)", r"buy the item", ()),
      ("Leave", "LEAVE", ())]),
    ("42", "Goblin with a prison key", r"buy the key",
     "Fight",
     [("Fight — Lv 50 (phase 2: Lv 95), prison key", r"^fight", ()),
      ("Buy the key — 200 coins, prison key", r"buy the key", ())]),
    ("43", "Woman chased by a monster", r"fight the monster",
     "Fight the monster",
     [("Fight the monster — Lv 30 (phase 2: Lv 90), a book", r"fight the monster", ()), ("Leave", "LEAVE", ())]),
]

CATALOG_KEYS = [key for key, *_ in EVENT_CATALOG]
AUTO_INFO = {key: info for key, _label, _detect, info, _answers in EVENT_CATALOG}


def _answers(key):
    for k, _label, _detect, _info, answers in EVENT_CATALOG:
        if k == key:
            return answers
    return []


def answer_labels(key):
    """[AUTO, answer 1, answer 2, ...] — index = the number saved in the setup."""
    return [AUTO] + [a[0] for a in _answers(key)]


def pick_override(usable, all_titles, texts, answers, find, leave):
    """Return (choice, reason, flags) when the player set an answer for this event, else None.

    usable: choices that can be pressed. answers: {key: answer index (1-based, 0 = auto)}.
    find(usable, pattern) and leave(usable) come from events.py so matching stays identical.
    """
    if not answers:
        return None
    haystack = f"{all_titles} | {texts}"
    for key, label, detect, _info, options in EVENT_CATALOG:
        if not re.search(detect, haystack):
            continue
        index = int(answers.get(key) or 0)
        if index <= 0 or index > len(options):
            return None            # this event is on Auto
        name, pattern, flags = options[index - 1]
        if pattern == "LEAVE":
            pick = leave(usable)
        elif pattern == "QUEST":
            pick = next((c for c in usable if c.get("is_quest_check")), None)
        else:
            pick = find(usable, pattern)
        if pick is not None:
            return pick, f"{key} {label}: {name} (setup)", flags
        return None                # the answer isn't on screen this time → Auto rules decide
    return None


def auto_text(key):
    """What Auto does, with the reward when Auto is simply one of the answers (e.g. "Receive wisdom —
    choose 1 of 3 Unique guidebooks")."""
    info = AUTO_INFO.get(key, "")
    for label in answer_labels(key)[1:]:
        if info and label.lower().startswith(info.lower().split(" (")[0]):
            return label
    return info
