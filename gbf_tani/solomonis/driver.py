"""Solomonis bot: reads the game's server responses (net.py) and acts with mouse events (cdp.Browser).

No JavaScript runs in the game page and no URL is typed: pages change only through clicks and reloads.
Coordinates come from research_notes.md (page 638 px wide) and are scaled to the real screenshot width.
"""
import os
import random
import re
import threading
import time

import cv2
import numpy as np

from gbf_tani.cdp import Browser, CdpError
from gbf_tani.solomonis import rules
from gbf_tani.solomonis.knowledge import BookLibrary, Knowledge, norm_name
from gbf_tani.solomonis.net import NetWatcher
from gbf_tani.solomonis.state import Expedition

BASE_WIDTH = 638


class Stopped(Exception):
    """Raised by click / reload once Stop was pressed, so nothing is clicked after "Berhenti"."""

# --- coordinates (page 638 px wide) -------------------------------------------
FIND_ME = (517, 458)
POPUP_ACTION = (410, 575)
POPUP_REMAIN = (198, 575)
POPUP_CLICK_TRIES = 3        # clicks on a Remain / action button before giving up
POPUP_ACTION_DX = 212        # action button (Challenge / Teleport / Enter) is this far right of Remain
REMAIN_PATH = os.path.join("assets", "solomonis", "popup_remain.png")
TEXT_TAP = (300, 580)
CHOICE_X, CHOICE_Y0, CHOICE_STEP = 140, 287, 87
BOOK_CARDS_Y = (270, 395, 520)
BOOK_X = 300
BOOK_SELECT = (303, 630)
ALLY_CARD1, ALLY_STEP, ALLY_COLS, ALLY_ROWS = (144, 244), 107, 4, 3
ALLY_NEXT_PAGE = (525, 350)
ALLY_CONFIRM = (408, 603)
ALLY_EFFECT_INSTEAD = (304, 673)
# "Choose a Character to Send Back": main 1-3, sub 1-2 cards and the Swap button (from a screenshot, ±10 px)
SEND_BACK_SLOTS = ((144, 382), (219, 382), (296, 382), (389, 382), (466, 382))
SEND_BACK_SWAP = (303, 531)
WEAPON_X = (242, 350, 458)
WEAPON_ROW_Y = {2: 280, 3: 280, 4: 280, 5: 345, 6: 345, 7: 345, 8: 410, 9: 410, 10: 410, 11: 475, 12: 475, 13: 475}
UNSEAL_CONFIRM = (408, 574)
SHOP_FINISH = (162, 693)
# shop screen (debug/bridge shots of 24 Dec): tabs, the list's Purchase buttons (row 1 / row 2), popups
SHOP_TAB_BOOKS, SHOP_TAB_ITEMS = (196, 216), (420, 216)
SHOP_BUY_X = 456
SHOP_ROWS = {"1": (386, 148), "2": (377, 138)}   # tab → (1st row's button y at the top, row step)
SHOP_LAST_ROW_Y = 624                            # last row's button y with the list scrolled to the bottom
SHOP_SCROLL_FAR = 2000
SHOP_CONFIRM = ((409, 600), (409, 653))       # "Purchase" in the popup (short / long item text)
SHOP_ERASE_CONFIRM = (411, 508)               # "Erase" in the short "Pay Sephira coins to erase…?" popup
SHOP_CLOSE_DX = 226                           # popup "Close" sits this far left of its confirm button
SHOP_OK = ((304, 565), (304, 593))            # "OK" on "Purchase Complete"
SHOP_LIST_CENTER = (304, 450)
CARRY_X, CARRY_Y0, CARRY_STEP, CARRY_VISIBLE = 300, 270, 123, 4   # Blank Guidebook cards
CARRY_CONFIRM = (304, 800)
ERASE_FILTER_Y0 = 285        # first card's y when the filter buttons row is shown (long book list)
ERASE_CURSED_PATH = os.path.join("assets", "solomonis", "erase_filter_cursed.png")
ATTACK = (430, 390)
AUTO_TOGGLE = (113, 420)
RESULT_OK = (304, 434)
RESULT_EXPEDITION = (304, 443)
WIPE_EXPEDITION = (304, 276)
# Reorder Party popup (Faldi's demo 25 Dec 2026): tap two portraits → they swap → Apply
REORDER_SLOTS = ((145, 450), (221, 450), (298, 450), (388, 450), (464, 450))   # main 1-3, sub 1-2
REORDER_APPLY = (410, 586)
REORDER_CANCEL = (198, 586)
START_AAP_PATH = os.path.join("assets", "solomonis", "start_aap.png")      # "AAP:" on the start popup
START_OK_PATH = os.path.join("assets", "solomonis", "start_ok.png")        # its OK button
ARC_CARD_PATH = os.path.join("assets", "solomonis", "arc_allotropic.png")  # zone card on the Evoking Solomonis page
# evoker emblems at the top of the start popup, offsets (page px) from the "AAP:" text; order as in the game
# (gbf.wiki trophy order: Maria Theresa, Caim, Nier, Estarriola, Fraux — the 5th is Fraux, seen 25 Dec 2026)
EVOKER_ICON_OFFSETS = ((-110, -645), (-32, -645), (48, -645), (126, -645), (204, -645))
EVOKER_ICON_ORDER = ("3040160000", "3040164000", "3040169000", "3040163000", "3040161000")
REORDER_TITLE_PATH = os.path.join("assets", "solomonis", "reorder_title.png")
REORDER_BUTTON_PATH = os.path.join("assets", "solomonis", "swap_order_button.png")  # "Swap Order" on the Status tab
PARTY_TAB_HANDLE = (70, 606)   # closed Status tab on the map's left edge → slides it out
PARTY_TAB_CLOSE = (480, 606)   # ◀ arrow on the open Status tab (the tab covers the lower map nodes)
REORDER_TRIES = 2              # per party order, then give up for this order
REORDER_MISSES = 8             # steps the Swap Order button may be missing before giving up on that order
CHAR_FILES = (os.path.join("data", "solomonis", "characters.json"),
              os.path.join("docs", "solomonis", "data", "wiki", "characters.json"))

# map: player marker template; node screen = player + MAP_SCALE * (node_pos - player_pos)
MARKER_OFFSET = (11, 81)
MAP_SCALE = 0.5684
MARKER_PATH = os.path.join("assets", "solomonis", "player_marker.png")
MARKER_SCALES = (0.9, 1.0, 1.1)
MARKER_THRESHOLD = 0.7       # masked match: real marker 0.82–0.95 (also in miasma), elsewhere ≤ 0.51
MARKER_FAILS_BEFORE_RELOAD = 2
PORTRAIT_HALF = 14           # half size (page px) of the learned portrait crop around the player node
PORTRAIT_THRESHOLD = 0.75

POPUP_NODE_TYPES = {1, 3, 4, 9, 10, 11}   # clicking these opens Remain / action popup
DEFAULT_WEAPON_ORDER = [11, 12, 13, 4, 5, 6, 7, 8, 9, 10, 2, 3]
RESULT_CHEST = (284, 560)     # expedition result page: the chest (tap → rewards)
DUNGEON_RESULT_TAPS = 15
LOSE_NEXT = (492, 395)        # "Next" on a lost battle (right of the field)
LOSE_NEXT_PATH = os.path.join("assets", "solomonis", "lose_next.png")
RESPONSE_TIMEOUT = 6
SHOP_MAX_BUYS = 8            # tries per shop visit (a missed click counts too)
NO_BATTLE_DATA_RELOAD = 6    # s on a battle page without its data before reloading it
BOOK_LIST_FRESH = 20         # s: a held-books list this recent means the book page is the erase page
BOOK_PAGE_RELOADS = 3        # reloads of an unreadable Blank Guidebook page before waiting for the player
SCREEN_TAP_AFTER = 4         # seconds waiting for a book / unseal screen before tapping the text once
UNKNOWN_PAGE_HINT = 10       # seconds on an unknown page before the "open the start popup" hint
BATTLE_READY_DELAY = 2.0     # seconds after the battle data arrives before pressing anything
ATTACK_BUTTON_PATH = os.path.join("assets", "solomonis", "attack_button.png")
ATTACK_GONE_WAIT = 3         # s waiting for the ATTACK button to vanish before the reload
ATTACK_THRESHOLD = 0.85      # button shown ≈ 1.0, anything else ≤ 0.62
STUCK_SECONDS = 60


class SolomonisBot:
    def __init__(self, port=9222, settings=None, log=print):
        self.settings = settings or {}
        self.log = log
        self.browser = Browser(port, "")
        self.state = Expedition()
        self.state.discard_patterns = list(self.settings.get("book_change", []))
        self.state.event_answers = dict(self.settings.get("event_answers") or {})
        self.state.book_prefs = dict(self.settings.get("books") or {})
        self.knowledge = Knowledge()
        self.state.knowledge = self.knowledge
        self.library = BookLibrary()   # every book effect seen → GUI book lists
        # setup lists matched by name too (curses listed under a placeholder id until the bot meets them)
        for mode in ("priority", "keep", "discard"):
            ids = self.state.book_prefs.get(mode) or []
            names = [self.library.name_of(x) for x in ids]
            self.state.book_prefs[mode + "_names"] = [norm_name(n) for n in names if n]
        self.lock = threading.Lock()
        self.watcher = NetWatcher(port, record_dir=self.settings.get("record_dir"))
        self.paused = threading.Event()
        self.stopped = threading.Event()
        self.scale = 1.0
        self.marker = None
        self.portrait = None
        self._modes = {}             # raid_id -> battle memory (survives the ATTACK + reload trick)
        self._last_progress = time.time()
        self._last_version = 0
        self._battle_loaded_at = 0.0
        self._reorder_tries = {}
        self._reorder_misses = {}   # party order → steps the Swap Order button was not on screen
        self.char_names = _load_char_names()

    # --- lifecycle ------------------------------------------------------------

    def start(self):
        self.browser.connect()
        marker = cv2.imread(MARKER_PATH)
        if marker is None:
            raise FileNotFoundError(f"template marker tidak ada: {MARKER_PATH}")
        self.marker = marker
        self.attack_tpl = cv2.imread(ATTACK_BUTTON_PATH)
        self.remain_tpl = cv2.imread(REMAIN_PATH)
        self.book_tpl = cv2.imread(os.path.join("assets", "solomonis", "book_select.png"))
        self.unseal_tpl = cv2.imread(os.path.join("assets", "solomonis", "unseal_title.png"))
        self.reorder_title_tpl = cv2.imread(REORDER_TITLE_PATH)
        self.reorder_button_tpl = cv2.imread(REORDER_BUTTON_PATH)
        self.start_aap_tpl = cv2.imread(START_AAP_PATH)
        self.start_ok_tpl = cv2.imread(START_OK_PATH)
        self.arc_card_tpl = cv2.imread(ARC_CARD_PATH)
        # optional: None until the "Next" button template exists
        self.lose_next_tpl = cv2.imread(LOSE_NEXT_PATH) if os.path.exists(LOSE_NEXT_PATH) else None
        self.erase_cursed_tpl = cv2.imread(ERASE_CURSED_PATH) if os.path.exists(ERASE_CURSED_PATH) else None
        if self.book_tpl is None or self.unseal_tpl is None or self.reorder_title_tpl is None \
                or self.reorder_button_tpl is None:
            raise FileNotFoundError("template layar buku / unseal tidak ada di assets/solomonis")
        if self.remain_tpl is None:
            raise FileNotFoundError(f"template tombol Remain tidak ada: {REMAIN_PATH}")
        if self.attack_tpl is None:
            raise FileNotFoundError(f"template tombol ATTACK tidak ada: {ATTACK_BUTTON_PATH}")
        hsv = cv2.cvtColor(marker, cv2.COLOR_BGR2HSV)
        arrow = ((hsv[:, :, 1] > 60) & (hsv[:, :, 0] > 80) & (hsv[:, :, 0] < 110)) | (hsv[:, :, 2] > 200)
        self.marker_mask = arrow.astype(np.uint8) * 255
        self.scale = self.browser.screenshot().shape[1] / BASE_WIDTH
        threading.Thread(target=self._read_loop, daemon=True).start()
        self.log("🚀 Bot Solomonis jalan (baca data jaringan, klik pakai mouse event)")
        while not self.stopped.is_set():
            if self.paused.is_set():
                time.sleep(0.5)
                continue
            try:
                self.step()
            except Stopped:
                break
            except CdpError as e:
                self.log(f"⚠️ Browser: {e}")
                time.sleep(3)
            time.sleep(0.4)
        self.watcher.stop.set()

    def _read_loop(self):
        for path, request, response in self.watcher.events():
            if self.stopped.is_set():
                return
            with self.lock:
                try:
                    changed = self.state.apply(path, request, response)
                except Exception as e:  # odd response must not kill the reader
                    self.log(f"⚠️ Gagal baca {path}: {type(e).__name__}: {e}")
                    continue
                try:
                    self.library.learn(list(self.state.book_offer) + list(self.state.owned.values()))
                except OSError:
                    pass
            if "party_deck" in changed and self.state.party_deck:
                self._save_party_scan(self.state.party_deck)
            if "battle_start" in changed:
                self._battle_loaded_at = time.time()
            if "event" in changed:
                sid = self.state.current_special()
                if sid is not None and self.knowledge.learn(sid, self.state.map_id, self.state.current,
                                                            self.state.event_choices):
                    self.log(f"🧠 Catat special event {sid}: {self.knowledge.name(sid)} "
                             f"(map {self.state.map_id}, node {self.state.current})")
            if "battle_start" in changed and self.state.battle is not None:
                # page (re)loaded → full auto is off again
                self._modes.setdefault(self.state.battle.raid_id, {})["auto_on"] = False

    # --- one decision ---------------------------------------------------------------

    def step(self):
        page = self.current_page()
        self._check_stuck()
        if page.startswith("raid"):
            self.do_battle()
        elif page.startswith("result"):
            self.do_result(page)
        elif page.startswith("arcarum3/dungeon_result"):
            self.do_dungeon_result()
        elif page.startswith("arcarum3/dungeon"):
            self.do_dungeon()
        elif page.startswith("arcarum3/book"):
            # the same Blank Guidebook page serves the start-of-run pick and the spring's erase; the
            # book list the page loaded tells which one it is
            fresh = time.time() - self.state.book_list_time < BOOK_LIST_FRESH
            if self.state.erase_pending or (self.state.last_book_list == "held" and fresh):
                self.do_erase()
            else:
                self.do_carryover()
        elif not self.start_expedition() and not self.open_zone(page):
            # page loads and battle transitions pass through unknown pages → hint only when it stays
            since = getattr(self, "_unknown_since", None) or time.time()
            self._unknown_since = since
            if time.time() - since > UNKNOWN_PAGE_HINT and not getattr(self, "_start_hint", False):
                self.log("⏳ Buka popup mulai ekspedisi (pilih party → popup AAP + OK) atau peta ekspedisi")
                self._start_hint = True
            time.sleep(2)
            return
        self._unknown_since = None

    def open_zone(self, page):
        """Evoking Solomonis page (#arcarum3): click the Allotropic Microcosm card → the start popup opens."""
        if page.split("/")[0] != "arcarum3" or self.arc_card_tpl is None:
            return False
        found = self._find_template(self.browser.screenshot(), self.arc_card_tpl, 0.85)
        if found is None:
            return False
        # AAP short is fine (Faldi): the game's auto recovery refills it when the zone is opened
        self.log("🗺️ Halaman Evoking Solomonis → buka Allotropic Microcosm")
        self.click_raw(found[0])
        end = time.time() + 10
        while time.time() < end and not self.stopped.is_set():
            time.sleep(1)
            if self._find_template(self.browser.screenshot(), self.start_aap_tpl, 0.85) is not None:
                return True
        self.log("⚠️ Popup mulai ekspedisi belum muncul")
        return True

    def start_expedition(self):
        """The 'start expedition' popup (party, blessings, AAP cost, Cancel / OK) is on screen → right
        Evoker selected → press OK."""
        if self.start_aap_tpl is None or self.start_ok_tpl is None:
            return False
        shot = self.browser.screenshot()
        aap = self._find_template(shot, self.start_aap_tpl, 0.85)   # real popup 0.9-1.0, others ≤ 0.77
        if aap is None:
            return False
        ok = self._find_template(shot, self.start_ok_tpl, 0.8)
        if ok is None:
            return False
        s = self.state
        if s.aap is not None and s.aap_cost is not None and s.aap < s.aap_cost:
            self.log(f"ℹ️ AAP {s.aap}/{s.aap_cost} → lanjut, auto recovery game yang ngisi")
        if not self._select_evoker(aap):
            self.stopped.set()
            return True
        self.log("🚩 Popup mulai ekspedisi → OK")
        self._start_hint = False
        # a new expedition: per-run bookkeeping starts over (the state resets itself on start_dungeon)
        self._reorder_tries, self._reorder_misses = {}, {}
        self._move_fails = 0
        self.click_raw(ok[0])
        end = time.time() + 20
        while time.time() < end and not self.stopped.is_set():
            if self.current_page().startswith(("arcarum3/book", "arcarum3/dungeon")):
                return True
            time.sleep(1)
        self.log("⚠️ Ekspedisi belum kebuka setelah OK (AAP cukup?)")
        return True

    def _select_evoker(self, aap):
        """Make the popup show the setup's Evoker. Returns False when it can't be made sure.

        The popup sends the shown Evoker's party list (deck_combination_list) whenever an emblem is
        picked, so each try is checked against the data instead of a guessed emblem order."""
        wanted = str(self.settings.get("evoker") or "")
        if not wanted:
            return True
        s = self.state
        self._wait_until(lambda: s.popup_evoker is not None, 3)
        if s.popup_evoker is None and wanted in EVOKER_ICON_ORDER:
            # popup was already open when the bot started → its data came before; picking an emblem
            # makes the game send the party list again
            dx, dy = EVOKER_ICON_OFFSETS[EVOKER_ICON_ORDER.index(wanted)]
            (ax, ay), f = aap
            self.click_raw((ax + dx * f, ay + dy * f))
            self._wait_until(lambda: s.popup_evoker is not None, 4)
        shown = s.popup_evoker
        if shown is None:
            self.log("⚠️ Data party di popup gak kebaca → pakai evoker yang lagi dipilih di popup")
            return True
        if shown == wanted:
            return True
        self.log(f"🔁 Popup nunjukin {self.name_of(shown) or shown} → cari {self.name_of(wanted) or wanted}")
        order = list(range(len(EVOKER_ICON_OFFSETS)))
        if wanted in EVOKER_ICON_ORDER:          # best guess first
            order.remove(EVOKER_ICON_ORDER.index(wanted))
            order.insert(0, EVOKER_ICON_ORDER.index(wanted))
        (ax, ay), f = aap
        for i in order:
            if i < len(s.popup_groups) and s.popup_groups[i] == s.popup_group:
                continue                         # the emblem already shown
            s.popup_evoker = None
            dx, dy = EVOKER_ICON_OFFSETS[i]
            self.click_raw((ax + dx * f, ay + dy * f))
            if not self._wait_until(lambda: s.popup_evoker is not None, 4):
                continue
            if s.popup_evoker == wanted:
                self.log(f"✅ Evoker {self.name_of(wanted) or wanted} kepilih")
                time.sleep(1.0)
                return True
        self.log(f"❌ Evoker {self.name_of(wanted) or wanted} gak ketemu di popup → bot berhenti")
        return False

    def current_page(self):
        history = self.browser.send("Page.getNavigationHistory")
        entries = history.get("entries") or []
        idx = history.get("currentIndex", -1)
        url = entries[idx].get("url", "") if 0 <= idx < len(entries) else ""
        return url.split("#", 1)[1] if "#" in url else ""

    def _check_stuck(self):
        if self.state.version != self._last_version:
            self._last_version = self.state.version
            self._last_progress = time.time()
        elif time.time() - self._last_progress > STUCK_SECONDS:
            self.log(f"⏰ {STUCK_SECONDS} detik gak ada respons game → reload")
            self.reload()
            self._last_progress = time.time()
            time.sleep(5)

    # --- dungeon screens ------------------------------------------------------------

    def do_carryover(self):
        """Blank Guidebook page at the start of a run: pick the inheritance book and Confirm."""
        books = self.state.carryover_choices
        idx, reason = rules.pick_carryover(books)
        if idx is None:
            n = self._book_reloads = getattr(self, "_book_reloads", 0) + 1
            if n > BOOK_PAGE_RELOADS:
                if n == BOOK_PAGE_RELOADS + 1:
                    self.log("⏸️ Halaman buku gak kebaca setelah beberapa reload → pilih sendiri, bot nunggu")
                self._wait_change(15)
                return
            self.log(f"📗 {reason} → reload")
            self.reload()
            time.sleep(5)
            return
        self._book_reloads = 0
        self.log(f"📗 {reason}")
        slot = idx
        if idx >= CARRY_VISIBLE:
            # bring the card up to the last visible slot
            pixels = (idx - (CARRY_VISIBLE - 1)) * CARRY_STEP * self.scale
            self.browser.scroll(CARRY_X * self.scale, 500 * self.scale, pixels)
            time.sleep(1)
            slot = CARRY_VISIBLE - 1
        version = self.state.version
        self.click((CARRY_X, CARRY_Y0 + slot * CARRY_STEP))
        time.sleep(0.8)
        self.click(CARRY_CONFIRM)
        if self._wait_change(RESPONSE_TIMEOUT, since=version):
            self.state.carryover_choices = []
            time.sleep(4)
        else:
            self.log("⚠️ Buku warisan belum kekirim → reload, coba lagi")
            self.reload()
            time.sleep(5)

    def do_erase(self):
        """Spring event: "Choose a guidebook effect to erase" → erase the held effect worth least, Confirm."""
        s = self.state
        if s.last_book_list != "held" or time.time() - s.book_list_time > BOOK_LIST_FRESH:
            # the page's own list (sent as it opens) isn't here yet → never pick from an old list
            self._wait_change(4)
            if s.last_book_list != "held" or time.time() - s.book_list_time > BOOK_LIST_FRESH:
                return
        idx, reason = rules.pick_erase(s.erase_list, s.owned, s.book_prefs)
        if idx is None:
            self.log(f"📕 {reason} → tunggu")
            self._wait_change(5)
            return
        self.log(f"📕 Mata air: {reason}")
        # a long list shows filter buttons (Unique / Rare / Normal / Cursed) and starts lower; a curse is
        # picked from the Cursed filter so it is near the top instead of far down the list
        y0 = CARRY_Y0
        tpl = getattr(self, "erase_cursed_tpl", None)
        found = self._find_template(self.browser.screenshot(), tpl, 0.85) if tpl is not None else None
        if found is not None:
            y0 = ERASE_FILTER_Y0
            if s.erase_list[idx].rarity == rules.ERASE_CURSE_RARITY:
                curses = [i for i, b in enumerate(s.erase_list) if b.rarity == rules.ERASE_CURSE_RARITY]
                self.click_raw(found[0])
                time.sleep(1.2)
                self._save_shot(self.browser.screenshot(), "erase_filter")
                idx = curses.index(idx)
        if not self._click_book_card(idx, y0):
            return
        self._save_shot(self.browser.screenshot(), "erase_pick")   # to check the picked card later
        page = self.current_page()
        self.click(CARRY_CONFIRM)
        for _ in range(2):           # a confirm popup may come first → its OK
            end = time.time() + 5
            while time.time() < end and self.current_page() == page:
                time.sleep(0.5)
            if self.current_page() != page:
                s.erase_pending = False
                time.sleep(2)
                return
            shot = self.browser.screenshot()
            ok = self._find_template(shot, self.start_ok_tpl, 0.8) if self.start_ok_tpl is not None else None
            if ok is not None:
                self.click_raw(ok[0])
        self._save_shot(self.browser.screenshot(), "erase")
        self.log("⏸️ Hapus buku belum kelar → selesain sendiri, bot nunggu")
        self._wait_change(30)

    def _click_book_card(self, idx, y0=None):
        """Blank Guidebook list: scroll card idx into view and click it. y0 = first card's y."""
        y0 = CARRY_Y0 if y0 is None else y0
        slot = idx
        if idx >= CARRY_VISIBLE:
            pixels = (idx - (CARRY_VISIBLE - 1)) * CARRY_STEP * self.scale
            self.browser.scroll(CARRY_X * self.scale, 500 * self.scale, pixels)
            time.sleep(1)
            slot = CARRY_VISIBLE - 1
        self.click((CARRY_X, y0 + slot * CARRY_STEP))
        time.sleep(0.8)
        return True

    def do_dungeon(self):
        s = self.state
        self._book_reloads = 0
        if s.change_pending:
            if not getattr(self, "_change_logged", False):
                self.log("⏸️ Layar ganti buku (bunga aneh) belum dipetakan → pilih sendiri, bot nunggu")
                self._change_logged = True
            self._wait_change(10)
            return
        self._change_logged = False
        if s.book_offer:
            return self.pick_book()
        if s.send_back:
            return self.do_send_back()
        if s.ally_offer:
            return self.pick_ally()
        if s.weapon_offer:
            return self.unseal_weapon()
        if s.summon_offer:
            if not getattr(self, "_summon_logged", False):
                self.log("⏸️ Layar unseal summon belum dipetakan → buka manual ya, bot lanjut setelahnya "
                         "(screenshot + data disimpan buat dipetakan)")
                self._save_shot(self.browser.screenshot(), "summon_unseal")
                self._summon_logged = True
            self._wait_change(30)
            return
        self._summon_logged = False
        cur = s.nodes.get(s.current)
        if s.pending_warp is None and cur is not None and cur.type == 9 and s.dungeon_status in (3, 7):
            # standing on a teleporter with its popup open but the destination wasn't seen
            # (e.g. bot started after it was sent): teleporters come in pairs → take the other one
            others = [n.id for n in s.nodes.values() if n.type == 9 and n.id != cur.id]
            if len(others) == 1:
                s.pending_warp = others[0]
        if s.pending_warp is not None:
            return self.do_teleporter()
        if s.event_choices:
            return self.pick_event()
        if s.shop_open:
            return self.do_shop()
        if s.dungeon_status in (3, 7):
            self.click(TEXT_TAP)  # dialogue still running → advance
            self._wait_change(2)
            return
        if s.need_refresh and not s.event_choices and not s.book_offer and s.dungeon_status == 2:
            self.log("🔄 Researcher beres → reload peta biar portal palsu hilang")
            s.need_refresh = False
            self.reload()
            time.sleep(5)
            return
        if not s.map_loaded:
            self.log("🔄 Peta belum kebaca → reload sekali")
            self.reload()
            time.sleep(5)
            return
        if self.fix_party_order():
            return
        if s.party_tab_open:
            # the Status tab covers the bottom of the map → node clicks would hit portraits
            version = s.version
            self.click(PARTY_TAB_CLOSE)
            if not self._wait_change(RESPONSE_TIMEOUT, since=version) or s.party_tab_open:
                self.log("⚠️ Tab Status gak ketutup")
            time.sleep(0.8)
            return
        self.move()

    # --- party order (evoker books need the evoker as a MAIN ally) -------------------------------

    def fix_party_order(self):
        """Swap an evoker from sub to main when we own their "(Only if X is a main ally)" book.
        Returns True when it did something on screen (the caller re-reads the state next step)."""
        s = self.state
        swap = self.settings.get("evoker_swap") or {}
        wanted = rules.evoker_names(s.owned) if swap.get("enabled", True) else set()
        lineup = list((self.settings.get("lineups") or {}).get(str(s.phase())) or [])
        allies = self._party_as_setup_ids(s.npc_party(), lineup)
        lineup = rules.apply_alternates(lineup, [a["char"] for a in allies], self.settings.get("alternates") or {},
                                        self.settings.get("alternate_phases") or {}, s.phase())
        evoker = str(self.settings.get("evoker") or "")
        has_book = bool(evoker) and (self.name_of(evoker) or "").lower() in wanted
        replace = swap.get("replace") or "auto"
        if has_book and replace != "auto":
            moved = rules.lineup_with_evoker(lineup, evoker, replace)
            if moved is not None:
                lineup = moved                      # the player chose who the evoker replaces
        plan = None
        if wanted and len(allies) > rules.MAIN_SLOTS and (replace == "auto" or not any(lineup)):
            plan = rules.plan_party_swap(allies, self.name_of, wanted,
                                         never_front=self.settings.get("never_front", []),
                                         priority=self.settings.get("ally_priority_names", []))
        if plan is None and any(lineup) and len(allies) > 1:
            protected = {a["char"] for a in allies[:rules.MAIN_SLOTS]
                         if (self.name_of(a["char"]) or "").lower() in wanted}
            plan = rules.plan_lineup_swap(allies, lineup, protected)
            if plan is not None:
                a, b, _ = plan
                plan = (a, b, f"formasi fase {s.phase()}: {self.name_of(allies[b]['char']) or '?'} ↔ "
                              f"{self.name_of(allies[a]['char']) or '?'}")
        if plan is None:
            return False
        order = tuple(a["npc"] for a in allies)
        if self._reorder_tries.get(order, 0) >= REORDER_TRIES:
            return False
        misses = self._reorder_misses.get(order, 0)
        if misses >= REORDER_MISSES:
            return False
        done = self.reorder_party(*plan, quiet=misses > 0)
        if done:
            self._reorder_tries[order] = self._reorder_tries.get(order, 0) + 1
        else:
            # Swap Order not on screen yet (an event text / unseal result still up) → try again later
            self._reorder_misses[order] = misses + 1
        return done

    def _party_as_setup_ids(self, allies, lineup):
        """Party members whose id isn't in the formation but share a name with one there (party_status can
        show another version's image id, e.g. after a bot restart) get the formation's id."""
        known = set(self.state.npc_chars.values())
        by_name = {}
        for cid in list(lineup) + [str(x) for x in self.settings.get("alternates", {}) or {}]:
            name = (self.name_of(cid) or "").lower() if cid else ""
            if name:
                by_name.setdefault(name, cid)
        out = []
        for a in allies:
            cid = a["char"]
            if cid not in lineup and cid not in known:
                same = by_name.get((self.name_of(cid) or "").lower())
                if same and same not in [x["char"] for x in allies]:
                    a = dict(a, char=same)
            out.append(a)
        return out

    def reorder_party(self, sub, main, why, quiet=False):
        found = self._find_template(self.browser.screenshot(), self.reorder_button_tpl, 0.8)
        if found is None and not self.state.party_tab_open:
            self.click(PARTY_TAB_HANDLE)
            time.sleep(1.8)
            found = self._find_template(self.browser.screenshot(), self.reorder_button_tpl, 0.8)
        if found is None:
            if not quiet:
                self.log("⚠️ Tombol Swap Order belum kelihatan → coba lagi nanti")
            return False
        self.click_raw(found[0])
        if not self._reorder_open(8):
            self.log("⚠️ Popup Reorder Party gak muncul")
            return True
        self.log(f"🔀 Tuker party: {why}")
        self.click(REORDER_SLOTS[sub])
        time.sleep(0.7)
        self.click(REORDER_SLOTS[main])
        time.sleep(0.9)
        before = self.state.last_sort
        self.click(REORDER_APPLY)
        end = time.time() + RESPONSE_TIMEOUT + 4
        while time.time() < end and self.state.last_sort is before:
            time.sleep(0.3)
        if self.state.last_sort is before:
            self.log("⚠️ Urutan party gak kekirim → Cancel")
            if self._reorder_open(1):
                self.click(REORDER_CANCEL)
            return True
        names = [self.name_of(a["char"]) or "?" for a in self.state.npc_party()]
        self.log(f"   ✅ Main: {', '.join(names[:rules.MAIN_SLOTS])} | Sub: {', '.join(names[rules.MAIN_SLOTS:]) or '-'}")
        time.sleep(1.5)
        if self._reorder_open(0.5):    # popup still up after the reply → close it
            self.click(REORDER_CANCEL)
        return True

    def _reorder_open(self, timeout):
        end = time.time() + timeout
        while True:
            if self._find_template(self.browser.screenshot(), self.reorder_title_tpl, 0.8) is not None:
                time.sleep(0.4)
                return True
            if time.time() >= end:
                return False
            time.sleep(0.4)

    def _save_party_scan(self, deck):
        """Party / grid / summons seen in the game's own data → data/solomonis/party_scan.json for the GUI."""
        from gbf_tani.solomonis.setup import save_scan, scan_from_deck
        scan = scan_from_deck(deck, self.settings.get("evoker") or None)
        if scan is None:
            return
        try:
            save_scan(scan)
        except OSError as e:
            self.log(f"⚠️ Gagal simpan party: {e}")
            return
        self.log(f"📋 Party kebaca: {scan['party']} ({len(scan['weapons'])} senjata, {len(scan['summons'])} summon)")

    def name_of(self, char_id):
        return self.state.npc_names.get(char_id) or self.char_names.get(char_id)

    def move(self):
        s = self.state
        path, reason = rules.plan_route(s)
        if not path:
            self.log(f"🧭 {reason}")
            time.sleep(2)
            return
        target = s.nodes[path[0]]
        point = self.node_on_screen(target)
        if point is None:
            self._marker_fails = getattr(self, "_marker_fails", 0) + 1
            if self._marker_fails == 1:
                # often a closing event text is still on screen → tap it away first
                self.log("💬 Penanda gak kelihatan → tap teks dulu (mungkin dialog event belum ketutup)")
                self.click(TEXT_TAP)
                time.sleep(1.5)
            elif self._marker_fails > MARKER_FAILS_BEFORE_RELOAD + 1:
                self.log("🔄 Penanda pemain tetap gak ketemu → reload peta")
                self.reload()
                self._marker_fails = 0
                time.sleep(5)
            else:
                self.log("🔎 Penanda pemain gak ketemu → Find Me")
                self.click(FIND_ME)
                time.sleep(1.5)
            return
        self._marker_fails = 0
        self.log(f"🧭 Jalan ke node {target.id} ({target.label}) — {reason}")
        version, before = s.version, s.current
        self.click_raw(point)
        if target.type in POPUP_NODE_TYPES and target.type != 9:
            # specials / strong foes we don't want yet: Remain (pass by); others: fight / enter
            if target.type == 10:
                fight, why = rules.special_plan(target, s)[0], rules.special_plan(target, s)[2]
            elif target.type in rules.FOE_NODE_VALUE:
                fight, _, why = rules.foe_plan(target, s)
            else:
                fight, why = True, "boss"
            self.log(f"   {'⚔️ lawan' if fight else '🚶 Remain'} — {why}")
            if target.type == 10:
                self.answer_popup(stay=not fight, timeout=3, quiet=True)
            else:
                self.answer_popup(stay=not fight)
        if not self._wait_change(RESPONSE_TIMEOUT, since=version):
            self._move_fails = getattr(self, "_move_fails", 0) + 1
            if self._move_fails >= 3:
                self.log("🔄 Klik node 3x gak direspons → reload peta (posisi di data mungkin beda sama layar)")
                self.reload()
                self._move_fails = 0
                time.sleep(5)
            else:
                self.log("⚠️ Klik node gak direspons, coba lagi")
        else:
            self._move_fails = 0
            # quest/init_list arrives before move_node → wait for the move itself, else the next step
            # sees the old position and clicks the same node again while the battle loads
            self._wait_until(lambda: s.current != before, 2.5)

    def answer_popup(self, stay, timeout=6, quiet=False):
        """Remain / action popup (fight, enter, teleport): wait until it shows, then press the right button."""
        end = time.time() + timeout
        last, clicks = None, 0
        while time.time() < end or clicks:
            found = self._find_template(self.browser.screenshot(), self.remain_tpl, 0.85)
            if found is None:
                if clicks:
                    return True                 # popup closed → the click went in
                last = None
                time.sleep(0.4)
                continue
            (x, y), f = found
            # the popup slides in: click only once the button sits still (two looks at the same spot),
            # else the click lands on the moving button's edge and the game drops it
            if last is None or abs(last[0] - x) > 2 or abs(last[1] - y) > 2:
                last = (x, y)
                time.sleep(0.3)
                continue
            if clicks >= POPUP_CLICK_TRIES:
                self.log("⚠️ Tombol popup udah diklik beberapa kali tapi popup masih ada")
                return False
            point = (x, y) if stay else (x + POPUP_ACTION_DX * f, y)
            self.click_raw(point)
            clicks += 1
            time.sleep(1.2)
        if not quiet:
            self.log("⚠️ Popup Remain/aksi gak muncul")
        return False

    def _wait_screen(self, tpl, name, timeout=12):
        """Wait until a screen's marker (title / button) is fully shown, then a short settle."""
        start = time.time()
        tapped = False
        while time.time() < start + timeout:
            if self._find_template(self.browser.screenshot(), tpl, 0.8) is not None:
                time.sleep(0.6)
                return True
            if not tapped and time.time() > start + SCREEN_TAP_AFTER:
                # an event / reward text often has to be tapped away before the screen opens
                self.click(TEXT_TAP)
                tapped = True
            time.sleep(0.4)
        self.log(f"⚠️ {name} belum muncul → tap teks dulu")
        self.click(TEXT_TAP)
        return False

    def _find_template(self, shot, tpl, threshold):
        """Centre and scale of the best match of tpl (scaled to the page) or None."""
        best = (0.0, None, None)
        for k in (0.95, 1.0, 1.05):
            f = self.scale * k
            t = cv2.resize(tpl, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            _, sc, _, lc = cv2.minMaxLoc(cv2.matchTemplate(shot, t, cv2.TM_CCOEFF_NORMED))
            if sc > best[0]:
                best = (sc, (lc[0] + t.shape[1] / 2, lc[1] + t.shape[0] / 2), f)
        return (best[1], best[2]) if best[0] >= threshold else None

    def do_teleporter(self):
        go, reason = rules.teleport_choice(self.state)
        self.log(f"🌀 Teleporter: {'TELEPORT' if go else 'tetap di sini'} — {reason}")
        version = self.state.version
        if self.answer_popup(stay=not go):
            self._wait_change(RESPONSE_TIMEOUT, since=version)

    def node_on_screen(self, node):
        """Screen point of `node`, found from the player's position on the map. None if not found."""
        shot = self.browser.screenshot()
        self.scale = shot.shape[1] / BASE_WIDTH
        cur = self.state.nodes.get(self.state.current)
        if cur is None:
            return None
        player = self._find_player(shot)
        if player is None:
            return None
        px, py = player
        x = px + MAP_SCALE * self.scale * (node.x - cur.x)
        y = py + MAP_SCALE * self.scale * (node.y - cur.y)
        h, w = shot.shape[:2]
        if not (10 < x < w - 10 and 60 < y < h - 120):
            return None
        return int(x), int(y)

    def _find_player(self, shot):
        """Player node on screen: blue arrow marker first, else the portrait learned from an earlier match."""
        score, loc, size = 0.0, None, None
        for k in MARKER_SCALES:  # marker bobs → try a few sizes; mask = only the arrow's own pixels,
            f = self.scale * k     # so the background (grass, purple miasma tint) doesn't count
            tpl = cv2.resize(self.marker, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            mask = cv2.resize(self.marker_mask, None, fx=f, fy=f, interpolation=cv2.INTER_NEAREST)
            res = cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
            res[~np.isfinite(res)] = -1
            _, sc, _, lc = cv2.minMaxLoc(res)
            if sc > score:
                score, loc, size = sc, lc, f
        if score >= MARKER_THRESHOLD:
            px = loc[0] + MARKER_OFFSET[0] * size
            py = loc[1] + MARKER_OFFSET[1] * size
            self._learn_portrait(shot, px, py)
            return px, py
        if self.portrait is not None:
            res = cv2.matchTemplate(shot, self.portrait, cv2.TM_CCOEFF_NORMED)
            _, sc, _, lc = cv2.minMaxLoc(res)
            if sc >= PORTRAIT_THRESHOLD:
                h, w = self.portrait.shape[:2]
                return lc[0] + w / 2, lc[1] + h / 2
            self.log(f"   (penanda {score:.2f}, potret {sc:.2f})")
        else:
            self.log(f"   (penanda {score:.2f}, potret belum ada)")
        self._save_miss(shot)
        return None

    def _learn_portrait(self, shot, px, py):
        """Remember the player's portrait around the node; it does not bob like the arrow."""
        r = int(PORTRAIT_HALF * self.scale)
        x0, y0, x1, y1 = int(px) - r, int(py) - r, int(px) + r, int(py) + r
        if x0 >= 0 and y0 >= 0 and x1 <= shot.shape[1] and y1 <= shot.shape[0]:
            self.portrait = shot[y0:y1, x0:x1].copy()

    def _save_shot(self, shot, name):
        folder = os.path.join("debug", "solomonis")
        os.makedirs(folder, exist_ok=True)
        cv2.imwrite(os.path.join(folder, f"{name}_{time.strftime('%H%M%S')}.png"), shot)

    def _save_miss(self, shot):
        folder = os.path.join("debug", "solomonis")
        os.makedirs(folder, exist_ok=True)
        cv2.imwrite(os.path.join(folder, f"marker_miss_{time.strftime('%H%M%S')}.jpg"), shot,
                    [cv2.IMWRITE_JPEG_QUALITY, 80])

    def pick_book(self):
        s = self.state
        best, scored = rules.pick_book(s.book_offer, s.owned, s.book_prefs)
        if best is None:
            return
        idx = s.book_offer.index(best)
        offer = s.book_offer
        picked = lambda: s.book_offer is not offer   # cleared, or the next offer came with the reply
        if not self._wait_screen(self.book_tpl, "layar pilih buku"):
            # an "Effect obtained" screen of an earlier pick may be up: the tap above sends that pick
            self._wait_until(picked, RESPONSE_TIMEOUT)
            return
        self.log(f"📘 Ambil buku: {best.text} ({scored[0][2]})")
        self.click((BOOK_X, BOOK_CARDS_Y[min(idx, 2)]))
        time.sleep(0.8)
        self.click(BOOK_SELECT)
        # the game first shows "Effect obtained"; the pick is only sent once that screen is tapped away
        for tap in (BOOK_SELECT, TEXT_TAP, TEXT_TAP):
            if self._wait_until(picked, 2.5):
                time.sleep(1.0)
                return
            self.click(tap)
        if not self._wait_until(picked, 2.5):
            self.log("⚠️ Buku belum kepilih (game gak respons) → coba lagi")

    def pick_event(self):
        s = self.state
        choices = s.event_choices
        choice, reason = rules.pick_event(choices, s)
        if choice is None:
            choice = next((c for c in choices if not c.get("is_disabled")), None)
            reason += " → ambil pilihan pertama"
        if choice is None:
            return
        i, n = choices.index(choice), len(choices)
        y = CHOICE_Y0 + CHOICE_STEP * (i - (n - 1) / 2)
        self.log(f"❓ Event: pilih '{choice.get('title')}' — {reason}")
        version = s.version
        # the choice buttons show only after the event text has run → tap the text, then the choice;
        # a long text needs more than one tap, so retry a few times before giving up
        for _ in range(3):
            self.click(TEXT_TAP)
            time.sleep(1.5)
            self.click((CHOICE_X, y))
            if self._wait_change(2.5, since=version):
                return
        self.log("⚠️ Tombol pilihan belum muncul, coba lagi")

    def pick_ally(self):
        s = self.state
        offer = s.ally_offer
        npcs = offer["npc_list"]
        priority = [str(x) for x in self.settings.get("ally_priority", [])]
        idx, why = None, ""
        for rank, char_id in enumerate(priority, 1):
            found = [i for i, n in enumerate(npcs) if str(n.get("image_id", "")).startswith(char_id)]
            if found:
                idx, why = found[0], f"prioritas #{rank}"
                break
        if idx is not None and offer["full"] and not s.has_dead():
            # party full: only worth it when the newcomer ranks above the member who would be sent back
            lineup = list((self.settings.get("lineups") or {}).get(str(s.phase())) or [])
            evoker = str(self.settings.get("evoker") or "")
            members = [a["char"] for a in self._party_as_setup_ids(s.npc_party(), lineup) if a["char"] != evoker]
            worst = max((self._ally_rank(c, lineup) for c in members), default=-1)
            if members and self._ally_rank(priority[rank - 1], lineup) >= worst:
                idx = None
        if idx is None and offer["full"] and not s.has_dead():
            self.log("👥 Party penuh, gak ada karakter incaran → jadi buku")
            self.click(ALLY_EFFECT_INSTEAD)
            self._wait_change(RESPONSE_TIMEOUT)
            return
        if idx is None:
            idx, why = 0, "gak ada yang di prioritas → yang pertama"
        page, pos = divmod(idx, ALLY_COLS * ALLY_ROWS)
        row, col = divmod(pos, ALLY_COLS)
        char = str(npcs[idx].get("image_id") or "").split("_")[0]
        self.log(f"👥 Ambil ally {self.name_of(char) or char} ({why}; {len(npcs)} ditawarin)")
        for _ in range(page):
            self.click(ALLY_NEXT_PAGE)
            time.sleep(1)
        self.click((ALLY_CARD1[0] + col * ALLY_STEP, ALLY_CARD1[1] + row * ALLY_STEP))
        time.sleep(0.8)
        self.click(ALLY_CONFIRM)
        self._wait_change(RESPONSE_TIMEOUT)

    def do_shop(self):
        """Shop open: buy by rules.shop_plan (buffs → scrolls at 1000+ coins → erase only for a discarded
        curse), one at a time, then Finish Shopping. A scroll opens its screen right away; the shop comes
        back after it."""
        s = self.state
        bought = self._shop_bought = getattr(self, "_shop_bought", set())
        tries = self._shop_tries = getattr(self, "_shop_tries", 0) + 1
        if tries <= SHOP_MAX_BUYS and s.coins >= rules.SHOP_COINS and "2" not in s.shop_lists:
            self.click(SHOP_TAB_ITEMS)          # the items tab is only sent once it is opened
            self._wait_change(4)
            return
        plan = rules.shop_plan(s.shop_lists, s, bought) if tries <= SHOP_MAX_BUYS else []
        if plan:
            tab, item, why = plan[0]
            if s.shop_tab != tab:
                self.click(SHOP_TAB_BOOKS if tab == "1" else SHOP_TAB_ITEMS)
                self._wait_change(4)
                return
            return self._shop_buy(item, why)
        self.log(f"🛒 Shop beres (koin {s.coins}) → Finish Shopping")
        self._shop_tries, self._shop_bought = 0, set()
        self.click(SHOP_FINISH)
        if not self._wait_until(lambda: not s.shop_open, RESPONSE_TIMEOUT):
            s.shop_open = False        # left some other way; the next lineup reply reopens it
        time.sleep(1.5)

    def _shop_row(self, tab, idx, count):
        """Screen point of row idx's Purchase / Erase button: the first two rows with the list scrolled to
        the top, the last three with it scrolled to the bottom (lists hold 4–5 rows). None = not reachable."""
        top, step = SHOP_ROWS[tab]
        x, cx, cy = SHOP_BUY_X * self.scale, SHOP_LIST_CENTER[0] * self.scale, SHOP_LIST_CENTER[1] * self.scale
        if idx < 2:
            self.browser.scroll(cx, cy, -SHOP_SCROLL_FAR * self.scale)
            time.sleep(1)
            return SHOP_BUY_X, top + idx * step
        from_end = count - 1 - idx
        if from_end > 2:
            return None
        self.browser.scroll(cx, cy, SHOP_SCROLL_FAR * self.scale)
        time.sleep(1)
        return SHOP_BUY_X, SHOP_LAST_ROW_Y - from_end * step

    def _shop_buy(self, item, why):
        s = self.state
        tab = s.shop_tab
        listed = s.shop_lists.get(tab, [])
        # the screen keeps the list order, sold-out rows go to the end
        order = [it for it in listed if it.get("stock_num")] + [it for it in listed if not it.get("stock_num")]
        idx = next((i for i, it in enumerate(order) if it.get("lineup_id") == item.get("lineup_id")), None)
        name = (item.get("name") or item.get("item_name") or "?").replace("@@", "")
        point = self._shop_row(tab, idx, len(order)) if idx is not None else None
        if point is None:
            self.log(f"⚠️ {name[:60]} gak kejangkau di layar → dilewati")
            self._shop_bought.add((tab, item.get("lineup_id")))
            return
        self.log(f"🛒 Beli {name[:70]} ({item.get('price')} koin) — {why}")
        coins = s.coins
        erase = not item.get("status_id") and bool(re.search(r"eras", name.lower()))
        self.click(point)
        time.sleep(1.2)
        self._save_shot(self.browser.screenshot(), "shop_buy")      # to check the popup later
        # the erase popup is short: only its own button (a book popup's spots would hit the list behind it)
        confirms = (SHOP_ERASE_CONFIRM,) if erase else SHOP_CONFIRM
        for confirm in confirms:
            self.click(confirm)
            if self._wait_until(lambda: s.coins != coins, 3):
                break
        else:
            # popup still open → Close it, never leave it covering the shop; don't try this item again
            self.log("⚠️ Beli belum kena → tutup popup, item ini dilewati")
            self.click((confirms[0][0] - SHOP_CLOSE_DX, confirms[0][1]))
            self._shop_bought.add((tab, item.get("lineup_id")))
            time.sleep(1)
            return
        self._shop_bought.add((tab, item.get("lineup_id")))
        if erase:
            # Effect Erasure opens the book page: never click OK spots there (they could hit a book card)
            s.erase_pending = True
            page = self.current_page()
            if self._wait_until(lambda: self.current_page() != page, 5):
                return
            self._save_shot(self.browser.screenshot(), "shop_erase")
        time.sleep(1)
        lists = dict(s.shop_lists)
        for ok in SHOP_OK:
            self.click(ok)
            # the list comes again after OK; a scroll opens its unseal / ally screen instead
            if self._wait_until(lambda: s.shop_lists != lists or s.weapon_offer or s.ally_offer, 2.5):
                break
        time.sleep(1)

    def _ally_rank(self, char_id, lineup=()):
        """Lower = keep. Formation members and the ally priority list rank first; others after."""
        priority = [str(x) for x in self.settings.get("ally_priority", [])]
        if char_id in priority:
            return priority.index(char_id)
        return len(priority) + (0 if char_id in lineup else 1)

    def do_send_back(self):
        """Party full, a new ally joins: send back the dead / lowest-priority member (never the Evoker or a
        locked one), then Swap."""
        s = self.state
        deck = s.send_back["deck"]
        lineup = list((self.settings.get("lineups") or {}).get(str(s.phase())) or [])
        hp = {m["npc"]: m["hp"] for m in s.party if not m["is_pc"]}
        cands = []
        for key, member in deck.items():
            if not isinstance(member, dict) or member.get("is_fix_evoker_npc") or member.get("is_position_locked"):
                continue
            char = str((member.get("master") or {}).get("id") or "")
            uid = (member.get("param") or {}).get("id")
            dead = hp.get(uid, 1) <= 0
            cands.append((not dead, -self._ally_rank(char, lineup), -int(key), int(key), char))
        if not cands:
            self.log("⏸️ Gak ada karakter yang bisa dipulangin → pilih sendiri, bot nunggu")
            self._wait_change(30)
            return
        cands.sort()
        _, _, _, slot, char = cands[0]
        self.log(f"🔁 Party penuh → pulangin {self.name_of(char) or char} (slot {slot}), "
                 f"masuk {self.name_of(s.send_back['join'].split('_')[0]) or 'ally baru'}")
        shot = self.browser.screenshot()
        self._save_shot(shot, "sendback")         # layout check for later
        version = s.version
        self.click(SEND_BACK_SLOTS[slot - 1])
        time.sleep(0.8)
        self.click(SEND_BACK_SWAP)
        if not self._wait_change(RESPONSE_TIMEOUT, since=version):
            self._send_back_misses = getattr(self, "_send_back_misses", 0) + 1
            if self._send_back_misses >= 3:
                self.log("⏸️ Tombol Swap gak kena → pilih sendiri, bot nunggu")
                self._wait_change(60)
            return
        self._send_back_misses = 0

    def unseal_weapon(self):
        """'Choose One/Two to Unseal': pick unlock_count locked slots in the configured order, then Confirm."""
        s = self.state
        offer = s.weapon_offer
        mine = [int(p) for p in self.settings.get("weapon_order") or []]
        rest = [p for p in DEFAULT_WEAPON_ORDER if p not in mine]
        if not mine:
            random.shuffle(rest)               # no order picked in the GUI → random (Faldi)
        order = mine + rest                    # player's order first, then the rest
        locked = [p for p in order if offer["locked"].get(p)]                # already open slots are skipped
        picks = locked[:max(1, offer.get("count", 1))]
        if not picks:
            self.log("🔓 Gak ada senjata terkunci di urutan → konfirmasi saja")
            self.click(UNSEAL_CONFIRM)
            self._wait_change(RESPONSE_TIMEOUT)
            return
        names = ", ".join(f"slot {p} ({offer['names'].get(p, '?')})" for p in picks)
        self.log(f"🔓 Buka {len(picks)} senjata: {names}")
        version = s.version
        if not self._wait_screen(self.unseal_tpl, "layar buka senjata"):
            return
        for pos in picks:
            col = (pos - 2) % 3
            self.click((WEAPON_X[col], WEAPON_ROW_Y[pos]))
            time.sleep(0.8)
        self.click(UNSEAL_CONFIRM)
        if not self._wait_change(RESPONSE_TIMEOUT, since=version):
            # a slot may already have been ticked by an earlier try (a 2nd click un-ticks it) → reload the screen
            self.log("⚠️ Unseal belum kekirim → reload layar, coba lagi")
            self.reload()
            time.sleep(5)

    # --- battle -----------------------------------------------------------------------

    def do_battle(self):
        b = self.state.battle
        if b is not None and b.lost:
            return self.do_lost()
        if b is None or not b.foes:
            # bot started in the middle of a battle: its data was sent before → reload once to get it
            since = getattr(self, "_no_battle_since", None) or time.time()
            self._no_battle_since = since
            if b is None and time.time() - since > NO_BATTLE_DATA_RELOAD:
                self.log("🔄 Data battle belum ada (bot mulai di tengah battle) → reload")
                self._no_battle_since = None
                self.reload()
                time.sleep(4)
                return
            time.sleep(1)
            return
        self._no_battle_since = None
        alive = [(pos, f) for pos, f in b.foes.items() if f["hp"] > 0]
        if not alive:
            time.sleep(1)
            return
        pos, foe = alive[0]
        history = [h for h in b.history if h[1] == pos]
        node = self.state.nodes.get(self.state.current)
        from_event = rules.is_event_node(node)
        fixed = node is not None and node.type in rules.FIXED_LEVEL_NODE_TYPES
        from gbf_tani.solomonis.state import foe_level
        action, reason = rules.battle_action(foe["name"], foe["hp"], foe["hpmax"], history, from_event,
                                             None, fixed, b.mc_share,
                                             self.state.mc_share_for(foe_level(foe["name"])),
                                             b.turn_share, self.state.turn_share_for(foe_level(foe["name"])))
        if self.state.force_attack:
            action, reason = "attack", "aturan event: langsung ATTACK"
        elif self.state.force_full_auto and action != "full_auto":
            action, reason = "full_auto", "aturan event: wajib full auto"
        mode = self._modes.setdefault(b.raid_id, {})
        if mode.get("logged") != (action, foe["name"]):
            self.log(f"⚔️ {foe['name']} HP {foe['hp'] / foe['hpmax']:.0%} → {action} ({reason})")
            mode["logged"] = (action, foe["name"])
        if mode.get("auto_on") and action == "attack":
            # full auto was on, now one plain ATTACK turn is enough → reload stops auto, then ATTACK
            self.log("⏹️ Full auto dimatiin (reload) → lanjut ATTACK biar skill hemat")
            mode["auto_on"] = False
            self.reload()
            time.sleep(4)
            return
        if not self._battle_ready():
            return
        if action in ("attack", "auto_then_attack") or (action == "auto1_then_attack" and mode.get("auto_done")):
            version = self.state.version
            if action == "auto_then_attack":
                self.click(AUTO_TOGGLE)
                time.sleep(2)
            self.click(ATTACK)
            self._wait_change(5, since=version)
            self._after_attack(b)
        elif action == "auto1_then_attack":
            if not mode.get("auto_on"):
                self.click(AUTO_TOGGLE)
                mode["auto_on"] = True
            turn = b.turn
            end = time.time() + 40
            while time.time() < end and self.state.battle is b and b.turn == turn:
                time.sleep(0.5)
            mode["auto_done"] = True
            if self.settings.get("attack_reload", True):
                self.reload()
                time.sleep(4)
        else:  # full auto / skills → full auto; checked again every turn (may switch to plain ATTACK)
            if not mode.get("auto_on"):
                self.click(AUTO_TOGGLE)
                mode["auto_on"] = True
            turn = b.turn
            end = time.time() + 30
            while time.time() < end and self.state.battle is b and b.turn == turn and not b.lost:
                time.sleep(0.5)

    def _after_attack(self, b):
        """Turn sent. Reload on: reload as soon as the ATTACK button is gone (skips the animation).
        Reload off: let the animation play and wait for the button to come back."""
        if self.settings.get("attack_reload", True):
            end = time.time() + ATTACK_GONE_WAIT
            while time.time() < end and self._attack_visible(self.browser.screenshot()):
                time.sleep(0.3)
            time.sleep(0.5)
            self.reload()
            time.sleep(4)
            return
        # the button is still on screen for a moment after the click → let it go, then the next
        # loop's _battle_ready waits (as long as the animation takes) for it to come back
        end = time.time() + ATTACK_GONE_WAIT
        while time.time() < end and self._attack_visible(self.browser.screenshot()):
            time.sleep(0.3)
        time.sleep(1)

    def do_lost(self):
        """Whole party fell: the battle shows only "Next" → press it (the game ends the battle there)."""
        b = self.state.battle
        if not getattr(b, "lost_logged", False):
            self.log("💀 Party kalah di battle → tekan Next")
            b.lost_logged = True
        time.sleep(2)
        shot = self.browser.screenshot()
        self._save_shot(shot, "lose")
        tpl = getattr(self, "lose_next_tpl", None)
        found = self._find_template(shot, tpl, 0.8) if tpl is not None else None
        page = self.current_page()
        if found is not None:
            self.click_raw(found[0])
        else:
            self.click(LOSE_NEXT)
        end = time.time() + 10
        while time.time() < end and self.current_page() == page:
            time.sleep(0.5)
        if self.current_page() == page:
            b.lose_tries = getattr(b, "lose_tries", 0) + 1
            if b.lose_tries >= 3:
                self.log("⏸️ Tombol Next setelah kalah gak kena → tekan sendiri, bot nunggu")
                self._wait_change(60)

    def _battle_ready(self, timeout=20):
        """Wait until the ATTACK button is really on screen (not during loading / miasma animations)."""
        wait = self._battle_loaded_at + BATTLE_READY_DELAY - time.time()
        if wait > 0:
            time.sleep(wait)
        end = time.time() + timeout
        while time.time() < end:
            if self._attack_visible(self.browser.screenshot()):
                time.sleep(0.3)
                return True
            time.sleep(0.5)
        return False

    def _attack_visible(self, shot):
        best = 0.0
        for k in (0.95, 1.0, 1.05):
            f = self.scale * k
            tpl = cv2.resize(self.attack_tpl, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            _, sc, _, _ = cv2.minMaxLoc(cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED))
            best = max(best, sc)
        return best >= ATTACK_THRESHOLD

    def do_dungeon_result(self):
        """Expedition over (cleared or lost): tap through the reward screens until the game leaves the
        result page (→ Evoking Solomonis page → next expedition, if AAP is enough)."""
        n = self._result_taps = getattr(self, "_result_taps", 0) + 1
        if n == 1:
            self.log("🏁 Ekspedisi selesai → buka hasilnya")
        if n > DUNGEON_RESULT_TAPS:
            self.log("⏸️ Layar hasil ekspedisi gak kelar-kelar → selesain sendiri, bot berhenti")
            self.stopped.set()
            return
        shot = self.browser.screenshot()
        self._save_shot(shot, f"dresult{n:02d}")
        ok = self._find_template(shot, self.start_ok_tpl, 0.8) if self.start_ok_tpl is not None else None
        if ok is not None:
            self.click_raw(ok[0])
        else:
            self.click(RESULT_CHEST)
        time.sleep(2)
        if not self.current_page().startswith("arcarum3/dungeon_result"):
            self._result_taps = 0

    def do_result(self, page=""):
        if page.startswith("result/empty"):
            # lost battle: "There isn't any loot…" with only an Expedition button
            self.log("↩️ Hasil kosong (kalah) → balik ke ekspedisi")
            self.click(WIPE_EXPEDITION)
            time.sleep(3)
            return
        s = self.state
        if s.battle_at_boss and not s.boss_defeated:
            s.boss_defeated = True
            self.log("🏆 Boss pertama kalah → masuk fase 2 (formasi fase 2, Strong/Terrifying Foe boleh dilawan)")
        s.battle_at_boss = False
        self.click(RESULT_OK)
        time.sleep(1.5)
        self.click(RESULT_EXPEDITION)
        time.sleep(3)

    # --- helpers --------------------------------------------------------------------------

    def click(self, point):
        """Click a page coordinate given for the 638 px wide page."""
        self.click_raw((point[0] * self.scale, point[1] * self.scale))

    def click_raw(self, point):
        if self.stopped.is_set():
            raise Stopped()
        self.browser.click(float(point[0]), float(point[1]))

    def reload(self):
        if self.stopped.is_set():
            raise Stopped()
        self.browser.send("Page.reload", {"ignoreCache": False})

    def _wait_until(self, cond, timeout):
        end = time.time() + timeout
        while time.time() < end and not self.stopped.is_set():
            if cond():
                return True
            time.sleep(0.2)
        return cond()

    def _wait_change(self, timeout, since=None):
        start = self.state.version if since is None else since
        end = time.time() + timeout
        while time.time() < end:
            if self.state.version != start:
                return True
            time.sleep(0.2)
        return False


def _load_char_names():
    """Character id → name from the gbf.wiki dump (tools/wiki_scrape.py). Empty when not scraped."""
    import json
    for path in CHAR_FILES:
        try:
            with open(path, encoding="utf-8") as f:
                return {str(c.get("id")): c.get("name") for c in json.load(f) if c.get("id") and c.get("name")}
        except (OSError, ValueError):
            continue
    return {}
