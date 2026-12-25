# gbf_tani/flows/raid_hp.py
"""
Pilih baris raid di tab Finder berdasarkan bar HP-nya ("hp_priority" di config.json):
    "any"   → gambar yang paling cocok (perilaku lama)
    "most"  → raid yang sisa HP-nya paling banyak
    "least" → raid yang sisa HP-nya paling sedikit
Yang dibandingkan cuma baris yang kelihatan di layar. Cuma baca screenshot, jadi sama saja buat
Raid & Quest, Skyscope, mode biasa dan background.
"""
import cv2
import numpy as np

from gbf_tani import config
from gbf_tani.flows import finder_page
from gbf_tani.log import log
from gbf_tani.vision.matcher import match_all, match_template

RAID_MATCH = 0.6
SAME_COLUMN = 10          # pixel, semua baris daftar raid sejajar (jendela lain di layar tidak ikut)

# Tulisan "HP" + ujung kiri bar: grayscale 28 x 20 pixel, satu baris hex = satu baris pixel
HP_LABEL = np.frombuffer(bytes.fromhex(
    "41464645474441434241444644404141403f403e3b3d424444454241"
    "4144464544404143403f4243413f3d3c3a3d3f42403d3d3e40424140"
    "414446474a4343423f4042443f4241404244444243423e3c3c414241"
    "40474a4e4f4d4d4844494e4f4c4a484f504f4c4a4a49463f3c3e3f3d"
    "3e4b545c5d5c5b5051595a5e5957555d5d5a58585a5651423d3e3b3b"
    "4459d7ebedede3888ae6ededebd1d8ebedebe7ebe7c3604e44413b3d"
    "434e5bb8edd06155565dd7edab5d5db8edcf5f62caedd95f4c433e40"
    "434a58b4edcf5d57575ed7eda65a5bb4edcf5d5c7ceceb804f474241"
    "3e4955b3edcf605e5d5ed7eda75a58b3edcf5e5c8aece7824e403e49"
    "3e4656b3edebe7e7e7e7ebeda65957b3edcf6085d9edc059463e3952"
    "3e4655b3edcf5f5d5d5ed7eda75959b3edebe7e4d3a65c4b413d3a4b"
    "3f4454b3edcf5d54545bd7eda7595ab3edcf5f5a554e493f393b3b43"
    "3c4452b3edcf5b50515cd7eda75959b3edcf5e524540383b3938393f"
    "3d4856b4edcf5b4c4e5bd7eda75b59b4edcf5c4e413936383a38383a"
    "3d495ac5eddb63505364ddedbc5a5dc5eddb6350403c353838373839"
    "3f51d4e7e7e7e38789e5e7e7e7ced7e7e7e7e58d423b353737383837"
    "38424f585b5a534a4f555a5b595854585b5a55473c3937383b3b3936"
    "363742454545403c3f434544494846474443413d3431353a3b3a3836"
    "363335393a37353636363735393a3939393838383431343738383636"
    "332f3034343130343632333233363331383837363432333333343333"
), dtype=np.uint8).reshape(20, 28)
LABEL_MATCH = 0.8         # grayscale mentah: baris raid 1.00
LABEL_SEARCH = 60         # pixel di kanan gambar raid tempat tulisan "HP" dicari
# Bar relatif pojok kiri atas gambar tulisan "HP" (ukuran Medium)
BAR_LEFT = 30
BAR_WIDTH = 123           # panjang bar waktu HP 100%
BAR_ROWS = slice(7, 10)   # 3 baris pixel di tengah bar


def find_raid_box(screen, raid_source):
    """Area klik (left, top, width, height) raid yang dipilih, None kalau tidak ada yang bisa diklik."""
    if config.hp_priority == "any":
        match = match_template(screen, raid_source, threshold=RAID_MATCH, return_coords=True, preprocess=True)
        return finder_page.visible_box(screen, match.box) if match else None

    matches = match_all(screen, raid_source, threshold=RAID_MATCH)  # urut dari skor tertinggi
    rows = []
    for match in matches:
        if abs(match.box[0] - matches[0].box[0]) > SAME_COLUMN:
            continue
        box = finder_page.visible_box(screen, match.box)
        if box:
            rows.append((box, read_hp(screen, match.box)))
    if not rows:
        return None

    readable = [row for row in rows if row[1] is not None]
    if not readable:
        log("⚠️ Bar HP raid tidak terbaca → pilih raid seperti biasa")
        return rows[0][0]
    readable.sort(key=lambda row: row[0][1])  # HP sama → yang paling atas
    pick = max if config.hp_priority == "most" else min
    box, hp = pick(readable, key=lambda row: row[1])
    listed = ", ".join(f"{value:.0%}" for _, value in readable)
    log(f"❤️ HP raid di layar: {listed} → pilih {hp:.0%}")
    return box


def read_hp(screen, raid_box):
    """Sisa HP (0.0–1.0) di baris raid ini, None kalau bar-nya tidak kelihatan / ketutup."""
    x, y, w, h = raid_box
    left = x + w // 2
    area = screen[y:y + h, left:x + w + LABEL_SEARCH]
    if area.shape[0] < HP_LABEL.shape[0] or area.shape[1] < HP_LABEL.shape[1]:
        return None
    scores = cv2.matchTemplate(cv2.cvtColor(area, cv2.COLOR_BGR2GRAY), HP_LABEL, cv2.TM_CCOEFF_NORMED)
    _, score, _, (label_x, label_y) = cv2.minMaxLoc(scores)
    if score < LABEL_MATCH:
        return None
    bar_x, bar_y = left + label_x + BAR_LEFT, y + label_y
    bar = screen[bar_y:bar_y + HP_LABEL.shape[0], bar_x:bar_x + BAR_WIDTH][BAR_ROWS].astype(np.int16)
    if bar.shape[1] < BAR_WIDTH:
        return None
    red = (bar[..., 2] > 150) & (bar[..., 2] - bar[..., 1] > 60)
    filled = red.sum(axis=0) >= 2
    return float(np.count_nonzero(filled)) / BAR_WIDTH
