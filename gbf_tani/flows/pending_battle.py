# gbf_tani/flows/pending_battle.py
import time

from gbf_tani import assets, config, raids, skyscope
from gbf_tani.flows import finder_page
from gbf_tani.game.buttons import button_reload, click_bookmark, click_back
from gbf_tani.game.popups import is_battle_result
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box, click_image
from gbf_tani.log import log

RESULT_WAIT_SECONDS = 10


def handling_pending_battle():
    """
    Popup pending battle → klik OK, lalu buka raid pending satu per satu
    sampai tidak ada lagi. Return True kalau bersih, False kalau result tidak muncul.
    Skyscope: raid yang dicari = semua raid di antrian akun ini (hasil raid sebelumnya bisa masih
    nyangkut waktu bot sudah pindah raid).
    """
    log("⚠️ Handling pending battle...")
    sources = _pending_sources()

    click_image(assets.BTN_OK, threshold=0.7)
    time.sleep(1)

    while True:
        screen = screenshot()
        coords = _best_pending(screen, sources)
        box = finder_page.visible_box(screen, coords.box) if coords else None

        if not box:
            log("✅ Tidak ada raid pending lagi, keluar dari handling_pending_battle")
            click_bookmark()
            return True

        time.sleep(0.1)
        log(f"➡️ Klik raid pending (score={coords.score:.3f})")
        click_box(box)
        time.sleep(1)

        if not _wait_result_and_back():
            log("⚠️ Result battle tidak muncul setelah 10 detik, klik bookmark untuk reset")
            button_reload()
            time.sleep(1)
            click_bookmark()
            time.sleep(1)
            return False


def _pending_sources():
    """Gambar raid (source) yang dicari di daftar pending: raid sekarang + antrian Skyscope."""
    candidates = [raids.current()]
    if config.skyscope:
        candidates += skyscope.all_raids()
    sources = []
    for raid in candidates:
        source = (raid or {}).get("source")
        if source and source not in sources:
            sources.append(source)
    return sources


def _best_pending(screen, sources):
    """Match dengan skor tertinggi dari semua gambar raid, atau False."""
    best = False
    for source in sources:
        coords = match_template(screen, source, threshold=0.4, return_coords=True, preprocess=True)
        if coords and (not best or coords.score > best.score):
            best = coords
    return best


def _wait_result_and_back():
    """Tunggu layar result (maks ~10 detik), lalu klik back. Return True kalau ketemu."""
    for _ in range(RESULT_WAIT_SECONDS):
        if is_battle_result(screenshot(), threshold=0.6):
            log("✅ Result battle terdeteksi, klik Back")
            click_back(threshold=0.7)
            time.sleep(2)
            return True
        time.sleep(1)
    return False
