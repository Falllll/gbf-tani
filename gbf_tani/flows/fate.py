# gbf_tani/flows/fate.py
"""
Fate Episodes otomatis (halaman https://game.granbluefantasy.jp/#quest/fate).

Cara kerja: tiap step() lihat layar sekarang → pencet tombol yang cocok. Tidak ada alur urut,
jadi jumlah chapter (3, 4, 5, ...) dan ada/tidaknya battle tidak masalah.

    Daftar Fate Episodes              → pilih episode teratas yang ikonnya lolos syarat
                                        (Reward / Stats Boost / Skill / Lvl Cap +1), scroll kalau perlu,
                                        lanjut ke halaman berikutnya (▶) kalau halaman ini tidak ada
    Popup "no battle" / "Use .. AP"   → OK
    Halaman cerita                    → SKIP emas
    Popup Summary                     → Skip biru
    Select a Summon                   → summon paling atas
    Konfirmasi party + tombol Auto Select (pakai party sendiri)
                                      → Auto Select → Add → OK → OK
    Popup lain dengan tombol OK       → OK (Quest Details, konfirmasi party, ...)
    Battle, Auto belum nyala          → klik Auto (diulang sampai nyala)
    Battle, tombol Attack hilang      → Reload (bukan Back)
    Party wipe (4 slot EMPTY)         → episode dicatat "perlu manual", tidak dicoba lagi sesi ini
    "Continue playing?"               → OK
    QUEST RESULTS                     → balik ke halaman fate
    Completion Loot                   → OK → balik ke halaman fate
    Halaman terakhir habis            → step() return False → akun ini selesai

Daftar per halaman: episode yang selesai hilang dari daftar, dan halaman fate selalu mulai dari
halaman 1. Halaman sebelum episode terakhir yang ketemu pasti tidak punya episode yang lolos,
jadi bot langsung loncat ke halaman itu (scroll ke bawah → ▶) tanpa ngecek ulang.

Balik ke halaman fate = click_bookmark(): background buka FATE_URL, mode biasa klik bookmark R
(jadi bookmark R harus diarahkan ke halaman fate).
"""
import os
import time

import cv2
import numpy as np

from gbf_tani import assets, context, session
from gbf_tani.config import BASE_DIR, FATE_URL
from gbf_tani.game.buttons import click_bookmark, click_ok_button
from gbf_tani.game.popups import check_captcha
from gbf_tani.log import log
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import find_raw, match_template
from gbf_tani.vision.mouse import click_box, click_image, scroll_at

MANUAL_DIR = os.path.join(BASE_DIR, "fate_manual")  # gambar judul episode yang perlu dikerjain manual

# Skor minimal (grayscale mentah). Diuji di screenshot asli: yang benar 0.93–1.00, yang salah ≤ 0.81.
TEXT_THRESHOLD = 0.9
ICON_THRESHOLD = 0.8
OK_THRESHOLD = 0.85
AUTO_OFF_THRESHOLD = 0.8      # tombol Auto yang BELUM nyala (raw); setelah nyala warnanya berubah → tidak cocok
ATTACK_THRESHOLD = 0.5        # preprocess, sama seperti full auto
WIPE_THRESHOLD = 0.85         # party fate cuma 3 orang → 1 slot EMPTY selalu ada (skor ±0.74), wipe = 4 EMPTY

# Kotak relatif ke titik tengah ikon episode (left, top, width, height) — diukur dari screenshot Medium
CARD_CLICK = (-210, -20, 140, 35)   # badan kartu (AP & Completed), bukan tombol (i)
CARD_TITLE = (-235, -58, 210, 24)   # judul episode, buat mengenali episode yang sama
# Kartu summon pertama, relatif ke pojok kiri atas teks "Choose a Summon"
FIRST_SUMMON = (40, 185, 190, 45)

MAX_SCROLLS = 15             # batas scroll per halaman
MAX_PAGES = 200              # pengaman jumlah halaman
SCROLL_PIXELS = 360          # 3 notch mouse wheel
JUMP_PIXELS = 6000           # scroll sekali jalan ke paling bawah / paling atas
NEXT_THRESHOLD = 0.85        # tombol ▶ (skor salah ≤ 0.68)
SAME_SCREEN_DIFF = 2.0       # rata-rata beda pixel < ini → scroll mentok
MAX_PICKS_PER_EPISODE = 12   # pengaman: episode yang sama dipilih terus (chapter banyak pun < 12)
BATTLE_GRACE = 60            # detik: layar tak dikenal setelah battle = animasi turn, bukan nyasar
RELOAD_EVERY = 15            # detik: jarak minimal antar reload saat nunggu turn
UNKNOWN_LIMIT = 20           # layar tak dikenal berturut-turut → balik ke halaman fate
TITLE_SAME = 0.9             # skor kemiripan judul = episode yang sama


def step():
    """Satu langkah. Return False kalau semua episode yang boleh dikerjain sudah habis."""
    st = _state()
    screen = screenshot()

    if check_captcha(screen):
        session.stop_for_captcha()

    for handler in (_quest_results, _completion_loot, _popups, _skip, _party_wipe, _battle,
                    _auto_select_add, _auto_select, _other_ok, _select_summon):
        if handler(screen, st):
            st["unknown"] = 0
            st["known_once"] = True
            return True

    if _seen(screen, assets.FATE_HEADER):
        st["unknown"] = 0
        st["known_once"] = True
        return _pick_episode(st)

    _unknown(st)
    return True


# ---------------------------------------------------------------------------
# Handler layar
# ---------------------------------------------------------------------------

def _quest_results(screen, st):
    if not _seen(screen, assets.FATE_QUEST_RESULTS):
        return False
    log(f"✅ Chapter selesai (Quest Results) → balik ke halaman fate · 🔁 Run ke-{session.add_run()} selesai")
    _back_to_fate(st)
    return True


def _completion_loot(screen, st):
    if not _seen(screen, assets.FATE_COMPLETION_LOOT):
        return False
    log(f"🎁 Completion Loot → OK, balik ke halaman fate · 🔁 Run ke-{session.add_run()} selesai")
    click_ok_button()
    time.sleep(1.5)
    _back_to_fate(st)
    return True


def _popups(screen, st):
    for template, text in ((assets.FATE_POPUP_CONTINUE, "Continue playing?"),
                           (assets.FATE_POPUP_NO_BATTLE, "Chapter tanpa battle"),
                           (assets.FATE_POPUP_USE_AP, "Chapter pakai AP (ada battle)")):
        if _seen(screen, template):
            if _click_ok_if_any(screen, text):
                return True
    return False


def _skip(screen, st):
    # Summary dicek dulu: tombol SKIP emas masih kelihatan (redup) di belakang popup Summary
    for template, text in ((assets.FATE_SKIP_SUMMARY, "⏭️ Skip (Summary)"),
                           (assets.FATE_SKIP_STORY, "⏭️ SKIP cerita")):
        if _seen(screen, template):
            log(text)
            click_image(template, threshold=TEXT_THRESHOLD)
            time.sleep(1.5)
            return True
    return False


def _party_wipe(screen, st):
    if not match_template(screen, assets.PAGE_PARTY_WIPED_EMPTY, threshold=WIPE_THRESHOLD, preprocess=False):
        return False
    title = st.get("current")
    if title is not None:
        st.setdefault("manual", []).append(title)
        path = _save_manual(title, len(st["manual"]))
        log(f"💀 Kalah di battle fate → episode ini perlu dikerjain manual (gambar judul: {path}). "
            "Tidak dicoba lagi sesi ini.")
    else:
        log("💀 Kalah di battle fate → balik ke halaman fate")
    st["current"] = None
    _back_to_fate(st)
    return True


def _battle(screen, st):
    auto_off = match_template(screen, assets.BTN_AUTO, threshold=AUTO_OFF_THRESHOLD, preprocess=False)
    attack = match_template(screen, assets.BTN_ATTACK, threshold=ATTACK_THRESHOLD, preprocess=True)
    if not (auto_off or attack):
        return False

    st["battle_at"] = time.time()
    st["reload_at"] = 0  # turn baru → begitu Attack hilang boleh langsung reload
    if auto_off:
        st["auto_clicks"] = st.get("auto_clicks", 0) + 1
        log(f"⚔️ Battle → klik Auto (percobaan {st['auto_clicks']})")
        click_image(assets.BTN_AUTO, threshold=AUTO_OFF_THRESHOLD)
        time.sleep(1.5)
    else:
        st["auto_clicks"] = 0
        time.sleep(0.5)  # Auto sudah nyala, nunggu tombol Attack hilang
    return True


def _auto_select(screen, st):
    """Konfirmasi party (episode pakai party sendiri) → Auto Select dulu, sekali per party, baru OK."""
    if st.get("auto_selected") or not _seen(screen, assets.FATE_AUTO_SELECT):
        return False
    log("🧩 Party sendiri → Auto Select")
    click_image(assets.FATE_AUTO_SELECT, threshold=TEXT_THRESHOLD)
    st["auto_selected"] = True
    time.sleep(1.5)
    return True


def _auto_select_add(screen, st):
    if not _seen(screen, assets.FATE_AUTO_SELECT_ADD):
        return False
    log("🧩 Auto Select → Add")
    click_image(assets.FATE_AUTO_SELECT_ADD, threshold=TEXT_THRESHOLD)
    time.sleep(1.5)
    return True


def _other_ok(screen, st):
    """Popup lain yang cuma butuh OK: Quest Details, konfirmasi party setelah pilih summon, dll."""
    return _click_ok_if_any(screen, "Popup")


def _select_summon(screen, st):
    anchor = match_template(screen, assets.FATE_SELECT_SUMMON, threshold=TEXT_THRESHOLD,
                            return_coords=True, preprocess=False)
    if not anchor:
        return False
    left, top = anchor.box[0], anchor.box[1]
    dx, dy, w, h = FIRST_SUMMON
    log("🐉 Select a Summon → pilih summon paling atas")
    st["auto_selected"] = False  # party baru → Auto Select boleh lagi (kalau party sendiri)
    click_box((left + dx, top + dy, w, h))
    time.sleep(2)
    return True


def _unknown(st):
    """Layar tidak dikenal: animasi battle (→ reload), loading (→ tunggu), atau nyasar (→ halaman fate)."""
    if time.time() - st.get("battle_at", 0) < BATTLE_GRACE:
        # Tombol Attack hilang = turn sedang jalan → reload (bukan back) biar animasinya kelewat
        if time.time() - st.get("reload_at", 0) > RELOAD_EVERY:
            time.sleep(1)
            if click_image(assets.BTN_RELOAD, threshold=0.7):
                log("🔄 Tombol Attack hilang → reload")
                st["reload_at"] = time.time()
                time.sleep(2)
                return
        time.sleep(1)
        return

    st["unknown"] = st.get("unknown", 0) + 1
    # Baru start dan layarnya bukan bagian fate → langsung ke halaman fate, tidak usah nunggu lama
    limit = UNKNOWN_LIMIT if st.get("known_once") else 3
    if st["unknown"] >= limit:
        log("❓ Layar tidak dikenali terlalu lama → balik ke halaman fate")
        _back_to_fate(st)
        return
    time.sleep(1)


# ---------------------------------------------------------------------------
# Pilih episode di daftar
# ---------------------------------------------------------------------------

def _pick_episode(st):
    """
    Cari kartu teratas yang ikonnya lolos syarat: scroll ke bawah, lalu halaman berikutnya (▶).
    Halaman fate selalu mulai dari halaman 1 → loncat dulu ke halaman tempat episode terakhir ketemu.
    """
    anchor = _scroll_anchor(screenshot())
    if anchor is None:
        return True  # judul hilang (halaman berubah) → step berikutnya cek ulang

    page = 1
    jump_to = st.get("page", 1)
    if jump_to > 1:
        log(f"⏩ Loncat ke halaman {jump_to} (halaman sebelumnya tidak ada episode yang lolos)")
    while page < jump_to:
        if not _next_page(anchor):
            break
        page += 1

    while page <= MAX_PAGES:
        found = _scan_page(st, anchor)
        if found is not None:
            center, title = found
            st["page"] = page
            _remember_pick(st, title)
            dx, dy, w, h = CARD_CLICK
            log(f"📖 Buka fate episode berikutnya (halaman {page})")
            click_box((center[0] + dx, center[1] + dy, w, h))
            time.sleep(2)
            return True
        if not _next_page(anchor, at_bottom=True):
            break  # halaman terakhir
        page += 1

    st["page"] = 1
    _finish(st)
    return False


def _scan_page(st, anchor):
    """Cek halaman ini dari atas ke bawah. Return (titik tengah ikon, judul) atau None."""
    screen = screenshot()
    for _ in range(MAX_SCROLLS + 1):
        candidate = _first_candidate(screen, st)
        if candidate is not None:
            return candidate
        scroll_at(anchor[0], anchor[1], SCROLL_PIXELS)
        time.sleep(1)
        after = screenshot()
        if _same_screen(screen, after):
            return None  # mentok bawah
        screen = after
    return None


def _next_page(anchor, at_bottom=False):
    """Scroll ke bawah, klik ▶, balik ke atas. False kalau tidak ada halaman berikutnya."""
    if not at_bottom:
        scroll_at(anchor[0], anchor[1], JUMP_PIXELS)
        time.sleep(1)
    before = screenshot()
    match = match_template(before, assets.FATE_NEXT_PAGE, threshold=NEXT_THRESHOLD,
                           return_coords=True, preprocess=False)
    if not match:
        return False
    click_box(match.box)
    time.sleep(2)
    if _same_screen(before, screenshot()):
        return False  # ▶ diklik tapi halamannya tetap → sudah halaman terakhir
    scroll_at(anchor[0], anchor[1], -JUMP_PIXELS)
    time.sleep(1)
    return True


def _first_candidate(screen, st):
    """(titik tengah ikon, gambar judul) kartu teratas yang boleh dikerjain, atau None."""
    gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
    bottom = _nav_top(screen) or gray.shape[0]
    found = []
    for path in assets.FATE_ICONS:
        template = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if template is None:
            raise FileNotFoundError(f"Template {path} tidak ditemukan.")
        th, tw = template.shape
        result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        for y, x in zip(*np.where(result >= ICON_THRESHOLD)):
            found.append((int(y) + th // 2, int(x) + tw // 2))

    taken = []
    for cy, cx in sorted(found):
        if any(abs(cy - ty) < 40 for ty, _ in taken):
            continue  # titik lain dari ikon yang sama
        taken.append((cy, cx))
        if cy + 40 > bottom or cy + CARD_TITLE[1] < 0:
            continue  # kartu ketutup menu bawah / kepotong di atas
        title = _crop(gray, cx, cy, CARD_TITLE)
        if title is None or _is_skipped(st, title):
            continue
        return (cx, cy), title
    return None


def _remember_pick(st, title):
    picks = st.setdefault("picks", [])
    for entry in picks:
        if _same_title(entry[0], title):
            entry[1] += 1
            if entry[1] > MAX_PICKS_PER_EPISODE:
                log(f"⚠️ Episode yang sama sudah dibuka {MAX_PICKS_PER_EPISODE}x → dilewati sesi ini")
                st.setdefault("manual", []).append(title)
                _save_manual(title, len(st["manual"]))
            st["current"] = title
            return
    picks.append([title, 1])
    st["current"] = title


def _is_skipped(st, title):
    return any(_same_title(t, title) for t in st.get("manual", []))


def _same_title(a, b):
    if a.shape != b.shape:
        return False
    return cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0][0] >= TITLE_SAME


def _finish(st):
    manual = st.get("manual", [])
    log("✅ Fate episode yang bisa dikerjain sudah habis → akun ini selesai")
    if manual:
        log(f"⚠️ Perlu dikerjain manual: {len(manual)} episode (gambar judulnya di folder {MANUAL_DIR})")


# ---------------------------------------------------------------------------
# Bantuan
# ---------------------------------------------------------------------------

def _state():
    st = context.state()
    return st.setdefault("fate", {})


def _seen(screen, template):
    return match_template(screen, template, threshold=TEXT_THRESHOLD, preprocess=False)


def _click_ok_if_any(screen, text):
    if not match_template(screen, assets.BTN_OK, threshold=OK_THRESHOLD, preprocess=False):
        return False
    log(f"👌 {text} → OK")
    click_ok_button()
    time.sleep(1.5)
    return True


def _back_to_fate(st):
    st["battle_at"] = 0
    st["auto_selected"] = False
    st["unknown"] = 0
    time.sleep(1)
    click_bookmark()
    time.sleep(3)


def _scroll_anchor(screen):
    """Titik buat scroll: tengah judul 'Fate Episodes' digeser ke bawah (di atas daftar)."""
    match = match_template(screen, assets.FATE_HEADER, threshold=TEXT_THRESHOLD,
                           return_coords=True, preprocess=False)
    if not match:
        return None
    return match.x, match.y + 400  # tetap di dalam halaman game walau sudah di-scroll


def _nav_top(screen):
    """Batas atas menu bawah (Back / Reload / Home) — kartu di bawahnya tidak boleh diklik."""
    match = match_template(screen, assets.BTN_BACK, threshold=0.9, return_coords=True, preprocess=False)
    return match.box[1] if match else None


def _same_screen(a, b):
    if a.shape != b.shape:
        return False
    return float(np.mean(cv2.absdiff(a, b))) < SAME_SCREEN_DIFF


def _crop(gray, cx, cy, box):
    dx, dy, w, h = box
    x, y = cx + dx, cy + dy
    if x < 0 or y < 0 or x + w > gray.shape[1] or y + h > gray.shape[0]:
        return None
    return gray[y:y + h, x:x + w].copy()


def _save_manual(title, number):
    os.makedirs(MANUAL_DIR, exist_ok=True)
    account = context.account_index()
    name = f"akun{account}_episode{number}.png" if account else f"episode{number}.png"
    path = os.path.join(MANUAL_DIR, name)
    cv2.imwrite(path, title)
    return path
