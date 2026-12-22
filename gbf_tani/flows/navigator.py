# gbf_tani/flows/navigator.py
"""Kenali halaman yang sedang tampil (finder / solo / battle), lalu jalankan alurnya."""
import time

from gbf_tani import assets, session
from gbf_tani.flows.battle import run_battle
from gbf_tani.flows.finder import select_raid
from gbf_tani.game.buttons import click_ok_button, reset_to_bookmark, wait_for_auto_button
from gbf_tani.game.popups import check_captcha
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_image
from gbf_tani.log import log

MAX_ATTEMPT = 10


def check_tab() -> bool:
    """
    Satu putaran bot. Mode dipilih otomatis dari halaman yang sedang tampil (cek ulang tiap putaran):
      halaman backup request    → finder (pindah ke tab Finder, cari & join raid_id)
      halaman solo / senbok     → solo
      sedang di dalam battle    → langsung battle
    Jadi tiap akun bisa beda mode, cukup atur bookmark R / bookmark_url-nya.
    """
    attempt = 0
    while True:
        screen = screenshot()

        if match_template(screen, assets.PAGE_BACKUP_REQUESTS, preprocess=False):
            log("✅ Sudah di halaman backup (mode finder)")
            log("ℹ️ Cek apakah sudah di tab finder jika belum, pindah tab...")
            if _open_finder_tab():
                select_raid()
                return False
            log("❌ Gagal menemukan tombol Finder")

        elif match_template(screen, assets.PAGE_SOLO, preprocess=False):
            log("✅ Sudah di halaman solo (mode solo)")
            _start_solo_battle()
            return True

        elif match_template(screen, assets.PAGE_SENBOK, preprocess=False):
            log("✅ Sudah di halaman senbok (mode solo)")
            return True

        elif match_template(screen, assets.PAGE_IN_BATTLE, preprocess=False):
            log("✅ Sudah di halaman battle, jalankan battle")
            run_battle()
            return True

        else:
            log("❌ Halaman tidak dikenali — harus di halaman backup request (finder) atau halaman solo")
            time.sleep(2)

        attempt += 1
        log(f"⚠️ Percobaan gagal ke-{attempt}/{MAX_ATTEMPT}")
        attempt = _reset_if_max(attempt)


# ---------------------------------------------------------------------------
# Solo
# ---------------------------------------------------------------------------

def _start_solo_battle():
    """Klik OK di halaman solo, cek captcha, tunggu tombol auto, lalu battle (FA / manual)."""
    click_ok_button()
    time.sleep(0.5)

    if check_captcha(screenshot()):
        session.stop_for_captcha()

    if wait_for_auto_button(timeout=30, interval=0.5, debug=False):
        run_battle()
    else:
        log("⚠️ Tombol auto tidak muncul setelah klik OK")


# ---------------------------------------------------------------------------
# Finder
# ---------------------------------------------------------------------------

def _open_finder_tab():
    """Coba 3x pastikan tab Finder aktif. Return True kalau berhasil."""
    for _ in range(3):
        screen = screenshot()

        if match_template(screen, assets.BTN_FINDER_ACTIVE, threshold=0.4, preprocess=True):
            log("✅ Sudah di tab Finder (aktif)")
            return True

        if match_template(screen, assets.BTN_FINDER, threshold=0.4, preprocess=True):
            click_image(assets.BTN_FINDER, threshold=0.4)
            time.sleep(1)
            log("✅ Berhasil pindah ke tab Finder")
            return True

        time.sleep(0.5)
    return False


def _reset_if_max(attempt):
    """Kalau gagal sudah MAX_ATTEMPT kali → reload + bookmark, counter balik 0."""
    if attempt < MAX_ATTEMPT:
        return attempt
    log(f"🔄 {MAX_ATTEMPT}x gagal, klik bookmark untuk reset")
    reset_to_bookmark()
    return 0
