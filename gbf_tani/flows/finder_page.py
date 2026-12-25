# gbf_tani/flows/finder_page.py
"""
Balikin halaman Backup Requests ke kondisi siap cari raid kalau bot nyasar:
    - popup nutupin halaman (misal Treasure, item di sebelah tombol Back kepencet) → reload
    - tab yang aktif Recent → klik Finder
Plus visible_box(): klik raid cuma di bagian yang tidak ketutup bar bawah (Back | item | Reload | Home).
"""
import time

import cv2

from gbf_tani import assets, session
from gbf_tani.game.buttons import button_reload, click_bookmark
from gbf_tani.game.popups import check_captcha, check_pending_battle
from gbf_tani.log import log
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box

# Grayscale mentah. Tab yang benar 1.00, tab sebelahnya 0.74–0.87 (bentuknya mirip) → jangan cuma
# pakai batas, bandingkan skor gambar aktif vs tidak aktif.
TAB_MATCH = 0.75
TAB_TRIES = 3
# Popup terbuka → halaman di belakangnya gelap: terang judul "Backup Requests" 0.37x gambar asli (normal 1.0x)
DIM_RATIO = 0.7
# Bar bawah: tombol Back / Reload 1.00, halaman tanpa bar ≤ 0.49
BAR_MATCH = 0.75
BAR_PADDING = 6           # bar mulai sedikit di atas gambar tombolnya
MIN_VISIBLE = 20          # pixel, sisa gambar raid yang masih layak diklik
DIM_RECHECK_WAIT = 1  # detik, supaya layar transisi / loading tidak dikira popup


def recover():
    """Beresin popup / tab yang salah. Return True kalau ada yang dibereskan (caller ulangi dari awal)."""
    if clear_popup():
        return True
    if finder_active(screenshot()) is False:
        log("↪️ Lagi di tab Recent, pindah ke Finder")
        open_finder_tab()
        return True
    return False


def clear_popup():
    """Popup nutupin halaman Backup Requests → reload. Return True kalau halaman direload.
    CAPTCHA → program berhenti. Popup pending battle dibiarkan (ditangani select_raid)."""
    if not _dimmed(screenshot()):
        return False
    time.sleep(DIM_RECHECK_WAIT)
    screen = screenshot()
    if not _dimmed(screen):
        return False
    if check_captcha(screen):
        session.stop_for_captcha()
    if check_pending_battle(screen):
        return False
    log("⚠️ Ada popup nutupin halaman backup → reload")
    if not button_reload():
        click_bookmark()
        time.sleep(2)
    return True


def finder_active(screen):
    """True = tab Finder aktif, False = tab Recent yang aktif, None = tab tidak kelihatan."""
    active, inactive = _tab_matches(screen)
    if not active and not inactive:
        return None
    return _score(active) > _score(inactive)


def open_finder_tab():
    """Pastikan tab Finder aktif, klik kalau belum (maks TAB_TRIES kali). Return True kalau sudah aktif."""
    for _ in range(TAB_TRIES):
        active, inactive = _tab_matches(screenshot())
        if _score(active) > _score(inactive):
            log("✅ Sudah di tab Finder (aktif)")
            return True
        if inactive:
            log("👉 Klik tab Finder")
            click_box(inactive.box)
        time.sleep(1)
    return finder_active(screenshot()) is True


def visible_box(screen, box):
    """Potong box di atas bar bawah. Gambar raid yang setengah ketutup bar masih lolos match, dan klik di
    bagian yang ketutup malah kena item di sebelah Back. Return None kalau nyaris ketutup semua."""
    bar_top = _bar_top(screen)
    x, y, w, h = box
    if bar_top is None or y + h <= bar_top:
        return box
    visible = bar_top - y
    return (x, y, w, visible) if visible >= MIN_VISIBLE else None


def _bar_top(screen):
    """Posisi y bar bawah, None kalau tidak kelihatan."""
    for button in (assets.BTN_RELOAD, assets.BTN_BACK):
        match = match_template(screen, button, threshold=BAR_MATCH, return_coords=True, preprocess=False, exact=True)
        if match:
            return match.box[1] - BAR_PADDING
    return None


def _tab_matches(screen):
    """Match tombol Finder (aktif, tidak aktif)."""
    return tuple(
        match_template(screen, button, threshold=TAB_MATCH, return_coords=True, preprocess=False, exact=True)
        for button in (assets.BTN_FINDER_ACTIVE, assets.BTN_FINDER)
    )


def _score(match):
    return match.score if match else 0.0


def _dimmed(screen):
    """Judul "Backup Requests" kelihatan tapi gelap = ada popup di depannya."""
    match = match_template(screen, assets.PAGE_BACKUP_REQUESTS, return_coords=True, preprocess=False)
    if not match:
        return False
    x, y, w, h = match.box
    title = cv2.cvtColor(screen[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    normal = cv2.imread(assets.PAGE_BACKUP_REQUESTS, cv2.IMREAD_GRAYSCALE)
    return title.mean() < normal.mean() * DIM_RATIO
