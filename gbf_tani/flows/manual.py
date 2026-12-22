# gbf_tani/flows/manual.py
"""Mode manual: jalankan langkah-langkah dari manual.json satu per satu."""
import json
import time

from gbf_tani import assets, context
from gbf_tani.config import MANUAL_FILE
from gbf_tani.game.buttons import (
    click_auto_button,
    click_bookmark,
    click_ok_button,
    click_quick_summon_button,
    click_reload_button,
    wait_for_auto_button,
)
from gbf_tani.game.party import click_skill_relative, click_summon_button, click_summon_index, pick_allies
from gbf_tani.game.popups import is_battle_result
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.mouse import click_image, click_image_with_coords
from gbf_tani.log import log

# Aksi yang TIDAK perlu nunggu tombol auto dulu
NO_WAIT_ACTIONS = ("use_skill", "use_summon")

# Karakter terakhir yang dipilih (dipakai use_skill) disimpan per akun di context.state():
#   "last_character_coords"   → (x, y) titik tengah karakter
#   "last_character_position" → "1st".."4th"
#   "panel_open_for"          → karakter yang panel skill-nya (masih) kebuka, None kalau layar sudah ganti
# use_skill memilih karakter "target"-nya sendiri kalau panel karakter itu belum kebuka,
# jadi langkah select_character tidak wajib lagi (manual.json lama yang masih pakai tetap jalan).


def _refresh(refresh, delay=0.5):
    """Kalau manual.json minta refresh → tunggu lalu klik reload."""
    if refresh:
        time.sleep(delay)
        click_reload_button(debug=False)
        _panel_closed()


def _panel_closed():
    """Layar battle berubah (reload / attack / summon) → panel skill karakter sudah tertutup."""
    context.state()["panel_open_for"] = None


# ---------------------------------------------------------------------------
# Handler per aksi: handler(step, refresh)
# ---------------------------------------------------------------------------

def _select_character(step, refresh):
    target = step.get("target")
    coords = click_image_with_coords(assets.party_slot(target), debug=False)
    if coords:
        st = context.state()
        st["last_character_coords"] = coords
        st["last_character_position"] = target
        st["panel_open_for"] = target
    else:
        log("[DEBUG] Karakter tidak ketemu → skip")


def _use_skill(step, refresh):
    st = context.state()
    target = step.get("target")
    if target and st.get("panel_open_for") != target:
        # buka dulu panel karakter pemilik skill (pengganti langkah select_character)
        _select_character({"target": target}, refresh)
        if st.get("panel_open_for") != target:
            log(f"⚠️ Karakter {target} tidak ketemu → skill dilewati")  # jangan klik skill karakter lain
            return
        time.sleep(0.5)
    coords = st.get("last_character_coords")
    position = st.get("last_character_position")
    if not (coords and position):
        log("[DEBUG] Belum ada karakter yang dipilih → gak bisa klik skill")
        return

    click_skill_relative(coords[0], coords[1], step.get("skill_index"), position, debug=False)
    allies = _ally_numbers(step.get("ally"))
    if allies:
        # skill yang menarget karakter: popup "Select a Character" → klik karakter 1–6 sesuai "ally"
        time.sleep(0.5)
        pick_allies(allies)
    _refresh(refresh)
    log("✅ Skill berhasil ditekan")


def _ally_numbers(value):
    """"ally" di manual.json: angka (3) atau daftar ([2, 5]) nomor karakter 1–6. Selain itu → []."""
    values = value if isinstance(value, list) else [value]
    return [v for v in values if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 6]


def _select_summon(step, refresh):
    _panel_closed()
    click_summon_button(debug=False)


def _quick_summon(step, refresh):
    _panel_closed()
    log("✅ Quick Summon dipilih")
    click_quick_summon_button(debug=False)
    log("✅ Quick Summon berhasil")
    _refresh(refresh)


def _auto(step, refresh):
    _panel_closed()
    click_auto_button(debug=False)
    log("✅ Auto berhasil")
    _refresh(refresh)


def _use_summon(step, refresh):
    click_summon_index(step.get("summon_index", 1), debug=False)
    time.sleep(0.5)
    click_ok_button()
    log("✅ Summon berhasil")
    _refresh(refresh)


def _attack(step, refresh):
    _panel_closed()
    click_image(assets.BTN_ATTACK, debug=False)
    log("✅ Attack berhasil")
    _refresh(refresh, delay=2)


ACTIONS = {
    "select_character": _select_character,
    "use_skill": _use_skill,
    "select_summon": _select_summon,
    "quick_summon": _quick_summon,
    "auto": _auto,
    "use_summon": _use_summon,
    "attack": _attack,
}


def _finish_if_result(with_exp, label="✅ Battle selesai, result screen muncul"):
    """Kalau layar result muncul → print, klik bookmark, return True."""
    if is_battle_result(screenshot(), threshold=0.6, with_exp=with_exp):
        log(label)
        click_bookmark()
        return True
    return False


def manual():
    """
    Jalankan flow dari manual.json step by step.
    Kalau result muncul atau semua step selesai → klik bookmark, return True.
    """
    with open(MANUAL_FILE, "r", encoding="utf-8") as f:
        flow = json.load(f)

    refresh = flow.get("refresh", False)
    _panel_closed()  # battle baru: belum ada panel karakter yang kebuka

    if _finish_if_result(with_exp=True):
        return True

    for i, step in enumerate(flow["steps"], start=1):
        action = step.get("action")
        log(f"🔄 Step {i}: {action}")

        if _finish_if_result(with_exp=False, label="✅ Battle selesai, result screen muncul (awal step)"):
            return True

        if action not in NO_WAIT_ACTIONS:
            if not wait_for_auto_button(timeout=20, debug=False):
                continue
            time.sleep(1)

        handler = ACTIONS.get(action)
        if handler:
            handler(step, refresh)

        if _finish_if_result(with_exp=True):
            return True

        time.sleep(1)  # delay antar step biar stabil

    log("✅ Semua step manual selesai → kembali ke main flow")
    click_bookmark()
    return True
