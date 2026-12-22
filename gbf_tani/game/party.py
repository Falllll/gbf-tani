# gbf_tani/game/party.py
"""Klik karakter, skill, dan summon. Offset pixel dikalibrasi ke layout layar sekarang."""

import time

from gbf_tani import assets
from gbf_tani.vision.capture import screenshot
from gbf_tani.vision.matcher import match_template
from gbf_tani.vision.mouse import click_box, click_coords, click_image, click_instant
from gbf_tani.log import log

# Offset X ikon skill pertama, relatif ke posisi karakter
SKILL_BASE_OFFSET_X = {
    "1st": 120,
    "2nd": 40,
    "3rd": -40,
    "4th": -120,
}
SKILL_BASE_OFFSET_Y = 95
SKILL_GAP = 85

# Offset summon, relatif ke tombol Heal (anchor stabil)
SUMMON_BASE_OFFSET_X = -50
SUMMON_BASE_OFFSET_Y = -110
SUMMON_GAP = 75

# Popup "Use Skill → Select a Character" (skill yang menarget ally 1–6).
# Patokan: tulisan "Select a Character" (selalu sama). Kartu karakter grid 3×2, urut seperti party:
#   1 2 3
#   4 5 6
# Jarak dari titik tengah patokan ke titik tengah kartu (pixel, window Medium):
ALLY_COLUMN_X = (-93, 0, 92)
ALLY_ROW_Y = (94, 259)
ALLY_CARD_W, ALLY_CARD_H = 72, 148
ALLY_POPUP_WAIT = 5  # detik nunggu popup muncul setelah skill diklik


def click_skill_relative(char_x, char_y, skill_index, position, debug=False):
    """Klik skill ke-N (1–4) dari karakter di posisi '1st'..'4th'."""
    if isinstance(position, set):
        position = next(iter(position))

    if position not in SKILL_BASE_OFFSET_X:
        raise ValueError(f"Posisi '{position}' tidak valid!")

    x = char_x + SKILL_BASE_OFFSET_X[position] + (skill_index - 1) * SKILL_GAP
    y = char_y + SKILL_BASE_OFFSET_Y

    if debug:
        log(f"[DEBUG] Klik skill {skill_index} relatif di ({x},{y})")

    click_instant(x, y)
    return (x, y)


def click_summon_button(debug=False):
    """Klik tombol summon di sidebar."""
    return click_image(assets.PARTY_SUMMON, threshold=0.8, debug=debug)


def click_summon_index(summon_index, debug=False):
    """Klik summon berdasarkan urutan (1 = paling kiri … 6 = paling kanan)."""
    loc = match_template(screenshot(), assets.PARTY_HEAL, threshold=0.4, return_coords=True)
    if not loc:
        if debug:
            log("[DEBUG] Gagal menemukan anchor Heal button.")
        return False

    hx, hy = loc.x, loc.y
    x = hx + SUMMON_BASE_OFFSET_X + (summon_index - 1) * SUMMON_GAP
    y = hy + SUMMON_BASE_OFFSET_Y

    if debug:
        log(f"[DEBUG] Klik summon {summon_index} di ({x},{y})")

    click_coords(x, y)
    return True


def pick_allies(allies, debug=False):
    """
    Popup "Select a Character" → klik karakter ke-N (1–6) untuk tiap nomor di allies, urut.
    Klik pakai pola biasa: jeda acak + titik acak di area kartu. Return False kalau popup tidak muncul.
    """
    anchor = None
    start = time.time()
    while time.time() - start < ALLY_POPUP_WAIT:
        anchor = match_template(screenshot(), assets.PAGE_SELECT_CHARACTER, threshold=0.8, preprocess=False,
                                return_coords=True)
        if anchor:
            break
        time.sleep(0.3)
    if not anchor:
        log("⚠️ Popup pilih karakter tidak muncul → target skill dilewati")
        return False

    for number in allies:
        column, row = (number - 1) % 3, (number - 1) // 3
        cx = anchor.x + ALLY_COLUMN_X[column]
        cy = anchor.y + ALLY_ROW_Y[row]
        box = (cx - ALLY_CARD_W // 2, cy - ALLY_CARD_H // 2, ALLY_CARD_W, ALLY_CARD_H)
        if debug:
            log(f"[DEBUG] Target skill → karakter {number} di sekitar ({cx},{cy})")
        click_box(box)
        log(f"🎯 Target skill: karakter {number}")
        time.sleep(0.5)
    return True
