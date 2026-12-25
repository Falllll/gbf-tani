# gbf_tani/gui/model.py
"""
Logika GUI tanpa tampilan (bisa dites tanpa layar):
  - folder aplikasi, daftar raid dari data.json
  - config.json ⇄ FormState (isi form GUI) + validasi + tulis ulang dengan format rapi
  - RunTracker: baca baris log bot → jumlah run & status per akun
"""
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field

ASSIST_URL = "https://game.granbluefantasy.jp/#quest/assist"
FATE_URL = "https://game.granbluefantasy.jp/#quest/fate"
MAX_ACCOUNTS = 8
AUTO_THRESHOLD = 0.5                     # bawaan batas cocok tombol Auto
AUTO_RANGE = (0.2, 0.9)
HP_PRIORITIES = (("any", "Any"), ("most", "Most HP"), ("least", "Least HP"))  # nilai config → label tombol

# Key yang diatur form, urut seperti config.example.json (dipisah baris kosong per grup)
KEY_GROUPS = (
    ("mode", "raid_id", "skyscope"),
    ("full_auto", "fast_refresh", "revive_finder", "hp_priority", "auto_threshold"),
    ("accounts", "background", "bookmark_url"),
    ("timer", "timer_seconds", "humanizer"),
)
FORM_KEYS = {key for group in KEY_GROUPS for key in group}
OBSOLETE_KEYS = {"finder"}  # sudah tidak dipakai → dibuang saat simpan


def app_dir():
    """Folder config.json, data.json, assets/ (di samping .exe kalau versi bundle)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def path(name):
    return os.path.join(app_dir(), name)


# ---------------------------------------------------------------------------
# data.json
# ---------------------------------------------------------------------------

def load_raids():
    """[(id, name), ...] dari data.json, urut sesuai file. Kosong kalau file tidak ada / rusak."""
    try:
        with open(path("data.json"), encoding="utf-8") as f:
            raids = json.load(f).get("raid_list", [])
    except (OSError, ValueError):
        return []
    return [(r["id"], r.get("name", "?")) for r in raids if isinstance(r.get("id"), int)]


def raid_label(raid_id, name):
    return f"{raid_id} — {name}"


# ---------------------------------------------------------------------------
# config.json ⇄ FormState
# ---------------------------------------------------------------------------

@dataclass
class FormState:
    mode: str = "raid"                                         # "raid", "fate" (Fate Episodes) atau "skyscope"
    background: bool = False
    account_count: int = 1
    enabled: list = field(default_factory=lambda: [True])     # background: akun mana yang dijalankan
    raids: list = field(default_factory=lambda: [163])        # raid_id per akun
    urls: list = field(default_factory=lambda: [ASSIST_URL])  # bookmark_url per akun (background)
    full_auto: bool = True
    fast_refresh: bool = False
    revive_finder: bool = True
    hp_priority: str = "any"                 # raid finder: "any", "most" (HP terbanyak) atau "least" (HP tersedikit)
    auto_threshold: float = AUTO_THRESHOLD   # batas cocok tombol Auto (turunkan kalau "auto tidak ditemukan")
    timer: bool = False
    timer_hours: float = 1.0
    humanizer: bool = True
    skyscope: dict = field(default_factory=dict)               # Skyscope: {akun: [[raid_id, runs], ...]}
    extra: dict = field(default_factory=dict)                  # key lain di config.json, ikut disimpan apa adanya


def load_config():
    """Isi config.json (atau config.example.json kalau belum ada). {} kalau dua-duanya tidak ada / rusak."""
    for name in ("config.json", "config.example.json"):
        try:
            with open(path(name), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            continue
    return {}


def _per_account(value, count, default):
    """Angka/teks → sama untuk semua akun; daftar → satu per akun, kurang → pakai yang terakhir."""
    if isinstance(value, list) and value:
        return [value[min(i, len(value) - 1)] for i in range(count)]
    if value is None or isinstance(value, (list, bool)):
        value = default
    return [value] * count


def _seconds(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and re.fullmatch(r"\s*\d+(\.\d+)?(\s*\*\s*\d+(\.\d+)?)*\s*", value):
        return math.prod(float(p) for p in value.split("*"))
    return None


def state_from_config(cfg, raids=None):
    state = FormState()
    state.background = cfg.get("background") is True

    accounts = cfg.get("accounts", 1)
    if isinstance(accounts, list) and accounts and all(isinstance(a, int) and a >= 1 for a in accounts):
        count = max(accounts)
        enabled = [i + 1 in accounts for i in range(count)]
    else:
        count = accounts if isinstance(accounts, int) and not isinstance(accounts, bool) and accounts >= 1 else 1
        enabled = [True] * count
    state.account_count = min(count, MAX_ACCOUNTS)
    state.enabled = enabled[:state.account_count]

    default_raid = raids[0][0] if raids else 163
    state.raids = _per_account(cfg.get("raid_id"), state.account_count, default_raid)
    state.urls = _per_account(cfg.get("bookmark_url"), state.account_count, ASSIST_URL)

    state.mode = cfg.get("mode") if cfg.get("mode") in ("fate", "skyscope") else "raid"
    state.skyscope = _skyscope_from_config(cfg.get("skyscope"))
    for key in ("full_auto", "fast_refresh", "revive_finder", "timer", "humanizer"):
        if isinstance(cfg.get(key), bool):
            setattr(state, key, cfg[key])
    if cfg.get("hp_priority") in [key for key, _ in HP_PRIORITIES]:
        state.hp_priority = cfg["hp_priority"]
    value = cfg.get("auto_threshold")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        state.auto_threshold = float(value)
    seconds = _seconds(cfg.get("timer_seconds"))
    if seconds and seconds > 0:
        state.timer_hours = round(seconds / 3600, 4)

    state.extra = {k: v for k, v in cfg.items() if k not in FORM_KEYS and k not in OBSOLETE_KEYS}
    return state


def _skyscope_from_config(value):
    """{"1": [{"raid": 163, "runs": 20}]} → {1: [[163, 20]]}. Isi yang rusak dilewati."""
    queues = {}
    if not isinstance(value, dict):
        return queues
    for account, entries in value.items():
        if not (isinstance(account, str) and account.isdigit()) or not isinstance(entries, list):
            continue
        rows = []
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("raid"), int) and isinstance(entry.get("runs"), int):
                rows.append([entry["raid"], entry["runs"]])
        queues[int(account)] = rows
    return queues


def skyscope_queue(state, index):
    """Antrian akun ke-index; belum ada → satu baris berisi raid akun itu ×10."""
    queue = state.skyscope.get(index)
    if queue is None:
        raid = state.raids[min(index, len(state.raids)) - 1] if state.raids else 163
        queue = state.skyscope[index] = [[raid, 10]]
    return queue


def resize(state, count):
    """Ubah jumlah akun; akun baru ikut setting akun terakhir."""
    count = max(1, min(MAX_ACCOUNTS, count))
    for name in ("enabled", "raids", "urls"):
        values = getattr(state, name)
        if len(values) < count:
            values.extend([values[-1] if values else None] * (count - len(values)))
        else:
            del values[count:]
    if not any(state.enabled):
        state.enabled[0] = True
    state.account_count = count
    return state


def validate(state, raids):
    """Daftar pesan error (kosong = aman disimpan)."""
    errors = []
    known = {rid for rid, _ in raids}
    if not any(state.enabled):
        errors.append("At least one account must run.")
    if not state.background and not all(state.enabled):
        errors.append("Picking accounts only works in background mode.")
    for i, rid in enumerate(state.raids, start=1):
        if known and rid not in known:
            errors.append(f"Account {i}: raid {rid} is not in data.json.")
    if state.background and state.mode == "raid":  # fate & skyscope pakai halaman tetap
        for i, url in enumerate(state.urls, start=1):
            if not str(url).startswith(("http://", "https://")):
                errors.append(f"Account {i}: page must start with https://")
    if state.mode == "skyscope":
        for i in range(1, state.account_count + 1):
            if not state.enabled[i - 1]:
                continue
            queue = state.skyscope.get(i) or []
            if not queue:
                errors.append(f"Account {i}: Skyscope needs at least one raid.")
            for rid, runs in queue:
                if known and rid not in known:
                    errors.append(f"Account {i}: raid {rid} is not in data.json.")
                if not isinstance(runs, int) or runs < 1:
                    errors.append(f"Account {i}: runs must be 1 or more.")
    low, high = AUTO_RANGE
    if not (isinstance(state.auto_threshold, (int, float)) and low <= state.auto_threshold <= high):
        errors.append(f"Auto button match must be a number {low}–{high} (default {AUTO_THRESHOLD}).")
    if state.timer and not (state.timer_hours and state.timer_hours > 0):
        errors.append("Timer must be more than 0 hours.")
    return errors


def _timer_value(hours):
    """1 → "1 * 60 * 60", 1.5 → "90 * 60", selain itu detik (angka)."""
    if float(hours).is_integer():
        return f"{int(hours)} * 60 * 60"
    minutes = hours * 60
    if abs(minutes - round(minutes)) < 1e-6:
        return f"{int(round(minutes))} * 60"
    return int(round(hours * 3600))


def _single_or_list(values):
    return values[0] if all(v == values[0] for v in values) else list(values)


def config_from_state(state):
    """FormState → dict config.json (urutan key sama seperti config.example.json)."""
    count = state.account_count
    if state.background and not all(state.enabled):
        accounts = [i + 1 for i, on in enumerate(state.enabled) if on]
    else:
        accounts = count
    cfg = {
        "mode": state.mode,
        "raid_id": _single_or_list(state.raids[:count]),
        "skyscope": {str(i): [{"raid": rid, "runs": runs} for rid, runs in state.skyscope[i]]
                     for i in sorted(state.skyscope) if i <= count and state.skyscope[i]},
        "full_auto": state.full_auto,
        "fast_refresh": state.fast_refresh,
        "revive_finder": state.revive_finder,
        "hp_priority": state.hp_priority,
        "auto_threshold": state.auto_threshold,
        "accounts": accounts,
        "background": state.background,
        "bookmark_url": _single_or_list(state.urls[:count]),
        "timer": state.timer,
        "timer_seconds": _timer_value(state.timer_hours),
        "humanizer": state.humanizer,
    }
    if not cfg["skyscope"]:
        del cfg["skyscope"]
    if cfg["auto_threshold"] == AUTO_THRESHOLD:  # bawaan → tidak perlu ditulis
        del cfg["auto_threshold"]
    cfg.update(state.extra)
    return cfg


def dump_config(cfg):
    """Teks config.json dengan gaya yang sama seperti config.example.json."""
    def value(v):
        if isinstance(v, dict):  # skyscope: satu baris per akun
            items = ",\n".join(f"        {json.dumps(k)}: {json.dumps(x, ensure_ascii=False)}" for k, x in v.items())
            return "{\n" + items + "\n    }"
        if isinstance(v, list) and any(isinstance(x, str) for x in v):
            items = ",\n".join(f"        {json.dumps(x, ensure_ascii=False)}" for x in v)
            return f"[\n{items}\n    ]"
        return json.dumps(v, ensure_ascii=False)

    blocks = []
    for group in KEY_GROUPS:
        lines = [f'    "{k}": {value(cfg[k])}' for k in group if k in cfg]
        if lines:
            blocks.append(lines)
    extra = [f'    {json.dumps(k, ensure_ascii=False)}: {value(v)}' for k, v in cfg.items() if k not in FORM_KEYS]
    if extra:
        blocks.append(extra)
    body = "\n\n".join(",\n".join(lines) for lines in blocks)
    # koma antar grup
    body = body.replace("\n\n", ",\n\n")
    return "{\n" + body + "\n}\n"


def save_config(state):
    text = dump_config(config_from_state(state))
    json.loads(text)  # jaga-jaga: pastikan JSON valid sebelum menimpa file
    with open(path("config.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text


# ---------------------------------------------------------------------------
# Baca log bot → rekap per akun
# ---------------------------------------------------------------------------

_PREFIX = re.compile(r"^\[Akun (\d+)\] (.*)$")
_RUN = re.compile(r"🔁 Run ke-(\d+) selesai")
_ACCOUNT_LINE = re.compile(r"^(?:🪟|🌐) Akun (\d+):")


class RunTracker:
    """Status & jumlah run per akun dari baris log bot."""

    def __init__(self):
        self.accounts = {}  # nomor akun → {"runs": int, "status": str}

    def _get(self, index):
        return self.accounts.setdefault(index, {"runs": 0, "status": "Siap"})

    def _all(self, status):
        for info in self.accounts.values():
            if info["status"] not in ("Captcha", "Berhenti", "Error"):
                info["status"] = status

    def feed(self, line):
        """Proses satu baris log. Return True kalau rekap berubah."""
        line = line.rstrip("\r\n")
        match = _PREFIX.match(line)
        index, text = (int(match.group(1)), match.group(2)) if match else (None, line)

        if (m := _ACCOUNT_LINE.match(text)) and index is None:
            self._get(int(m.group(1)))
            return True
        if text.startswith("🎯 ") and index is None:
            self._get(1)
            return True
        if m := _RUN.search(text):
            info = self._get(index or 1)
            info["runs"] = int(m.group(1))
            info["status"] = "Jalan"
            return True
        if "CAPTCHA terdeteksi" in text:
            self._get(index or 1)["status"] = "Captcha"
            return True
        if "⛔ Akun ini berhenti" in text and index:
            if self._get(index)["status"] != "Captcha":
                self._get(index)["status"] = "Berhenti"
            return True
        if text.startswith("😴 Humanizer: istirahat") or text.startswith("⏸️ Humanizer"):
            self._all("Istirahat")
            return True
        if text.startswith("▶️ Humanizer"):
            self._all("Jalan")
            return True
        if text.startswith("❌ Error"):
            self._all("Error")
            return True
        if index and index in self.accounts and self.accounts[index]["status"] == "Siap":
            self.accounts[index]["status"] = "Jalan"
            return True
        if index is None and len(self.accounts) == 1 and self.accounts.get(1, {}).get("status") == "Siap" \
                and text.startswith(("✅", "🔍", "❌ Halaman")):
            self.accounts[1]["status"] = "Jalan"
            return True
        return False

    def finish(self):
        """Proses bot selesai → status yang masih jalan jadi Berhenti."""
        self._all("Berhenti")

    def total_runs(self):
        return sum(info["runs"] for info in self.accounts.values())


# ---------------------------------------------------------------------------
# manual.json (langkah battle manual)
# ---------------------------------------------------------------------------

# aksi → (label di GUI, [(param, pilihan)])
# (select_character tidak ditampilkan lagi: Pakai skill memilih karakternya sendiri. Langkah select_character
#  di manual.json lama dibuang saat dimuat ke editor — hasilnya sama.)
MANUAL_ACTIONS = {
    "use_skill": ("Use skill", [("target", ["1st", "2nd", "3rd", "4th"]), ("skill_index", [1, 2, 3, 4])]),
    "select_summon": ("Open summon menu", []),
    "use_summon": ("Use summon", [("summon_index", [1, 2, 3, 4, 5, 6])]),
    "quick_summon": ("Quick summon", []),
    "attack": ("Attack", []),
    "auto": ("Auto", []),
}
PARAM_LABELS = {"target": "karakter", "skill_index": "skill ke-", "summon_index": "summon ke-"}

# "ally" (opsional, cuma Pakai skill): skill yang minta pilih karakter di popup "Select a Character".
# Nomor 1–6 = urutan party di popup (atas 1 2 3, bawah 4 5 6). Satu target = angka, dua target = daftar.
ALLY_CHOICES = [("No target", None)] + [(f"Target {n}", n) for n in range(1, 7)] + [
    (f"Target {a}+{b}", [a, b]) for a in range(1, 7) for b in range(a + 1, 7)]


def valid_ally(value):
    """Nilai "ally" yang valid (angka 1–6 atau daftar 2 nomor beda), atau None."""
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 6:
        return value
    if (isinstance(value, list) and 1 <= len(value) <= 2 and len(set(value)) == len(value)
            and all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 6 for v in value)):
        return value[0] if len(value) == 1 else sorted(value)
    return None


def ally_label(value):
    value = valid_ally(value)
    return next(label for label, v in ALLY_CHOICES if v == value)


def default_step(action):
    _, params = MANUAL_ACTIONS[action]
    step = {"action": action}
    for name, options in params:
        step[name] = options[0]
    return step


def normalize_step(step):
    """Step dari file → step bersih (aksi dikenal, isian valid). None kalau aksi tidak dikenal."""
    action = step.get("action") if isinstance(step, dict) else None
    if action not in MANUAL_ACTIONS:
        return None
    clean = default_step(action)
    for name, options in MANUAL_ACTIONS[action][1]:
        if step.get(name) in options:
            clean[name] = step[name]
    if action == "use_skill" and valid_ally(step.get("ally")) is not None:
        clean["ally"] = valid_ally(step["ally"])
    return clean


def load_manual(name="manual.json"):
    """(refresh, steps, extra) dari manual.json (atau example.json). extra = key lain, ikut disimpan apa adanya."""
    for candidate in (name, "example.json"):
        try:
            with open(path(candidate), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("steps"), list):
            steps = [s for s in (normalize_step(x) for x in data["steps"]) if s]
            extra = {k: v for k, v in data.items() if k not in ("refresh", "steps")}
            return data.get("refresh") is True, steps, extra
    return True, [default_step("auto")], {}


def lint_manual(steps):
    """[(nomor langkah, pesan)] untuk langkah yang kemungkinan salah. Kosong = aman."""
    problems = []
    for i, step in enumerate(steps, start=1):
        action = step["action"]
        if action == "use_summon" and not any(s["action"] == "select_summon" for s in steps[:i - 1]):
            problems.append((i, "Open summon menu before Use summon"))
    if not steps:
        problems.append((0, "No steps yet"))
    return problems


def dump_manual(refresh, steps, extra=None):
    """Teks manual.json: key lain di atas, satu langkah per baris."""
    head = dict(extra or {})
    lines = [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in head.items()]
    lines.append(f'  "refresh": {json.dumps(bool(refresh))}')
    body = ",\n".join(f"    {json.dumps(s, ensure_ascii=False)}" for s in steps)
    lines.append(f'  "steps": [\n{body}\n  ]')
    return "{\n" + ",\n".join(lines) + "\n}\n"


def save_manual(refresh, steps, extra=None):
    text = dump_manual(refresh, steps, extra)
    json.loads(text)  # pastikan valid sebelum menimpa
    with open(path("manual.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text
