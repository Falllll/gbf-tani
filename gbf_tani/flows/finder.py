# gbf_tani/flows/finder.py
import time

from gbf_tani import assets, raids, session
from gbf_tani.flows import finder_filter, finder_page
from gbf_tani.flows.battle import handle_battle
from gbf_tani.flows.pending_battle import handling_pending_battle
from gbf_tani.game.buttons import button_refresh, button_reload, button_bookmark, click_bookmark
from gbf_tani.game.popups import (
    check_captcha,
    check_common_popups,
    check_pending_battle,
    check_select_summon,
    handle_common_popup_action,
    is_battle_result,
)
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box, click_image
from gbf_tani.log import log

MAX_FAIL = 10


def select_raid():
    """
    Cari raid (raid_source dari data.json) di tab Finder, join, lalu battle.
    Return:
        True  -> battle selesai (result muncul)
        False -> gagal / popup, caller ulangi dari awal
    CAPTCHA → program berhenti (session.stop_for_captcha).
    """
    raid = raids.current()
    raid_source = raid.get("source")
    raid_name = raid.get("name")

    if not raid_source:
        log("❌ raid_source tidak ditemukan di data.json/config.json")
        return False

    # Pastikan raid ini ada di slot Finder (1st–4th) dan slot itu yang aktif
    if not finder_filter.ensure(raid):
        return False

    log(f"🔍 Mulai cari raid {raid_name}")
    fail_count = 0

    while True:
        screen = screenshot()
        coords = match_template(screen, raid_source, threshold=0.6, return_coords=True, preprocess=True)
        box = finder_page.visible_box(screen, coords.box) if coords else None

        if not box:
            button_refresh()

            if (result := _check_join_popups(after_summon=False)) is not None:
                return result

            # Nyasar ke tab Recent / ketutup popup item → beresin, lalu ulang dari awal
            if finder_page.recover():
                return False

            fail_count += 1
            log(f"⚠️ Raid tidak dikenali (percobaan {fail_count}/{MAX_FAIL}), ulangi…")
            time.sleep(2)
            if fail_count >= MAX_FAIL:
                log("❌ Raid gagal terdeteksi 10x → reload + bookmark.")
                finder_filter.forget()  # cek ulang slot Finder di putaran berikutnya
                button_reload()
                time.sleep(0.5)
                button_bookmark()
                fail_count = 0
            continue

        # --- Raid ketemu → join ---
        fail_count = 0
        log("✅ Raid ditemukan, memilih raid…")
        time.sleep(0.5)
        click_box(box)
        time.sleep(1)

        if (result := _check_join_popups(after_summon=False)) is not None:
            return result

        # --- Pilih summon ---
        time.sleep(1)
        if not check_select_summon():
            return False

        log("✅ Klik OK")
        click_image(assets.BTN_OK, threshold=0.7)
        time.sleep(1.5)

        result = _check_join_popups(after_summon=True)
        if result == "retry":
            continue
        if result is not None:
            return result

        # --- Battle ---
        if is_battle_result(screenshot(), threshold=0.6):
            log("✅ Battle selesai, result screen muncul")
            click_bookmark()
            return True

        handle_battle()
        if raids.current().get("id") != raid.get("id"):
            return True  # Skyscope pindah raid → mulai lagi dari awal (slot Finder disesuaikan)


def _check_join_popups(after_summon):
    """
    Cek popup setelah klik raid / setelah OK summon.
    Return:
        None    -> aman, lanjut
        False   -> popup / pending battle, caller return False
        "retry" -> (setelah summon) pending battle sudah di-handle, ulangi loop
    """
    popup_screen = screenshot()
    log("✅ Check Pop up setelah summon OK" if after_summon else "✅ Check Pop up")

    popup_name = check_common_popups(popup_screen)
    if popup_name:
        if after_summon:
            log(f"⚠️ Popup terdeteksi setelah summon OK: {popup_name}")
            button_bookmark()
            return False
        return handle_common_popup_action(popup_name)

    if check_pending_battle(popup_screen):
        if after_summon:
            log("⚠️ Pending battle setelah summon OK → menjalankan handler.")
            handling_pending_battle()
            return "retry"
        log("⚠️ Pending battle terdeteksi → menjalankan handler.")
        handling_pending_battle()
        return False

    if after_summon and check_captcha(popup_screen):
        session.stop_for_captcha()

    return None
