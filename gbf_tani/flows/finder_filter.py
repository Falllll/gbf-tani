# gbf_tani/flows/finder_filter.py
"""
Pastikan raid yang mau dicari ada di salah satu slot Finder (1st–4th) dan slot itu yang aktif.

Tab Finder cuma menampilkan backup request dari slot yang aktif, dan isi slot diatur di Settings.
Jadi sebelum mencari raid:

    1. Gambar slot disembunyikan (tombol ▲) → klik ▲ supaya gambar raid tiap slot muncul.
    2. Cek gambar 1st–4th. Raidnya ada → klik slot itu → selesai.
    3. Tidak ada → Settings → tab Standard / Impossible ("type") → tile ke-N ("tile" di data.json)
       → cari raidnya di daftar (scroll kalau perlu) → klik → OK → Close. Raid masuk ke slot yang
       sedang dipilih di Set Filters. Raid tidak ketemu / OK tidak muncul → raid belum dibuka
       pemain → akun ini berhenti.
    4. Balik ke Finder → cek gambar slot lagi → klik slot yang benar (kadang raid masuk slot 4
       tapi yang aktif masih slot 1).

Gambar raid untuk slot & daftar: assets/raids/thumb/<id>.png, dipotong dari popup
"Select a raid battle" (gambarnya sama dengan gambar slot). Raid tanpa gambar ini dilewati
(perilaku lama: cari di slot yang sedang aktif).

Slot yang sudah ketemu diingat per akun, jadi pengecekan penuh cuma sekali per raid.
"""
import os
import time

import cv2
import numpy as np

from gbf_tani import assets, config, context
from gbf_tani.log import log
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box, scroll_at

# Batas skor (grayscale mentah, exact). Benar 1.00 di screenshot asli; salah tertinggi di komentar.
THRESHOLDS = {
    assets.FINDER_SETTINGS: 0.8,       # 0.58 (dan 0.92 di belakang popup — popup dicek duluan)
    assets.FINDER_SET_FILTERS: 0.8,    # 0.44
    assets.FINDER_SELECT_RAID: 0.85,   # 0.68
    assets.FINDER_IN_USE: 0.8,         # 0.48
    assets.FATE_BTN_CLOSE: 0.8,        # 0.67
    assets.BTN_OK: 0.8,                # 0.67 (popup daftar raid tanpa OK), 0.91 benar di popup Cancel | OK
}
SLOT_MATCH = 0.8          # gambar raid di slot: benar 0.93–0.96, raid lain ≤ 0.75
ROW_MATCH = 0.8           # gambar raid di daftar popup (ukuran sama): benar ±1.00
SLOT_SCALES = np.arange(1.0, 1.42, 0.05)  # gambar slot sedikit lebih besar dari gambar di daftar (±1.1x)

# --- Posisi relatif (diukur dari screenshot ukuran Medium) ---
# Relatif pojok kiri atas tombol "⚙ Settings" di tab Finder. Slot ke-k (0–3) geser SLOT_STEP ke kanan.
SLOT_STEP = 114
SLOT_CLICK = (15, 66, 70, 26)      # kena tombol slot di tampilan kecil maupun besar
SLOT_AREA = (-8, 52, 118, 94)      # area gambar slot (tampilan besar)
TOGGLE_AREA = (300, -10, 90, 50)   # tempat tombol ▲ / ▼
# Relatif pojok kiri atas judul "Set Filters"
TABS = {"standard": (-115, 229, 80, 24), "impossible": (10, 229, 97, 24)}
TILE_ORIGIN = (-140, 280)          # pojok kiri atas tile 1
TILE_STEP = (130, 73)              # 3 kolom
TILE_CLICK = (15, 8, 90, 45)
# Relatif pojok kiri atas teks "Select a raid battle."
LIST_SCROLL_POINT = (75, 220)
LIST_SCROLL_PIXELS = 300
LIST_MAX_SCROLLS = 5
IN_USE_ROW_BAND = (-15, 60)        # "In Use: Filter N" muncul di baris yang sama dengan gambar raid
LIST_PASSES = 2                    # turun sampai bawah, lalu sekali lagi dari atas
# Bulatan pilihan relatif pojok kiri atas gambar raid di daftar. Terpilih: ±73 piksel biru, tidak: 0–2
RADIO_AREA = (-50, -5, 35, 50)
RADIO_ON_PIXELS = 30
ROW_CLICK = (90, 0, 150, 28)       # bagian nama raid di baris (relatif pojok kiri atas gambar raid)
ROW_CLICK_TRIES = 2
ROW_SELECT_WAIT = 2.5              # detik nunggu bulatan pilihan jadi biru setelah klik
LIST_SETTLE = 1.5                  # popup daftar raid masih geser waktu baru muncul
DEBUG_DIR = os.path.join(config.BASE_DIR, "debug")
THUMB_TRIM = 3                     # baris bawah gambar raid yang dibuang (ujung balon event)

WAIT_POPUP = 6
POPUP_RETRY_WAIT = 5      # detik nunggu popup sebelum klik ulang tombolnya
POPUP_CLICK_TRIES = 3     # klik pertama + 2x klik ulang
RECHECK_LIMIT = 3


def ensure(raid):
    """
    True kalau slot raid ini sudah aktif (atau raid ini tidak punya gambar slot → perilaku lama).
    False kalau belum berhasil sekarang (caller ulangi nanti). SystemExit kalau raid belum dibuka.
    """
    thumb = _thumb_path(raid)
    if thumb is None:
        return True
    st = _state()
    if st.get("raid_id") == raid["id"] and st.get("slot") is not None:
        return _click_slot(st["slot"])  # sudah tahu slotnya → cukup pastikan slot itu yang aktif

    slot = _find_slot(raid)
    if slot is None:
        log(f"⚙️ {raid['name']} tidak ada di slot 1st–4th → pasang lewat Settings")
        result = _assign_via_settings(raid)
        if result == "missing":
            log(f"❌ {raid['name']} tidak ada di daftar Settings (tile {raid.get('tile')}) → "
                "raid ini belum dibuka di akun ini. Akun ini berhenti.")
            raise SystemExit
        time.sleep(1.5)
        slot = _find_slot(raid)

    if slot is None:
        st["misses"] = st.get("misses", 0) + 1
        log(f"⚠️ Slot {raid['name']} belum ketemu ({st['misses']}/{RECHECK_LIMIT})")
        if st["misses"] >= RECHECK_LIMIT:
            log("❌ Gagal memasang raid di slot Finder → akun ini berhenti.")
            raise SystemExit
        return False

    st.update(raid_id=raid["id"], slot=slot, misses=0)
    log(f"🎯 {raid['name']} ada di slot {_slot_name(slot)} → aktifkan")
    return _click_slot(slot)


def forget():
    """Lupakan slot yang diingat (misal setelah gagal mencari raid berkali-kali)."""
    _state().clear()


# ---------------------------------------------------------------------------
# Slot di tab Finder
# ---------------------------------------------------------------------------

def _find_slot(raid):
    """Nomor slot (0–3) yang berisi raid ini, atau None. Gambar slot dimunculkan dulu kalau tersembunyi."""
    anchor = _settings_anchor()
    if anchor is None:
        return None
    if _expand_slots(anchor):
        anchor = _settings_anchor() or anchor

    screen = screenshot()
    gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
    target = _load_thumb(raid)
    best_slot, best_score = None, SLOT_MATCH
    for k in range(4):
        area = _crop(gray, anchor, SLOT_AREA, dx=k * SLOT_STEP)
        if area is None:
            continue
        score = _best_scaled(area, target)
        if score < best_score:
            continue
        # Raid lain (misal versi normal vs Hard) yang lebih cocok di slot ini → bukan raid kita
        if _better_rival(area, raid["id"], score):
            continue
        best_slot, best_score = k, score
    return best_slot


def _expand_slots(anchor):
    """Tombol ▲ (gambar slot tersembunyi) → klik supaya gambar raid muncul. True kalau diklik."""
    gray = cv2.cvtColor(screenshot(), cv2.COLOR_BGR2GRAY)
    area = _crop(gray, anchor, TOGGLE_AREA)
    if area is None:
        return False
    up = _score(area, _load_gray(assets.FINDER_TOGGLE_UP))
    down = _score(area, _load_gray(assets.FINDER_TOGGLE_DOWN))
    if up < 0.8 or up <= down:
        return False
    left, top = anchor
    dx, dy, w, h = TOGGLE_AREA
    match = _match_in(area, _load_gray(assets.FINDER_TOGGLE_UP))
    log("🔼 Gambar slot Finder disembunyikan → tampilkan")
    click_box((left + dx + match[0], top + dy + match[1], match[2], match[3]))
    time.sleep(1.5)
    return True


def _click_slot(slot):
    anchor = _settings_anchor()
    if anchor is None:
        return False
    left, top = anchor
    dx, dy, w, h = SLOT_CLICK
    click_box((left + dx + slot * SLOT_STEP, top + dy, w, h))
    time.sleep(1.5)
    return True


def _settings_anchor():
    match = _find(screenshot(), assets.FINDER_SETTINGS)
    return (match.box[0], match.box[1]) if match else None


# ---------------------------------------------------------------------------
# Settings → Set Filters → tile → pilih raid
# ---------------------------------------------------------------------------

def _assign_via_settings(raid):
    """Pasang raid ke slot yang sedang dipilih. Return "ok", "in_use", "missing", atau "failed"."""
    match = _find(screenshot(), assets.FINDER_SETTINGS)
    if not match:
        return "failed"
    title = _click_until(match.box, assets.FINDER_SET_FILTERS)
    if title is None:
        log("⚠️ Popup Set Filters tidak muncul")
        return "failed"

    tab = TABS.get(raid.get("type"))
    tile = raid.get("tile")
    if tab is None or not tile:
        log(f"⚠️ {raid['name']}: type / tile di data.json belum diisi")
        _close_all()
        return "failed"

    left, top = title.box[0], title.box[1]
    click_box((left + tab[0], top + tab[1], tab[2], tab[3]))
    time.sleep(1.2)
    row, col = divmod(tile - 1, 3)
    x = left + TILE_ORIGIN[0] + col * TILE_STEP[0]
    y = top + TILE_ORIGIN[1] + row * TILE_STEP[1]
    header = _click_until((x + TILE_CLICK[0], y + TILE_CLICK[1], TILE_CLICK[2], TILE_CLICK[3]),
                          assets.FINDER_SELECT_RAID)
    if header is None:
        log(f"⚠️ Daftar raid tile {tile} tidak muncul")
        _close_all()
        return "failed"

    result = _pick_in_list(raid, header)
    _close_all()
    return result


def _pick_in_list(raid, header):
    """Cari raid di popup "Select a raid battle", pilih, lalu OK.

    Daftar panjang: tombol OK ada di paling bawah → scroll terus sampai OK kelihatan. Sampai bawah OK
    tetap tidak ada → balik ke atas, cek raidnya sudah terpilih belum (bulatan kiri biru), lalu cari OK
    lagi. Raid yang sudah terpilih TIDAK diklik lagi (klik kedua = batal pilih)."""
    target = _load_thumb(raid)
    time.sleep(LIST_SETTLE)
    header = _find(screenshot(), assets.FINDER_SELECT_RAID) or header  # posisi setelah popup diam
    point = (header.box[0] + LIST_SCROLL_POINT[0], header.box[1] + LIST_SCROLL_POINT[1])
    for attempt in range(LIST_PASSES):
        if attempt:
            log("🔁 Tombol OK tidak ketemu → balik ke atas, cek raid sudah terpilih belum")
            _scroll_to_top(point)
        result = _scan_down(raid, target, point)
        if result != "retry":
            return result
    log("⚠️ Tombol OK tidak muncul setelah pilih raid (sudah dicek ulang dari atas)")
    return "missing"


def _scan_down(raid, target, point):
    """Satu kali turun dari posisi sekarang sampai bawah.
    Return "ok", "in_use", "missing" (raid tidak ada di daftar) atau "retry" (raid ada, OK tidak ketemu)."""
    seen = False
    screen = screenshot()
    for _ in range(LIST_MAX_SCROLLS * 2 + 2):
        if not seen:
            gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
            found = _match_in(gray, target)
            if found and found[4] >= ROW_MATCH and not _better_rival(
                    gray[found[1]:found[1] + found[3], found[0]:found[0] + found[2]], raid["id"], found[4],
                    same_scale=True):
                x, y, w, h, _ = found
                seen = True
                if _selected(screen, x, y):
                    log(f"☑️ {raid['name']} sudah terpilih → cari tombol OK")
                else:
                    if _in_use_near(gray, y):
                        log(f"ℹ️ {raid['name']} sudah terpasang di slot lain (In Use)")
                        return "in_use"
                    screen = _choose_row(raid, x, y)
        if seen:  # OK cuma dipencet setelah raid kita terpilih (jangan simpan raid lain)
            ok = _find(screen, assets.BTN_OK)
            if ok:
                return _press_ok(raid, ok)
        scroll_at(point[0], point[1], LIST_SCROLL_PIXELS)
        time.sleep(1)
        after = screenshot()
        if _same_screen(screen, after):
            break  # mentok bawah
        screen = after
    return "retry" if seen else "missing"


def _choose_row(raid, x, y):
    """Klik baris raid (bagian nama, bukan gambarnya) sampai bulatan pilihannya biru. Return layar terakhir.
    Klik ulang cuma kalau setelah ditunggu bulatannya masih kosong (klik tadi tidak kena)."""
    dx, dy, w, h = ROW_CLICK
    screen = screenshot()
    for attempt in range(1, ROW_CLICK_TRIES + 1):
        click_box((x + dx, y + dy, w, h))
        end = time.time() + ROW_SELECT_WAIT
        while True:
            time.sleep(0.5)
            screen = screenshot()
            if _selected(screen, x, y):
                log(f"☑️ {raid['name']} terpilih")
                return screen
            if time.time() >= end:
                break
        log(f"⚠️ {raid['name']} diklik tapi belum terpilih ({attempt}/{ROW_CLICK_TRIES})")
    _save_debug(screen)
    return screen


def _scroll_to_top(point):
    screen = screenshot()
    for _ in range(LIST_MAX_SCROLLS * 2 + 2):
        scroll_at(point[0], point[1], -LIST_SCROLL_PIXELS)
        time.sleep(1)
        after = screenshot()
        if _same_screen(screen, after):
            return  # mentok atas
        screen = after


def _save_debug(screen):
    """Simpan layar buat dicek (debug/finder_akunN.png, ditimpa tiap kali)."""
    os.makedirs(DEBUG_DIR, exist_ok=True)
    account = context.account_index()
    path = os.path.join(DEBUG_DIR, f"finder_akun{account}.png" if account else "finder.png")
    cv2.imwrite(path, screen)
    log(f"🖼️ Layar disimpan: {path}")


def _selected(screen, x, y):
    """Bulatan pilihan di kiri gambar raid (x, y = pojok kiri atas gambar di daftar) berwarna biru?"""
    dx, dy, w, h = RADIO_AREA
    x0, y0 = max(0, x + dx), max(0, y + dy)
    crop = screen[y0:y + dy + h, x0:x + dx + w]
    if crop.size == 0:
        return False
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    cyan = (hsv[..., 0] > 80) & (hsv[..., 0] < 100) & (hsv[..., 1] > 80) & (hsv[..., 2] > 150)
    return int(cyan.sum()) >= RADIO_ON_PIXELS


def _press_ok(raid, ok):
    click_box(ok.box)
    time.sleep(1.5)
    log(f"✅ {raid['name']} dipasang di slot Finder")
    return "ok"


def _in_use_near(gray, row_y):
    template = _load_gray(assets.FINDER_IN_USE)
    result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
    ys, _ = np.where(result >= THRESHOLDS[assets.FINDER_IN_USE])
    low, high = row_y + IN_USE_ROW_BAND[0], row_y + IN_USE_ROW_BAND[1]
    return any(low <= y <= high for y in ys)


def _close_all():
    """Tutup popup daftar raid & Set Filters (Close / Cancel sampai tidak ada lagi)."""
    for _ in range(3):
        screen = screenshot()
        match = _find(screen, assets.FATE_BTN_CLOSE)
        if not match:
            return
        click_box(match.box)
        time.sleep(1.2)


# ---------------------------------------------------------------------------
# Bantuan gambar
# ---------------------------------------------------------------------------

_RIVALS = None


def _rivals():
    """{id: gambar gray} semua raid yang punya gambar slot.
    Dipakai bareng semua thread akun → isi dulu sampai lengkap, baru dipasang ke _RIVALS."""
    global _RIVALS
    if _RIVALS is None:
        _RIVALS = {raid["id"]: _load_thumb(raid) for raid in config.raid_list if _thumb_path(raid)}
    return _RIVALS


def _better_rival(area, raid_id, score, same_scale=False):
    """True kalau gambar raid LAIN lebih cocok di area ini (contoh: Belmervolk normal vs Hard)."""
    for rid, template in _rivals().items():
        if rid == raid_id:
            continue
        rival = _score(area, template) if same_scale else _best_scaled(area, template)
        if rival > score:
            return True
    return False


def _best_scaled(area, template):
    best = 0.0
    for scale in SLOT_SCALES:
        resized = cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
        best = max(best, _score(area, resized))
    return best


def _score(area, template):
    if template.shape[0] > area.shape[0] or template.shape[1] > area.shape[1]:
        return 0.0
    return float(cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))[1])


def _match_in(gray, template):
    """(x, y, w, h, skor) posisi terbaik template di gray."""
    if template.shape[0] > gray.shape[0] or template.shape[1] > gray.shape[1]:
        return None
    _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED))
    h, w = template.shape
    return loc[0], loc[1], w, h, float(score)


def _crop(gray, anchor, box, dx=0):
    left, top = anchor
    x, y, w, h = box
    x0, y0 = max(0, left + x + dx), max(0, top + y)
    x1, y1 = min(gray.shape[1], left + x + dx + w), min(gray.shape[0], top + y + h)
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None
    return gray[y0:y1, x0:x1]


def _find(screen, template):
    return match_template(screen, template, threshold=THRESHOLDS[template], return_coords=True,
                          preprocess=False, exact=True)


def _wait_for(template, timeout=WAIT_POPUP):
    end = time.time() + timeout
    while True:
        match = _find(screenshot(), template)
        if match or time.time() >= end:
            return match or None
        time.sleep(0.5)


def _click_until(box, template, tries=POPUP_CLICK_TRIES, wait=POPUP_RETRY_WAIT):
    """Klik box, tunggu popup (template) muncul. Kalau `wait` detik belum muncul → klik lagi.
    Return match popup, atau None kalau sudah `tries` kali klik tetap tidak muncul."""
    for attempt in range(1, tries + 1):
        if attempt > 1:
            log(f"🔁 Popup belum muncul {wait} detik → klik ulang ({attempt}/{tries})")
        click_box(box)
        match = _wait_for(template, timeout=wait)
        if match:
            return match
    return None


def _same_screen(a, b):
    return a.shape == b.shape and float(np.mean(cv2.absdiff(a, b))) < 2.0


_CACHE = {}


def _load_gray(path):
    if path not in _CACHE:
        image = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise FileNotFoundError(f"Template {path} tidak ditemukan.")
        _CACHE[path] = image
    return _CACHE[path]


def _load_thumb(raid):
    """Gambar raid tanpa 3 baris paling bawah: ujung balon "Get extra drops" (event, kadang hilang)
    nempel di situ, jadi jangan ikut dicocokkan."""
    return _load_gray(_thumb_path(raid))[:-THUMB_TRIM]


def _thumb_path(raid):
    if not raid or raid.get("id") is None:
        return None
    path = os.path.join(assets.RAID_THUMB_DIR, f"{raid['id']}.png")
    return path if os.path.exists(path) else None


def _slot_name(slot):
    return ("1st", "2nd", "3rd", "4th")[slot]


def _state():
    return context.state().setdefault("finder_filter", {})
