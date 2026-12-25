"""Saved Solomonis setups (GUI → bot). One JSON file per setup in data/solomonis/setups/.

A setup holds everything the player picks in the Solomonis tab:
    port, alarm, event_answers {key: index}, books {priority, keep, discard: [status_id]},
    ally_priority [char id], never_front [char id], weapon_order [slot], summon_order [slot]
to_bot_settings() turns it into the settings dict SolomonisBot reads.
"""
import json
import os
import re
import time

SETUP_DIR = os.path.join("data", "solomonis", "setups")
LAST_FILE = os.path.join(SETUP_DIR, "_last.txt")
DEFAULT_NAME = "Default"


def default_setup():
    return {"port": 9222, "alarm": False, "attack_reload": True, "evoker": "", "event_answers": {},
            "books": {"priority": [], "keep": [], "discard": []},
            "ally_priority": [], "never_front": [], "weapon_order": [], "summon_order": [],
            "lineup": {"1": ["", "", "", "", ""], "2": ["", "", "", "", ""]},   # formation per phase
            "evoker_swap": {"enabled": True, "replace": "auto"},   # evoker book → evoker into main
            "alternates": {},       # alternative ally id -> the ally they stand in for
            "alternate_phases": {},  # alternative ally id -> ["1", "2"] / ["2"] (missing = both phases)
            "grid": {}}   # last party scan: {"party": name, "weapons": {slot: name}, "summons": {...}, "allies": [...]}


def _path(name):
    safe = re.sub(r"[^\w\- ]", "_", name).strip() or DEFAULT_NAME
    return os.path.join(SETUP_DIR, safe + ".json")


def list_setups():
    try:
        names = sorted(f[:-5] for f in os.listdir(SETUP_DIR) if f.endswith(".json"))
    except OSError:
        names = []
    return names or [DEFAULT_NAME]


def load_setup(name):
    data = default_setup()
    try:
        with open(_path(name), encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return data
    for key, value in saved.items():
        if key == "books" and isinstance(value, dict):
            data["books"].update({k: list(v) for k, v in value.items() if isinstance(v, list)})
        elif key in data:
            data[key] = value
    return data


def save_setup(name, data):
    os.makedirs(SETUP_DIR, exist_ok=True)
    with open(_path(name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    with open(LAST_FILE, "w", encoding="utf-8") as f:
        f.write(name)
    return _path(name)


def delete_setup(name):
    try:
        os.remove(_path(name))
    except OSError:
        pass


def last_setup():
    try:
        with open(LAST_FILE, encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        return list_setups()[0]
    return name if name in list_setups() else list_setups()[0]


def setup_path(name):
    return _path(name)


SCAN_FILE = os.path.join("data", "solomonis", "party_scan.json")


def scan_from_deck(deck, evoker=None):
    """Party / weapon grid / summons from one party-deck response ("deck" dict). None if it isn't the
    evoker's party (another evoker = another element) or has no weapons."""
    pc = deck.get("pc") or {}
    if not pc.get("weapons"):
        return None
    npc_ids = {str(((n or {}).get("master") or {}).get("id")) for n in (deck.get("npc") or {}).values()}
    if evoker and str(evoker) not in npc_ids:
        return None

    def names(group, field="name"):
        out = {}
        for slot, item in (group or {}).items():
            master = (item or {}).get("master") or {}
            if master.get("name"):
                out[str(slot)] = str(master.get(field) or "")
        return out

    def locked(group, shift=0):
        return {str(int(slot) + shift): bool((item or {}).get("is_position_locked"))
                for slot, item in (group or {}).items() if item}

    summons, summon_ids = names(pc.get("summons")), names(pc.get("summons"), "id")
    for slot, name in names(pc.get("sub_summons")).items():
        summons[str(5 + int(slot))] = name
    for slot, sid in names(pc.get("sub_summons"), "id").items():
        summon_ids[str(5 + int(slot))] = sid
    summon_locked = locked(pc.get("summons"))
    summon_locked.update(locked(pc.get("sub_summons"), 5))
    allies = [[str(m["id"]), m["name"]] for m in
              (((npc or {}).get("master") or {}) for npc in (deck.get("npc") or {}).values())
              if m.get("id") and m.get("name")]
    evoker_id = next((str(((n or {}).get("master") or {}).get("id")) for n in (deck.get("npc") or {}).values()
                      if (n or {}).get("is_fix_evoker_npc")), None)
    return {"party": deck.get("name") or "", "weapons": names(pc.get("weapons")),
            "weapon_ids": names(pc.get("weapons"), "id"), "weapon_locked": locked(pc.get("weapons")),
            "summons": summons, "summon_ids": summon_ids, "summon_locked": summon_locked,
            "allies": allies, "evoker": evoker_id}


def find_deck(response):
    """The party deck inside any party-screen response (expedition party or the normal Party page)."""
    if not isinstance(response, dict):
        return None
    deck = response.get("deck")
    if isinstance(deck, dict) and (deck.get("pc") or {}).get("weapons"):
        return deck
    if (response.get("pc") or {}).get("weapons"):
        return response
    return None


def save_scan(scan):
    """Kept per evoker in data/solomonis/party_scan.json (written by the bot, read by the GUI)."""
    data = {}
    try:
        with open(SCAN_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    keys = [scan.get("evoker")] if scan.get("evoker") else [cid for cid, _n in scan.get("allies", [])]
    for key in keys:
        data[str(key)] = dict(scan, saved=time.strftime("%Y-%m-%d %H:%M"))
    os.makedirs(os.path.dirname(SCAN_FILE), exist_ok=True)
    with open(SCAN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def clear_scan(evoker):
    """Forget the saved party of this evoker (the GUI's Clear button)."""
    try:
        with open(SCAN_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    if data.pop(str(evoker), None) is not None:
        with open(SCAN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)


def load_scan(evoker):
    try:
        with open(SCAN_FILE, encoding="utf-8") as f:
            return json.load(f).get(str(evoker))
    except (OSError, ValueError):
        return None


def latest_party_scan(root=os.path.join("debug", "netlog"), evoker=None, use_netlog=True):
    """The evoker's party: from party_scan.json (saved by the bot during a run), else from the newest
    recorded party-deck response in debug/netlog. Nothing is requested from the game."""
    import glob
    saved = load_scan(evoker) if evoker else None
    if saved:
        return saved
    if not use_netlog:
        return None
    files = sorted(glob.glob(os.path.join(root, "*", "*_party_deck_*.json")), key=os.path.getmtime, reverse=True)
    for path in files:
        try:
            with open(path, encoding="utf-8") as f:
                deck = (json.load(f).get("response") or {}).get("deck") or {}
        except (OSError, ValueError, AttributeError):
            continue
        scan = scan_from_deck(deck, evoker)
        if scan is not None:
            return scan
    return None


def to_bot_settings(data, name_of=lambda char_id: None):
    """Setup dict → SolomonisBot settings. name_of(char id) → character name (for the evoker swap rule)."""
    names = lambda ids: [n for n in (name_of(str(i)) for i in ids) if n]
    return {
        "event_answers": {str(k): int(v) for k, v in (data.get("event_answers") or {}).items() if int(v) > 0},
        "books": data.get("books") or {},
        "ally_priority": [str(x) for x in data.get("ally_priority") or []],
        "ally_priority_names": names(data.get("ally_priority") or []),
        "never_front": names(data.get("never_front") or []),
        "weapon_order": [int(x) for x in data.get("weapon_order") or []],
        "summon_order": [int(x) for x in data.get("summon_order") or []],
        "evoker": str(data.get("evoker") or ""),
        "attack_reload": bool(data.get("attack_reload", True)),
        "alternates": {str(k): str(v) for k, v in (data.get("alternates") or {}).items() if v},
        "alternate_phases": {str(k): [str(p) for p in v] for k, v in (data.get("alternate_phases") or {}).items()},
        "evoker_swap": dict(data.get("evoker_swap") or {"enabled": True, "replace": "auto"}),
        "lineups": {str(k): [str(c or "") for c in v] for k, v in (data.get("lineup") or {}).items()},
    }
