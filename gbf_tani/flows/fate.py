# gbf_tani/flows/fate.py
"""
Fate Episodes otomatis (halaman https://game.granbluefantasy.jp/#quest/fate).

Cara kerja: tiap step() lihat layar sekarang → pencet tombol yang cocok. Tidak ada alur urut,
jadi jumlah chapter (3, 4, 5, ...) dan ada/tidaknya battle tidak masalah.

    Daftar Fate Episodes              → pilih episode teratas yang ikonnya lolos syarat
                                        (Reward / Stats Boost / Skill / Lvl Cap +1), scroll kalau perlu,
                                        lanjut ke halaman 2, 3, ... (tombol nomor, maksimal halaman 5)
    Popup "no battle" / "Use .. AP"   → OK
    Halaman cerita                    → SKIP emas
    Popup Summary (View Script | Skip) → Skip biru
    Select a Summon                   → summon paling atas
    Konfirmasi party + tombol Auto Select (pakai party sendiri)
                                      → Auto Select → Add → OK → OK
    Popup lain dengan tombol OK       → OK (Quest Details, konfirmasi party, ...)
    Battle, Auto belum nyala          → klik Auto (diulang sampai nyala)
    Battle, tombol Attack hilang      → Reload (bukan Back)
    Party wipe (4 slot EMPTY)         → episode dicatat "perlu manual", tidak dicoba lagi sesi ini
    Popup "... following side story"  → ada "Spoil Me": centang → Play (lanjut seperti biasa)
                                        tidak ada: Close, episode dicatat "perlu manual"
    "Continue playing?"               → OK
    QUEST RESULTS                     → balik ke halaman fate
    Completion Loot                   → OK → balik ke halaman fate
    Halaman 5 / halaman terakhir habis → step() return False → akun ini selesai

Daftar per halaman: episode yang selesai hilang dari daftar, dan halaman fate selalu mulai dari
halaman 1. Halaman sebelum episode terakhir yang ketemu pasti tidak punya episode yang lolos,
jadi bot langsung loncat ke halaman itu (scroll ke bawah → tombol nomor) tanpa ngecek ulang.
Cukup sampai halaman 5: episode di halaman 6+ geser naik sendiri waktu yang depan selesai.

Balik ke halaman fate = click_bookmark(): background buka FATE_URL, mode biasa klik bookmark R
(jadi bookmark R harus diarahkan ke halaman fate).
"""
import os
import time

import cv2
import numpy as np

from gbf_tani import assets, context, session
from gbf_tani.config import BASE_DIR
from gbf_tani.game.buttons import click_bookmark
from gbf_tani.game.popups import check_captcha
from gbf_tani.log import log
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box, scroll_at

MANUAL_DIR = os.path.join(BASE_DIR, "fate_manual")  # gambar judul episode yang perlu dikerjain manual
DEBUG_DIR = os.path.join(BASE_DIR, "debug")         # layar yang tidak dikenali

# Batas skor (grayscale mentah) per gambar, dipakai apa adanya (exact). Diukur dari 22+ screenshot
# asli: skor yang benar 0.98–1.00, di browser akun 3 turun sampai 0.83. Batas dipasang sedikit di atas
# skor SALAH tertinggi (angka di komentar), jangan mepet ke 0.9 — nanti layar yang benar ke-skip.
# Urutan handler di step() juga menjaga: popup yang mirip sudah ditangani lebih dulu.
THRESHOLDS = {
    assets.FATE_HEADER: 0.7,             # salah tertinggi 0.51
    assets.FATE_POPUP_NO_BATTLE: 0.7,    # 0.55
    assets.FATE_POPUP_USE_AP: 0.7,       # 0.57
    assets.FATE_POPUP_CONTINUE: 0.7,     # 0.58
    assets.FATE_QUEST_RESULTS: 0.6,      # 0.23
    assets.FATE_COMPLETION_LOOT: 0.65,   # 0.47
    assets.FATE_SELECT_SUMMON: 0.72,     # 0.59
    assets.FATE_AUTO_SELECT: 0.65,       # 0.42
    assets.FATE_AUTO_SELECT_ADD: 0.78,   # 0.76 (popup OK/Cancel — sudah ditangani duluan)
    assets.FATE_SUMMARY_BUTTONS: 0.75,   # 0.76 (popup OK/Cancel — sudah ditangani duluan)
    assets.FATE_SKIP_STORY: 0.76,        # 0.74 (popup & Quest Results — sudah ditangani duluan)
    **{path: 0.8 for path in assets.FATE_PAGE_BUTTONS.values()},  # salah 0.67, angka lain 0.76 (dicek terpisah)
    assets.FATE_POPUP_SIDE_STORY: 0.7,   # 0.54
    assets.FATE_BTN_CLOSE: 0.8,          # 0.69
    assets.FATE_SPOIL_ME: 0.7,           # 0.51
    assets.FATE_BTN_PLAY: 0.75,          # 0.81 di popup Summary — cuma dicari kalau ada "Spoil Me"
    assets.BTN_OK: 0.8,                  # 0.76 (halaman summon — dicek duluan)
    assets.BTN_AUTO: 0.7,                # Auto yang sudah nyala: 0.51
    assets.BTN_RELOAD: 0.7,
    assets.BTN_BACK: 0.8,
    assets.PAGE_PARTY_WIPED_EMPTY: 0.9,  # benar 0.95; layar gelap / loading 0.83, party 3 orang + 1 EMPTY 0.74
}
ICON_THRESHOLD = 0.75                    # ikon reward, salah tertinggi 0.50
ATTACK_THRESHOLD = 0.5                   # preprocess, sama seperti full auto
# Tombol Summary: popup "View Script | Skip" → klik bagian kanan (Skip)
# Kotak centang "Spoil Me", relatif ke pojok kiri atas teks "Spoil Me"
SPOIL_CHECKBOX = (-57, -3, 22, 22)
PLAY_ENABLED_SATURATION = 50  # Play biru ±107, abu-abu ±13 (grayscale-nya sama-sama cocok 0.93+)
SPOIL_MAX_TRIES = 4
SUMMARY_SKIP = (200, 4, 130, 24)

# Kotak relatif ke titik tengah ikon episode (left, top, width, height) — diukur dari screenshot Medium
CARD_CLICK = (-210, -20, 140, 35)   # badan kartu (AP & Completed), bukan tombol (i)
CARD_TITLE = (-235, -58, 210, 24)   # judul episode, buat mengenali episode yang sama
# Kartu summon pertama, relatif ke pojok kiri atas teks "Choose a Summon"
FIRST_SUMMON = (40, 185, 190, 45)

MAX_SCROLLS = 15             # batas scroll per halaman
MAX_PAGE = 5                 # cukup sampai halaman 5 (tombol nomor 1–5 tanpa geser ▶)
PAGE_MARGIN = 0.05           # tombol nomor: skor angka yang dicari harus lebih tinggi dari angka lain
SCROLL_PIXELS = 360          # 3 notch mouse wheel
JUMP_PIXELS = 6000           # scroll sekali jalan ke paling bawah / paling atas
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

    # Urutan penting: yang lebih spesifik dulu (popup di atas halaman lain), SKIP cerita paling akhir
    for handler in (_quest_results, _completion_loot, _side_story, _popups, _auto_select_add, _summary,
                    _select_summon, _party_wipe, _battle, _auto_select, _other_ok, _story_skip):
        if handler(screen, st):
            st["unknown"] = 0
            st["known_once"] = True
            return True

    if _find(screen, assets.FATE_HEADER):
        st["unknown"] = 0
        st["known_once"] = True
        return _pick_episode(st)

    _unknown(st)
    return True


# ---------------------------------------------------------------------------
# Handler layar
# ---------------------------------------------------------------------------

def _quest_results(screen, st):
    if not _find(screen, assets.FATE_QUEST_RESULTS):
        return False
    log(f"✅ Chapter selesai (Quest Results) → balik ke halaman fate · 🔁 Run ke-{session.add_run()} selesai")
    _back_to_fate(st)
    return True


def _completion_loot(screen, st):
    if not _find(screen, assets.FATE_COMPLETION_LOOT):
        return False
    log(f"🎁 Completion Loot → OK, balik ke halaman fate · 🔁 Run ke-{session.add_run()} selesai")
    _click_ok(screen)
    time.sleep(1.5)
    _back_to_fate(st)
    return True


def _side_story(screen, st):
    """
    Episode ini butuh side story tertentu. Ada pilihan "Spoil Me" → centang lalu Play (episode jalan
    seperti biasa). Tidak ada → Close, lewati (dikerjain orangnya sendiri).
    """
    if not _find(screen, assets.FATE_POPUP_SIDE_STORY):
        return False
    spoil = _find(screen, assets.FATE_SPOIL_ME)
    if spoil and st.get("spoil_tries", 0) < SPOIL_MAX_TRIES:
        play = _find(screen, assets.FATE_BTN_PLAY)
        if play and _saturation(screen, play.box) > PLAY_ENABLED_SATURATION:
            log("▶️ Spoil Me sudah dicentang → Play")
            click_box(play.box)
            st["spoil_tries"] = 0
        else:
            st["spoil_tries"] = st.get("spoil_tries", 0) + 1
            log("☑️ Episode butuh side story → centang Spoil Me")
            dx, dy, w, h = SPOIL_CHECKBOX
            click_box((spoil.box[0] + dx, spoil.box[1] + dy, w, h))
        time.sleep(1.5)
        return True
    st["spoil_tries"] = 0
    _mark_manual(st, "📕 Episode ini butuh side story dulu → dilewati, kerjain manual")
    _click(screen, assets.FATE_BTN_CLOSE)
    time.sleep(1)
    # Setelah Close daftarnya masih ke-scroll → judul "Fate Episodes" tidak kelihatan → bot tidak
    # kenal layarnya. Scroll balik ke paling atas (buka ulang URL yang sama tidak me-reload halaman).
    _scroll_to_top(st)
    return True


def _popups(screen, st):
    for template, text in ((assets.FATE_POPUP_CONTINUE, "Continue playing?"),
                           (assets.FATE_POPUP_NO_BATTLE, "Chapter tanpa battle"),
                           (assets.FATE_POPUP_USE_AP, "Chapter pakai AP (ada battle)")):
        if _find(screen, template) and _click_ok_if_any(screen, text):
            return True
    return False


def _summary(screen, st):
    """Popup Summary (tombol SKIP emas masih kelihatan redup di belakangnya) → Skip biru."""
    match = _find(screen, assets.FATE_SUMMARY_BUTTONS)
    if not match:
        return False
    left, top = match.box[0], match.box[1]
    dx, dy, w, h = SUMMARY_SKIP
    log("⏭️ Skip (Summary)")
    click_box((left + dx, top + dy, w, h))
    time.sleep(1.5)
    return True


def _story_skip(screen, st):
    if not _click(screen, assets.FATE_SKIP_STORY):
        return False
    log("⏭️ SKIP cerita")
    time.sleep(1.5)
    return True


def _party_wipe(screen, st):
    # Cuma dicek kalau barusan battle: halaman cerita yang gelap bisa mirip slot EMPTY (skor 0.8+)
    if time.time() - st.get("battle_at", 0) > BATTLE_GRACE:
        return False
    if not _find(screen, assets.PAGE_PARTY_WIPED_EMPTY):
        return False
    _mark_manual(st, "💀 Kalah di battle fate → episode ini perlu dikerjain manual")
    _back_to_fate(st)
    return True


def _mark_manual(st, text):
    """Episode yang lagi dibuka masuk daftar "perlu manual": tidak dipilih lagi sesi ini."""
    title = st.get("current")
    if title is None:
        log(text)
        return
    st.setdefault("manual", []).append(title)
    path = _save_manual(title, len(st["manual"]))
    log(f"{text} (gambar judul: {path}). Tidak dicoba lagi sesi ini.")
    st["current"] = None


def _battle(screen, st):
    auto_off = _find(screen, assets.BTN_AUTO)
    attack = match_template(screen, assets.BTN_ATTACK, threshold=ATTACK_THRESHOLD, preprocess=True)
    if not (auto_off or attack):
        return False

    st["battle_at"] = time.time()
    st["reload_at"] = 0  # turn baru → begitu Attack hilang boleh langsung reload
    if auto_off:
        st["auto_clicks"] = st.get("auto_clicks", 0) + 1
        log(f"⚔️ Battle → klik Auto (percobaan {st['auto_clicks']})")
        click_box(auto_off.box)
        time.sleep(1.5)
    else:
        st["auto_clicks"] = 0
        time.sleep(0.5)  # Auto sudah nyala, nunggu tombol Attack hilang
    return True


def _auto_select(screen, st):
    """Konfirmasi party (episode pakai party sendiri) → Auto Select dulu, sekali per party, baru OK."""
    if st.get("auto_selected") or not _click(screen, assets.FATE_AUTO_SELECT):
        return False
    log("🧩 Party sendiri → Auto Select")
    st["auto_selected"] = True
    time.sleep(1.5)
    return True


def _auto_select_add(screen, st):
    if not _click(screen, assets.FATE_AUTO_SELECT_ADD):
        return False
    log("🧩 Auto Select → Add")
    time.sleep(1.5)
    return True


def _other_ok(screen, st):
    """Popup lain yang cuma butuh OK: Quest Details, konfirmasi party setelah pilih summon, dll."""
    return _click_ok_if_any(screen, "Popup")


def _select_summon(screen, st):
    anchor = _find(screen, assets.FATE_SELECT_SUMMON)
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
            if _click(screenshot(), assets.BTN_RELOAD):
                log("🔄 Tombol Attack hilang → reload")
                st["reload_at"] = time.time()
                time.sleep(2)
                return
        time.sleep(1)
        return

    st["unknown"] = st.get("unknown", 0) + 1
    if st["unknown"] == 3:
        _scroll_to_top(st)  # mungkin daftar fate yang masih ke-scroll (judulnya tidak kelihatan)
    # Baru start dan layarnya bukan bagian fate → langsung ke halaman fate, tidak usah nunggu lama
    limit = UNKNOWN_LIMIT if st.get("known_once") else 3
    if st["unknown"] >= limit:
        path = _save_debug(screenshot())
        log(f"❓ Layar tidak dikenali terlalu lama → balik ke halaman fate (screenshot: {path})")
        _back_to_fate(st)
        return
    time.sleep(1)


# ---------------------------------------------------------------------------
# Pilih episode di daftar
# ---------------------------------------------------------------------------

def _pick_episode(st):
    """
    Cari kartu teratas yang ikonnya lolos syarat: scroll ke bawah, lalu halaman 2, 3, ... (maks. 5).
    Halaman fate selalu mulai dari halaman 1 → loncat dulu ke halaman tempat episode terakhir ketemu.
    """
    anchor = _scroll_anchor(screenshot())
    if anchor is None:
        return True  # judul hilang (halaman berubah) → step berikutnya cek ulang
    st["anchor"] = anchor

    page = 1
    target = st.get("page", 1)
    if target > 1:
        if _go_to_page(anchor, target):
            log(f"⏩ Loncat ke halaman {target} (halaman sebelumnya tidak ada episode yang lolos)")
            page = target
        else:
            log(f"⏩ Halaman {target} tidak ada lagi → mulai dari halaman 1")

    while True:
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
        if page >= MAX_PAGE:
            log(f"📄 Sudah sampai halaman {MAX_PAGE}, tidak ada episode yang lolos")
            break
        if not _go_to_page(anchor, page + 1, at_bottom=True):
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


def _go_to_page(anchor, number, at_bottom=False):
    """Scroll ke bawah, klik tombol nomor halaman, balik ke atas. False kalau tombolnya tidak ada."""
    if not at_bottom:
        scroll_at(anchor[0], anchor[1], JUMP_PIXELS)
        time.sleep(1)
    before = screenshot()
    button = _page_button(before, number)
    if button is None:
        scroll_at(anchor[0], anchor[1], -JUMP_PIXELS)
        time.sleep(1)
        return False
    click_box(button.box)
    time.sleep(2)
    if _same_screen(before, screenshot()):
        return False  # tombol diklik tapi halamannya tetap
    scroll_at(anchor[0], anchor[1], -JUMP_PIXELS)
    time.sleep(1)
    return True


def _page_button(screen, number):
    """
    Tombol nomor halaman. Angka mirip satu sama lain (skor silang ±0.76), jadi di titik yang ketemu
    angka yang dicari harus menang dari angka lain, bukan cuma lewat batas.
    """
    path = assets.FATE_PAGE_BUTTONS.get(number)
    if path is None:
        return None
    match = _find(screen, path)
    if not match:
        return None
    left, top, w, h = match.box
    patch = cv2.cvtColor(screen[top:top + h, left:left + w], cv2.COLOR_BGR2GRAY)
    for other, other_path in assets.FATE_PAGE_BUTTONS.items():
        if other == number:
            continue
        template = cv2.imread(other_path, cv2.IMREAD_GRAYSCALE)
        if template.shape != patch.shape:
            continue
        score = cv2.matchTemplate(patch, template, cv2.TM_CCOEFF_NORMED)[0][0]
        if score > match.score - PAGE_MARGIN:
            return None
    return match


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


def _find(screen, template):
    """Match (grayscale mentah) dengan batas dari THRESHOLDS, atau False."""
    return match_template(screen, template, threshold=THRESHOLDS[template], return_coords=True,
                          preprocess=False, exact=True)


def _click(screen, template):
    """Klik template kalau ada di screen (titik acak di tengah kotaknya). Return True kalau diklik."""
    match = _find(screen, template)
    if not match:
        return False
    click_box(match.box)
    return True


def _saturation(screen, box):
    """Rata-rata saturasi warna di kotak (tombol biru tinggi, abu-abu rendah)."""
    left, top, w, h = box
    hsv = cv2.cvtColor(screen[top:top + h, left:left + w], cv2.COLOR_BGR2HSV)
    return float(hsv[..., 1].mean())


def _click_ok(screen):
    """
    Klik tombol OK yang PALING ATAS. Popup (Quest Details, "You used auto select", ...) muncul di
    atas layar konfirmasi party yang juga punya OK di bawah — OK bawah itu redup tapi skornya tetap
    tinggi (0.99), dan kalau itu yang diklik, kena lapisan popup → tidak terjadi apa-apa → macet.
    """
    template = cv2.imread(assets.BTN_OK, cv2.IMREAD_GRAYSCALE)
    gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
    result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(result >= THRESHOLDS[assets.BTN_OK])
    if len(ys) == 0:
        return False
    top = int(ys.min())
    row = [(float(result[y, x]), int(x), int(y)) for y, x in zip(ys, xs) if y - top < 10]
    _, x, y = max(row)  # skor terbaik di baris OK paling atas
    th, tw = template.shape
    click_box((x, y, tw, th))
    return True


def _click_ok_if_any(screen, text):
    if not _click_ok(screen):
        return False
    log(f"👌 {text} → OK")
    time.sleep(1.5)
    return True


def _back_to_fate(st):
    st["battle_at"] = 0
    st["auto_selected"] = False
    st["unknown"] = 0
    time.sleep(1)
    click_bookmark()
    time.sleep(3)


def _scroll_to_top(st):
    """Scroll daftar ke paling atas pakai titik scroll terakhir (judul ikut kelihatan lagi)."""
    anchor = st.get("anchor")
    if anchor is None:
        return
    scroll_at(anchor[0], anchor[1], -JUMP_PIXELS)
    time.sleep(1)


def _scroll_anchor(screen):
    """Titik buat scroll: tengah judul 'Fate Episodes' digeser ke bawah (di atas daftar)."""
    match = _find(screen, assets.FATE_HEADER)
    if not match:
        return None
    return match.x, match.y + 400  # tetap di dalam halaman game walau sudah di-scroll


def _nav_top(screen):
    """Batas atas menu bawah (Back / Reload / Home) — kartu di bawahnya tidak boleh diklik."""
    match = _find(screen, assets.BTN_BACK)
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


def _save_debug(screen):
    """Simpan layar yang tidak dikenali (ditimpa tiap kali) buat dicek."""
    os.makedirs(DEBUG_DIR, exist_ok=True)
    account = context.account_index()
    path = os.path.join(DEBUG_DIR, f"fate_unknown_akun{account}.png" if account else "fate_unknown.png")
    cv2.imwrite(path, screen)
    return path


def _save_manual(title, number):
    os.makedirs(MANUAL_DIR, exist_ok=True)
    account = context.account_index()
    name = f"akun{account}_episode{number}.png" if account else f"episode{number}.png"
    path = os.path.join(MANUAL_DIR, name)
    cv2.imwrite(path, title)
    return path
