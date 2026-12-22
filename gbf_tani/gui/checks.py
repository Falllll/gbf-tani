# gbf_tani/gui/checks.py
"""
Cek setup sebelum bot dijalankan. Tiap cek return daftar (level, pesan):
  level: "ok" ✅  /  "warn" ⚠️  /  "err" ❌  /  "info" ℹ️
Tidak ada yang diklik — cuma lihat layar / tanya browser.
"""
import json
import os
import urllib.error
import urllib.request

from gbf_tani.gui.model import load_raids, path, validate

BASE_PORT = 9222
GAME_HOST = "granbluefantasy.jp"
BOOKMARK_TEMPLATE = os.path.join("assets", "button", "bookmark.png")

GUIDE_NORMAL = """MODE BIASA (bot pakai mouse & layar)

1. Game Window Size: Medium (menu game → Settings).
2. Browser pakai tema gelap (dark mode), bookmark bar ditampilkan.
3. Bikin bookmark bernama persis  R  yang buka halaman kerja bot:
     • Backup Requests (raid finder)  → bot mode finder
     • halaman pilih summon quest     → bot mode solo
4. Tab game harus jadi tab aktif dan jendelanya jangan ketutup window lain.
5. Multi akun: satu jendela browser per akun, berjejer. Akun 1 = jendela paling kiri.
6. Jangan geser jendela & jangan pakai mouse selama bot jalan.
   Darurat: gerakkan mouse ke pojok layar → bot berhenti."""

GUIDE_BACKGROUND = """MODE BACKGROUND (CDP — PC tetap bisa dipakai)

CARA GAMPANG (disarankan):
1. Tab Akun → tiap akun pilih browser:
   • shortcut kamu yang sudah pakai --remote-debugging-port (otomatis kepilih
     kalau port-nya cocok: 9222 = akun 1, 9223 = akun 2, ...) → browser, profil
     & login lama tetap dipakai
   • atau Chrome / Edge / Brave / Iron "(profil bot)" → profil baru di profiles\\akunN
2. Klik Buka (atau "Buka semua browser"). Status akun berubah jadi "Terhubung"
   kalau tab GBF sudah kebuka.
3. Profil bot baru: login GBF sekali & set Window Size: Medium. Login tersimpan.
4. Jendela boleh ketutup window lain, tapi jangan di-minimize. Firefox tidak bisa.

CARA MANUAL (kalau sudah punya shortcut sendiri):
1. Bikin shortcut browser per akun (Chrome / Iron / Edge / Brave).
   Klik kanan shortcut → Properties → kolom Target, di belakangnya tambahkan:
     --remote-debugging-port=9222
     --user-data-dir="C:\\gbf\\akun1"
     --disable-backgrounding-occluded-windows
     --disable-renderer-backgrounding
     --disable-background-timer-throttling
   (semua dalam satu baris, dipisah spasi)
   Akun 2 → port 9223 + folder akun2, akun 3 → 9224, dst.
2. Tutup SEMUA jendela browser itu dulu, lalu buka lewat shortcut tadi.
3. Pertama kali: login GBF di jendela itu, set Window Size: Medium.
4. Buka halaman sesuai bookmark_url akun itu
   (Backup Requests = finder, pilih summon = solo).
5. Jendela boleh ketutup window lain, tapi jangan di-minimize.
6. Firefox tidak bisa (bukan Chromium)."""


def check_files():
    out = []
    for name in ("data.json", "config.json"):
        if os.path.isfile(path(name)):
            out.append(("ok", f"{name} ada"))
        else:
            out.append(("err", f"{name} tidak ada di {path('')}"))
    if os.path.isdir(path("assets")):
        out.append(("ok", "folder assets ada"))
    else:
        out.append(("err", "folder assets tidak ada — gambar referensi bot hilang"))
    return out


def check_config(state):
    errors = validate(state, load_raids())
    if not errors:
        return [("ok", "Isi config valid")]
    return [("err", e) for e in errors]


def check_background(state):
    out = []
    try:
        import websocket  # noqa: F401
    except ImportError:
        out.append(("err", "Library websocket-client belum ter-install (pip install -r requirements.txt)"))
    for index, on in enumerate(state.enabled, start=1):
        if not on:
            continue
        port = BASE_PORT + index - 1
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as resp:
                tabs = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, OSError, ValueError):
            out.append(("err", f"Akun {index}: tidak ada browser di port {port}. Klik Buka di tab Config, "
                               f"atau buka lewat shortcut --remote-debugging-port={port}."))
            continue
        game = [t for t in tabs if t.get("type") == "page" and GAME_HOST in t.get("url", "")]
        if game:
            out.append(("ok", f"Akun {index}: port {port} tersambung — {game[0].get('title') or game[0].get('url')}"))
        else:
            out.append(("warn", f"Akun {index}: browser di port {port} kebuka, tapi belum ada tab Granblue Fantasy"))
    return out


def check_normal(state):
    out = []
    try:
        import cv2
        import numpy as np
        import pyautogui
        from gbf_tani.windows import find_game_windows
    except Exception as e:  # noqa: BLE001 — selain Windows / library kurang
        return [("warn", f"Cek jendela tidak bisa dijalankan di sini: {e}")]

    windows = find_game_windows()
    want = state.account_count
    if len(windows) == want:
        out.append(("ok", f"Ketemu {len(windows)} jendela Granblue Fantasy (butuh {want})"))
    else:
        out.append(("err", f"Ketemu {len(windows)} jendela Granblue Fantasy, config minta {want}. "
                           "Tab game harus aktif, jendela tidak di-minimize."))

    template = cv2.imread(path(BOOKMARK_TEMPLATE), cv2.IMREAD_GRAYSCALE)
    for index, win in enumerate(windows, start=1):
        left, top, width, height = win.region()
        out.append(("info", f"Akun {index}: jendela {width}×{height} di x={left}, y={top}"))
        if template is None:
            continue
        shot = pyautogui.screenshot(region=(left, top, width, height))
        gray = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2GRAY)
        if gray.shape[0] < template.shape[0] or gray.shape[1] < template.shape[1]:
            out.append(("warn", f"Akun {index}: jendela terlalu kecil"))
            continue
        score = cv2.minMaxLoc(cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED))[1]
        if score >= 0.7:
            out.append(("ok", f"Akun {index}: bookmark R kelihatan"))
        else:
            out.append(("warn", f"Akun {index}: bookmark R tidak kelihatan (skor {score:.2f}). "
                                "Cek nama bookmark R, bookmark bar tampil, dan tema gelap."))
    if windows:
        out.append(("info", "Ukuran game tidak bisa dicek otomatis — pastikan Window Size: Medium"))
    return out


def run_all(state):
    results = check_files() + check_config(state)
    results += check_background(state) if state.background else check_normal(state)
    return results
