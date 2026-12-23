# gbf_tani/config.py
"""Baca config.json + data.json sekali saat import, expose sebagai konstanta modul."""
import json
import math
import os
import re
import sys

# Root project (folder yang berisi main.py). Versi .exe (PyInstaller): folder tempat .exe berada.
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
DATA_FILE = os.path.join(BASE_DIR, "data.json")
MANUAL_FILE = os.path.join(BASE_DIR, "manual.json")


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _require_bool(key):
    """Ambil key boolean dari config.json. Kalau tidak ada / bukan true-false → stop dengan pesan jelas."""
    value = config_data.get(key)
    if not isinstance(value, bool):
        raise SystemExit(
            f'❌ config.json: "{key}" harus true atau false (tanpa tanda kutip), '
            f"sekarang: {json.dumps(value)}"
        )
    return value


def _optional_bool(key, default):
    """Key boolean opsional (config lama tanpa key ini tetap jalan pakai default)."""
    value = config_data.get(key, default)
    if not isinstance(value, bool):
        raise SystemExit(
            f'❌ config.json: "{key}" harus true atau false (tanpa tanda kutip), '
            f"sekarang: {json.dumps(value)}"
        )
    return value


def _require_account_ids(key):
    """
    accounts boleh angka (3 → akun 1, 2, 3) atau daftar nomor akun ([3] → cuma akun 3, [1, 3] → akun 1 & 3).
    Return daftar nomor akun, urut dari kecil.
    """
    value = config_data.get(key)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return list(range(1, value + 1))
    if (isinstance(value, list) and value
            and all(isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in value)
            and len(set(value)) == len(value)):
        return sorted(value)
    raise SystemExit(
        f'❌ config.json: "{key}" harus angka (3 = akun 1–3) atau daftar nomor akun pakai kurung siku '
        f"([3] / [1, 3]), tanpa tanda kutip dan tanpa nomor dobel, sekarang: {json.dumps(value)}"
    )


def _require_raid_ids(key):
    """
    raid_id boleh satu angka (163) atau daftar ([118, 119, 120]) — satu per akun, urut dari kiri.
    Return list. Kosong/tidak diisi → [None] (seperti sebelumnya: raid tidak ditemukan).
    """
    value = config_data.get(key)
    if value is None:
        return [None]
    if isinstance(value, int) and not isinstance(value, bool):
        return [value]
    if (isinstance(value, list) and value
            and all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
        return value
    raise SystemExit(
        f'❌ config.json: "{key}" harus angka (163) atau daftar angka pakai kurung siku ([118, 119]), '
        f"sekarang: {json.dumps(value)}"
    )


def _require_urls(key):
    """URL (string) atau daftar URL — satu per akun, urut dari akun 1. Harus diawali http:// atau https://."""
    value = config_data.get(key)
    urls = [value] if isinstance(value, str) else value
    if (isinstance(urls, list) and urls
            and all(isinstance(u, str) and u.startswith(("http://", "https://")) for u in urls)):
        return urls
    raise SystemExit(
        f'❌ config.json: "{key}" harus URL halaman R ("https://game.granbluefantasy.jp/#...") '
        f'atau daftar URL pakai kurung siku, sekarang: {json.dumps(value)}'
    )


# Angka, atau perkalian angka: "18000", "5 * 60 * 60", "1.5 * 60 * 60"
_NUMBER = r"\d+(?:\.\d+)?"
_PRODUCT_RE = re.compile(rf"^\s*{_NUMBER}(?:\s*\*\s*{_NUMBER})*\s*$")


def _require_seconds(key):
    """
    Ambil durasi (detik) dari config.json. Boleh angka (18000) atau
    rumus perkalian dalam string ("5 * 60 * 60"). Harus lebih dari 0.
    """
    value = config_data.get(key)

    if isinstance(value, str) and _PRODUCT_RE.match(value):
        seconds = math.prod(float(part) for part in value.split("*"))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = float(value)
    else:
        seconds = None

    if seconds is None or seconds <= 0:
        raise SystemExit(
            f'❌ config.json: "{key}" harus angka detik lebih dari 0, '
            f'contoh: 3600 atau "1 * 60 * 60" — sekarang: {json.dumps(value)}'
        )
    return seconds


# === config.json ===
config_data = _load_json(CONFIG_FILE)

# Urutan sama dengan config.json: raid → battle → akun → sesi

# Mode bot: "raid" (default: finder / solo dipilih otomatis dari halaman) atau "fate" (Fate Episodes)
mode = "fate" if config_data.get("mode") == "fate" else "raid"
fate = mode == "fate"
FATE_URL = "https://game.granbluefantasy.jp/#quest/fate"

# Raid (dipakai kalau halamannya finder; mode finder / solo dipilih otomatis dari halaman)
raid_ids = _require_raid_ids("raid_id")       # satu raid per akun: [akun 1, akun 2, ...]
raid_id = raid_ids[0]                         # raid akun 1 / mode 1 akun

# Battle
full_auto = _require_bool("full_auto")        # true → full auto, false → manual (manual.json)
fast_refresh = _require_bool("fast_refresh")  # FA saja: true → klik back 0.5–1 detik setelah auto, tanpa nunggu attack hilang
revive_finder = _optional_bool("revive_finder", True)  # FA saja: party wipe di raid finder → revive (false = langsung bookmark). Solo selalu revive

# Akun
account_ids = _require_account_ids("accounts")  # nomor akun yang dijalankan: [1, 2, 3] / [3]
accounts = len(account_ids)                     # jumlah akun yang dijalankan
background = _require_bool("background")      # true → lewat DevTools browser (CDP): mouse & layar tetap bisa kamu pakai
if isinstance(config_data.get("accounts"), list) and not background:
    raise SystemExit(
        '❌ config.json: "accounts" berupa daftar nomor akun ([3]) cuma bisa dipakai kalau "background": true. '
        "Di mode biasa isi angka jumlah jendela, contoh 2."
    )
bookmark_urls = _require_urls("bookmark_url") if background else None  # pengganti bookmark R, satu per akun

# Sesi
timer = _require_bool("timer")                # true → berhenti setelah timer_seconds waktu jalan, false → jalan terus
timer_seconds = _require_seconds("timer_seconds") if timer else None
humanizer = _require_bool("humanizer")        # true → jalan 30–60 menit, istirahat 30–60 menit, diulang

# === data.json ===
data_json = _load_json(DATA_FILE)
raid_list = data_json.get("raid_list", [])



def find_raid(rid):
    """dict raid dari data.json berdasarkan id, None kalau tidak ketemu."""
    return next((r for r in raid_list if r["id"] == rid), None)


def bookmark_url_for_account(index):
    """bookmark_url untuk akun ke-index (mulai 1). Daftar lebih pendek dari jumlah akun → pakai yang terakhir.
    Mode fate: selalu halaman Fate Episodes."""
    if fate:
        return FATE_URL
    return bookmark_urls[min(index, len(bookmark_urls)) - 1]


def raid_id_for_account(index):
    """raid_id untuk akun ke-index (mulai 1). Daftar lebih pendek dari jumlah akun → pakai yang terakhir."""
    return raid_ids[min(index, len(raid_ids)) - 1]


# Raid yang dipilih berdasarkan raid_id di config.json (None kalau tidak ketemu)
selected_raid = find_raid(raid_id)

_raid = selected_raid or {}
raid_name = _raid.get("name")
raid_source = _raid.get("source")
raid_mode = _raid.get("mode")
raid_grid = _raid.get("grid")
raid_intro = _raid.get("intro")
raid_participant = _raid.get("participant")
raid_type = _raid.get("type")
