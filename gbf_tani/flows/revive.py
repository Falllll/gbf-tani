# gbf_tani/flows/revive.py
"""
Party wipe → revive (dipakai full auto saja).

    4 slot EMPTY / tips wipe → klik Reload (atau Back) → game nawarin salah satu:
        Salute → OK → OK → Reload
        Rejoin → OK → Reload
    Tidak muncul dua-duanya → sudah tidak bisa revive (caller balik ke bookmark).
    Setelah reload party masih wipe → revive gagal (contoh: tombol Rejoin muncul tapi raid
    itu sebenarnya sudah tidak bisa revive) → caller balik ke bookmark, tidak mengulang terus.

Tidak ada batas revive per battle: bot terus revive selama game masih nawarin
(beberapa raid memang cuma bisa sekali).

TODO (GW): revive saat Guild War minta pilih salah satu dari 2 item → perlu langkah tambahan.
"""
import time

from gbf_tani import assets, config, session
from gbf_tani.game.buttons import click_ok_button
from gbf_tani.game.popups import check_captcha
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_any, match_template
from gbf_tani.vision.mouse import click_image
from gbf_tani.log import log

# Skor minimal (grayscale mentah). Deteksi & klik pakai cara cocok yang sama, jadi yang terdeteksi pasti bisa diklik.
# Party wipe (4 slot EMPTY): benar 0.95. Salah tertinggi: layar gelap / loading 0.83, party 3 orang + 1 EMPTY 0.74
WIPE_THRESHOLD = 0.9
BUTTON_THRESHOLD = 0.8

REVIVE_WAIT = 10  # detik nunggu Salute / Rejoin muncul setelah reload
OK_WAIT = 5       # detik nunggu tiap tombol OK muncul
VERIFY_WAIT = 8   # detik cek hasil revive setelah reload
POLL = 0.5

# Tombol revive → berapa kali klik OK sesudahnya
REVIVE_BUTTONS = (
    ("Salute", assets.BTN_SALUTE, 2),
    ("Rejoin", assets.BTN_REJOIN, 1),
)


def is_party_wiped(screen):
    """True kalau 4 slot party EMPTY, atau tips party wipe kelihatan (cadangan)."""
    if match_template(screen, assets.PAGE_PARTY_WIPED_EMPTY, threshold=WIPE_THRESHOLD, preprocess=False, exact=True):
        return True
    return match_any(screen, assets.PARTY_WIPE_TIPS, threshold=0.5, preprocess=True)


def try_revive():
    """
    Coba revive party. Return True kalau revive dijalankan (caller lanjut battle),
    False kalau game sudah tidak nawarin revive (caller balik ke bookmark).
    CAPTCHA → session.stop_for_captcha().
    """
    log("💀 Party wipe → coba revive")

    choice = _find_revive_button(screenshot())
    if choice is None:
        log("🔄 Reload dulu supaya pilihan revive muncul")
        _reload()
        choice = _wait_revive_button()

    if choice is None:
        log("⚠️ Salute / Rejoin tidak muncul → sudah tidak bisa revive, balik ke bookmark")
        return False

    name, button, ok_clicks = choice
    log(f"🙏 Tombol {name} ditemukan → klik")
    click_image(button, threshold=BUTTON_THRESHOLD)
    time.sleep(1)

    for i in range(1, ok_clicks + 1):
        if _wait_click_ok():
            log(f"✅ Klik OK ({i}/{ok_clicks})")
            time.sleep(1)
        else:
            log(f"⚠️ Tombol OK ({i}/{ok_clicks}) tidak muncul, lanjut reload")
            break

    if check_captcha(screenshot()):
        session.stop_for_captcha()

    _reload()
    if not _revive_worked():
        log(f"⚠️ Sudah klik {name} tapi party masih wipe → raid ini tidak bisa revive lagi, balik ke bookmark")
        return False
    log(f"✅ Revive ({name}) selesai, lanjut battle")
    return True


def _revive_worked():
    """
    Cek layar setelah reload. False kalau party masih wipe (2x berturut-turut, biar
    tidak salah baca saat halaman masih loading). True kalau tombol attack / auto muncul,
    atau kalau sampai batas waktu tidak jelas (full auto punya batas 10x gagal sendiri).
    """
    time.sleep(2)
    wiped_in_row = 0
    start = time.time()
    while time.time() - start < VERIFY_WAIT:
        screen = screenshot()
        if is_party_wiped(screen):
            wiped_in_row += 1
            if wiped_in_row >= 2:
                return False
        else:
            wiped_in_row = 0
            if (match_template(screen, assets.BTN_ATTACK, threshold=0.5, preprocess=True)
                    or match_template(screen, assets.BTN_AUTO, threshold=config.auto_threshold, preprocess=True)):
                return True
        time.sleep(1)
    return True


def _find_revive_button(screen):
    for name, button, ok_clicks in REVIVE_BUTTONS:
        if match_template(screen, button, threshold=BUTTON_THRESHOLD, preprocess=False):
            return name, button, ok_clicks
    return None


def _wait_revive_button():
    start = time.time()
    while time.time() - start < REVIVE_WAIT:
        choice = _find_revive_button(screenshot())
        if choice is not None:
            return choice
        time.sleep(POLL)
    return None


def _wait_click_ok():
    """Tunggu tombol OK muncul lalu klik. Return True kalau diklik."""
    start = time.time()
    while time.time() - start < OK_WAIT:
        if click_ok_button():
            return True
        time.sleep(POLL)
    return False


def _reload():
    """Klik Reload; kalau tidak kelihatan, klik Back (sama-sama refresh layar battle)."""
    if click_image(assets.BTN_RELOAD, threshold=0.7):
        time.sleep(2)
        return True
    if click_image(assets.BTN_BACK, threshold=0.5):
        time.sleep(2)
        return True
    log("⚠️ Tombol Reload / Back tidak ketemu")
    return False
