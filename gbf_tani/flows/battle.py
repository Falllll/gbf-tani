# gbf_tani/flows/battle.py
import random
import time

from gbf_tani import assets, config, raids, session, skyscope
from gbf_tani.config import fast_refresh, full_auto, revive_finder
from gbf_tani.flows.manual import manual
from gbf_tani.flows.revive import is_party_wiped, try_revive
from gbf_tani.game.buttons import button_reload, click_bookmark, click_back, click_ok_button
from gbf_tani.game.popups import is_battle_result
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_image
from gbf_tani.log import log

ATTACK_WAIT_TIMEOUT = 60  # detik

# fast_refresh: jeda acak (detik) setelah klik auto, lalu langsung klik back
FAST_REFRESH_MIN, FAST_REFRESH_MAX = 0.5, 1.0

PROCESSING_THRESHOLD = 0.8  # grayscale mentah


def handle_battle():
    """Masuk battle dari finder → lewati intro raid (kalau ada), lalu run_battle()."""
    time.sleep(0.5)
    if raids.current().get("intro"):
        button_reload()

    run_battle(revive=revive_finder)
    if config.skyscope:
        skyscope.record_run()


def run_battle(revive=True):
    """
    Jalankan battle sesuai config: full auto atau manual (manual.json). Dipakai finder & solo.
    revive=False → party wipe langsung balik ke bookmark (finder dengan "revive_finder": false).
    """
    if full_auto:
        fa(revive)
    else:
        manual()

    log(f"🔁 Run ke-{session.add_run()} selesai")


def fa(revive=True):
    """
    Full auto:
    1. Result screen muncul → bookmark, selesai.
    2. Tombol auto tidak ada → hitung gagal (maks 10x), cek result / party wipe (revive kalau bisa).
    3. Tombol auto ada → klik, tunggu tombol attack hilang, klik back, ulangi.
    """
    fail_count = 0
    while True:
        screen = screenshot()

        if is_battle_result(screen, threshold=0.7):
            log("✅ Battle selesai, result screen muncul")
            click_bookmark()
            return True

        if _handle_processing_popup(screen):
            continue

        coords_auto = match_template(screen, assets.BTN_AUTO, threshold=config.auto_threshold, return_coords=True,
                                     preprocess=True)
        if not coords_auto:
            fail_count += 1
            log(f"⚠️ Tombol auto tidak ditemukan ({fail_count}/10)")
            time.sleep(1)

            if is_battle_result(screen, threshold=0.6):
                log("✅ Battle selesai, result screen muncul")
                click_bookmark()
                return True

            if _party_wiped(screen):
                if _revive_or_leave(revive):
                    fail_count = 0
                    continue
                click_bookmark()
                return True

            if fail_count >= 10:
                log("❌ Auto gagal ditemukan 10x, klik bookmark lalu keluar")
                click_bookmark()
                return True

            continue

        fail_count = 0
        log("✅ Tombol auto ditemukan → klik sekali")
        time.sleep(1)
        click_image(assets.BTN_AUTO, threshold=config.auto_threshold)

        if fast_refresh:
            # Mode cepat: tidak nunggu tombol attack hilang (skip animasi skill yang lama)
            time.sleep(random.uniform(FAST_REFRESH_MIN, FAST_REFRESH_MAX))
        else:
            if _wait_attack_resolved(revive):
                return True  # battle selesai saat nunggu
            time.sleep(1)

        log("🔙 Klik tombol back")
        click_back(threshold=0.5)

        # lanjut loop sampai result muncul
        time.sleep(1)


def _handle_processing_popup(screen):
    """
    Popup "Waiting for last turn to be processed" (biasanya habis klik back):
    klik OK lalu Reload — bukan Back, karena Back bikin popup ini muncul lagi.
    Return True kalau popup ditangani.
    """
    if not match_template(screen, assets.PAGE_PROCESSING, threshold=PROCESSING_THRESHOLD, preprocess=False):
        return False
    log("⏳ Popup 'Waiting for last turn' → klik OK lalu reload")
    if not click_ok_button():
        log("⚠️ Tombol OK popup tidak ketemu")
    time.sleep(1)
    if click_image(assets.BTN_RELOAD, threshold=0.7):
        time.sleep(2)
    else:
        log("⚠️ Tombol Reload tidak ketemu")
    return True


def _party_wiped(screen):
    """Party wipe, dicek 2x (jeda 1.5 detik) supaya layar loading / gelap waktu masuk battle tidak salah baca."""
    if not is_party_wiped(screen):
        return False
    time.sleep(1.5)
    return is_party_wiped(screenshot())


def _revive_or_leave(revive):
    """Party wipe: revive kalau diizinkan. Return True kalau berhasil revive (lanjut battle)."""
    if not revive:
        log("💀 Party wipe → revive finder dimatikan, balik ke bookmark")
        return False
    return try_revive()


def _wait_attack_resolved(revive=True):
    """
    Tunggu tombol attack hilang (aksi auto sudah jalan).
    Return True kalau battle berakhir di tengah jalan (bookmark sudah diklik),
    False kalau tombol attack hilang / timeout (caller lanjut klik back).
    """
    start_time = time.time()
    while True:
        screen = screenshot()
        time.sleep(0.3)

        if not match_template(screen, assets.BTN_ATTACK, threshold=0.4, preprocess=True):
            log("✅ Tombol attack hilang, battle action selesai")
            return False

        if _party_wiped(screen):
            if _revive_or_leave(revive):
                return False  # sudah revive → caller klik back, lanjut battle
            click_bookmark()
            return True

        for sign in assets.BATTLE_END_SIGNS:
            if match_template(screen, sign, threshold=0.5, preprocess=True):
                log("⚠️ Battle End terdeteksi → klik bookmark dan keluar")
                click_bookmark()
                return True

        if time.time() - start_time > ATTACK_WAIT_TIMEOUT:
            log("⏰ Timeout 1 menit, tombol attack masih ada → langsung klik back")
            click_back(threshold=0.5)
            return False

        time.sleep(0.3)
