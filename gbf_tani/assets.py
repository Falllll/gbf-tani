# gbf_tani/assets.py
"""
Semua path template gambar di satu tempat.
Path relatif terhadap root project (bot dijalankan dari folder yang berisi main.py).
"""

# === Tombol ===
BTN_ATTACK = "assets/button/attack.png"
BTN_AUTO = "assets/button/auto.png"
BTN_BACK = "assets/button/back.png"
BTN_BATTLE_END = "assets/button/battle_end.png"
BTN_BATTLE_END_TIME = "assets/button/battle_end_time.png"
BTN_BOOKMARK = "assets/button/bookmark.png"
BTN_DEAD = "assets/button/dead.png"
BTN_DROP_ITEMS = "assets/button/drop_items.png"
BTN_FINDER = "assets/button/finder.png"
BTN_FINDER_ACTIVE = "assets/button/finder_active.png"
BTN_OK = "assets/button/button_ok.png"
BTN_QUICK_SUMMON = "assets/button/quick_summon.png"
BTN_QUICK_SUMMON_2 = "assets/button/quick_summon2.png"
BTN_REFRESH = "assets/button/refresh.png"
BTN_REJOIN = "assets/button/rejoin.png"
BTN_RELOAD = "assets/button/reload.png"
# Popup "Processing — Waiting for last turn to be processed" (muncul kalau back ditekan terlalu cepat)
PAGE_PROCESSING = "assets/page/processing.png"
BTN_SALUTE = "assets/button/salute.png"

# === Halaman / popup ===
PAGE_BACKUP_REQUESTS = "assets/page/backup_requests.png"
PAGE_SOLO = "assets/page/page_solo.png"
PAGE_SENBOK = "assets/page/senbok.png"
PAGE_SELECT_CHARACTER = "assets/page/select_character.png"  # tulisan "Select a Character" di popup Use Skill
PAGE_IN_BATTLE = "assets/page/in_battle.png"
PAGE_RESULT_BATTLE = "assets/page/img_result_battle.png"
PAGE_RESULT_BATTLE_2 = "assets/page/img_result_battle_2.png"
PAGE_EXP_GAINED = "assets/page/exp_gained.png"
PAGE_PARTY_WIPE = "assets/page/party_wipe.png"
PAGE_PARTY_WIPED_EMPTY = "assets/page/party_wiped_empty.png"  # 4 slot party EMPTY
PAGE_CAPTCHA = "assets/page/captcha.png"
PAGE_PENDING_BATTLE = "assets/page/img_pending_battle.png"
PAGE_RAID_BATTLE_ENDED = "assets/page/img_raid_battle_ended.png"
PAGE_RAID_BATTLE_FULL = "assets/page/img_raid_battle_full.png"
PAGE_POPUP = "assets/page/popup.png"

# === Party ===
PARTY_DIR = "assets/party"
PARTY_HEAL = "assets/party/heal.png"
PARTY_SKILL_BAR = "assets/party/skill.png"
PARTY_SUMMON = "assets/party/summon.png"

# Template result battle, urutan dicek sesuai urutan list
RESULT_SCREENS = (PAGE_RESULT_BATTLE, PAGE_RESULT_BATTLE_2)
RESULT_SCREENS_WITH_EXP = (PAGE_RESULT_BATTLE, PAGE_RESULT_BATTLE_2, PAGE_EXP_GAINED)

# Tanda battle berakhir saat nunggu tombol attack hilang (urutan dicek).
# Tanda party wipe dicek terpisah di flows/revive.py (bisa di-revive).
BATTLE_END_SIGNS = (BTN_BATTLE_END, BTN_BATTLE_END_TIME)

# Tanda party wipe yang dicek dengan preprocess (tulisan tips, diacak game → cadangan saja).
# Tanda utama: PAGE_PARTY_WIPED_EMPTY (grayscale mentah).
PARTY_WIPE_TIPS = (BTN_DEAD, PAGE_PARTY_WIPE)


def party_slot(position):
    """Template karakter party, contoh: party_slot("1st") → assets/party/1st.png"""
    return f"{PARTY_DIR}/{position}.png"

# --- Fate Episodes (#quest/fate) ---
FATE_HEADER = "assets/fate/header.png"                    # judul "Fate Episodes" di atas daftar
FATE_ICONS = (                                             # cuma episode dengan ikon ini yang dikerjain
    "assets/fate/icon_reward.png",
    "assets/fate/icon_stats.png",
    "assets/fate/icon_skill.png",
    "assets/fate/icon_lvlcap.png",
)
FATE_SKIP_STORY = "assets/fate/skip_story.png"            # tombol SKIP emas di halaman cerita
FATE_SKIP_SUMMARY = "assets/fate/skip_summary.png"        # tombol Skip biru di popup Summary
FATE_POPUP_NO_BATTLE = "assets/fate/popup_no_battle.png"  # "There's no battle in this ... quest"
FATE_POPUP_USE_AP = "assets/fate/popup_use_ap.png"        # "Support summons aren't available here."
FATE_POPUP_CONTINUE = "assets/fate/popup_continue.png"    # "Continue playing?"
FATE_QUEST_RESULTS = "assets/fate/quest_results.png"      # judul QUEST RESULTS
FATE_COMPLETION_LOOT = "assets/fate/completion_loot.png"  # popup Completion Loot (ikon Skill)
FATE_SELECT_SUMMON = "assets/fate/select_summon.png"      # teks "Choose a Summon"
FATE_AUTO_SELECT = "assets/fate/auto_select.png"          # tombol Auto Select di konfirmasi party (party sendiri)
FATE_AUTO_SELECT_ADD = "assets/fate/auto_select_add.png"  # tombol Add di popup Auto Select
FATE_NEXT_PAGE = "assets/fate/next_page.png"              # tombol ▶ (halaman berikutnya) di bawah daftar
