# gbf_tani/cdp.py
"""
Kendalikan browser berbasis Chromium (Chrome, Iron, Edge, Brave, ...) lewat DevTools Protocol (CDP).

Dipakai mode background: screenshot isi halaman dan klik dikirim langsung ke tab game,
tanpa menyentuh mouse dan layar — jadi kamu tetap bisa pakai PC selama bot jalan.

Browser tiap akun harus dibuka dengan:
    --remote-debugging-port=<port>  --user-data-dir=<folder profil sendiri>
Port akun 1 = BASE_PORT, akun 2 = BASE_PORT + 1, dst.
"""
import base64
import itertools
import json
import random
import threading
import time
import urllib.request

import cv2
import numpy as np
import websocket

from gbf_tani.log import log

BASE_PORT = 9222
GAME_HOST = "granbluefantasy.jp"
TIMEOUT = 15  # detik — batas nunggu jawaban browser

# Jeda (detik) antara tombol mouse ditekan dan dilepas
_PRESS_MIN, _PRESS_MAX = 0.05, 0.12

# Kalau sambungan ke tab putus (tab crash / ketutup / diganti): coba pulihkan sebelum menyerah.
#   percobaan 1: sambung ulang ke tab game
#   percobaan 2: sambung ulang + reload halaman (memulihkan tab yang crash)
_RECOVER_ATTEMPTS = 3
_RECONNECT_TRIES = 10       # berapa kali nyari tab game lagi saat sambung ulang
_RECONNECT_WAIT = 3         # detik antar percobaan nyari tab
_AFTER_RELOAD_WAIT = 5      # detik nunggu halaman kebuka setelah reload


def port_for_account(index):
    """Port DevTools untuk akun ke-index (mulai 1): 9222, 9223, ..."""
    return BASE_PORT + index - 1


class CdpError(Exception):
    """Gagal ngobrol sama browser (belum dibuka, port salah, tab game ga ada, browser ga merespons)."""


class Browser:
    """Satu browser = satu akun. Dipakai oleh satu thread akun saja."""

    def __init__(self, port, bookmark_url):
        self.port = port
        self.bookmark_url = bookmark_url
        self._ws = None
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._dpr = 1.0  # devicePixelRatio: pixel screenshot / pixel CSS

    # --- koneksi ------------------------------------------------------------

    def connect(self):
        """Sambung ke tab game. Return info tab (title, url). Raise CdpError kalau gagal."""
        tab = self._attach()
        self._read_dpr()
        return tab

    def _attach(self):
        """Cari tab game dan buka sambungan DevTools ke tab itu."""
        tab = self._find_game_tab()
        try:
            self._ws = websocket.create_connection(
                tab["webSocketDebuggerUrl"], timeout=TIMEOUT, suppress_origin=True
            )
        except (OSError, websocket.WebSocketException) as e:
            raise CdpError(f"ga bisa nyambung ke tab game di port {self.port}: {e}") from e
        return tab

    def _read_dpr(self):
        """devicePixelRatio tanpa menjalankan JS di halaman game:
        lebar viewport dalam pixel layar dibagi lebar viewport dalam pixel CSS."""
        metrics = self._send_raw("Page.getLayoutMetrics")
        device = metrics.get("layoutViewport", {}).get("clientWidth")
        css = metrics.get("cssLayoutViewport", {}).get("clientWidth")
        self._dpr = float(device) / float(css) if device and css else 1.0

    def _find_game_tab(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json", timeout=5) as resp:
                targets = json.load(resp)
        except OSError as e:
            raise CdpError(
                f"ga ada browser di port {self.port}. Buka browser akun ini pakai shortcut "
                f"yang ada --remote-debugging-port={self.port}"
            ) from e

        tabs = [t for t in targets if t.get("type") == "page" and GAME_HOST in t.get("url", "")]
        if not tabs:
            raise CdpError(f"browser di port {self.port} jalan, tapi ga ada tab {GAME_HOST} yang kebuka")
        return tabs[0]

    def close(self):
        if self._ws is not None:
            self._ws.close()
            self._ws = None

    # --- perintah dasar -----------------------------------------------------

    def send(self, method, params=None):
        """
        Kirim satu perintah CDP dan tunggu jawabannya.
        Kalau sambungan ke tab bermasalah, coba pulihkan dulu (sambung ulang, lalu reload);
        baru menyerah (CdpError) kalau tetap gagal.
        """
        for attempt in range(1, _RECOVER_ATTEMPTS + 1):
            try:
                return self._send_raw(method, params)
            except CdpError as e:
                if attempt == _RECOVER_ATTEMPTS:
                    raise
                log(f"⚠️ Sambungan ke browser port {self.port} bermasalah ({e}) "
                    f"→ coba pulihkan ({attempt}/{_RECOVER_ATTEMPTS - 1})...")
                self._recover(reload_page=attempt >= 2)

    def _recover(self, reload_page):
        """Sambung ulang ke tab game (nyari ulang tabnya); kalau reload_page, reload halamannya juga."""
        self.close()
        last_error = None
        for _ in range(_RECONNECT_TRIES):
            time.sleep(_RECONNECT_WAIT)
            try:
                self._attach()
                break
            except CdpError as e:
                last_error = e
        else:
            raise CdpError(f"gagal nyambung ulang ke browser di port {self.port}: {last_error}")

        if not reload_page:
            try:
                self._read_dpr()
            except CdpError:
                reload_page = True  # tab nyambung tapi ga merespons (misalnya crash) → buka ulang halaman

        if reload_page:
            log(f"🔄 Reload halaman game di browser port {self.port}...")
            self._send_raw("Page.reload", {"ignoreCache": False})
            time.sleep(_AFTER_RELOAD_WAIT)
            self._read_dpr()
        log(f"✅ Tersambung lagi ke browser port {self.port}")

    def _send_raw(self, method, params=None):
        """Kirim satu perintah CDP tanpa pemulihan."""
        if self._ws is None:
            raise CdpError(f"belum tersambung ke browser di port {self.port}")
        with self._lock:
            msg_id = next(self._ids)
            try:
                self._ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
                while True:
                    msg = json.loads(self._ws.recv())
                    if msg.get("id") == msg_id:
                        break
            except websocket.WebSocketTimeoutException as e:
                raise CdpError(
                    f"browser di port {self.port} ga merespons {TIMEOUT} detik "
                    f"(jendelanya di-minimize, atau tab game-nya bukan tab aktif?)"
                ) from e
            except (OSError, websocket.WebSocketException) as e:
                raise CdpError(f"sambungan ke browser di port {self.port} putus: {e}") from e

        if "error" in msg:
            raise CdpError(f"{method} gagal: {msg['error'].get('message')}")
        return msg.get("result", {})

    def evaluate(self, expression):
        """Jalankan JS di halaman. CUMA dipakai tools/remote_bridge.py (riset) — bot tidak memanggil ini."""
        result = self.send("Runtime.evaluate", {"expression": expression, "returnByValue": True})
        return result.get("result", {}).get("value")

    # --- yang dipakai bot ---------------------------------------------------

    def screenshot(self):
        """Screenshot isi halaman (tanpa bagian browser), numpy array BGR."""
        result = self.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        data = np.frombuffer(base64.b64decode(result["data"]), dtype=np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR)

    def click(self, x, y):
        """Klik kiri di (x, y) — pixel screenshot. Tidak menggerakkan mouse asli."""
        css_x, css_y = x / self._dpr, y / self._dpr
        base = {"x": css_x, "y": css_y}
        self.send("Input.dispatchMouseEvent", {**base, "type": "mouseMoved"})
        self.send("Input.dispatchMouseEvent",
                  {**base, "type": "mousePressed", "button": "left", "buttons": 1, "clickCount": 1})
        time.sleep(random.uniform(_PRESS_MIN, _PRESS_MAX))
        self.send("Input.dispatchMouseEvent",
                  {**base, "type": "mouseReleased", "button": "left", "buttons": 0, "clickCount": 1})

    def scroll(self, x, y, pixels):
        """Scroll halaman di (x, y) — pixel screenshot. pixels > 0 = ke bawah. Mouse asli tidak bergerak."""
        self.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x / self._dpr, "y": y / self._dpr,
                                               "deltaX": 0, "deltaY": pixels / self._dpr})

    def open_bookmark(self):
        """Pengganti klik bookmark R TANPA masukin link (tanpa Page.navigate):
        - tab sudah di halaman bookmark → reload (sama kayak F5);
        - halaman bookmark ada di riwayat tab → lompat ke situ (sama kayak tombol Back/Forward browser);
        - tidak ada di riwayat → return False; bot tidak memaksa buka link, pemain buka halamannya sendiri.
        Return True kalau berhasil pindah/reload."""
        history = self.send("Page.getNavigationHistory")
        entries = history.get("entries", [])
        current = history.get("currentIndex", -1)

        if 0 <= current < len(entries) and _same_page(entries[current].get("url", ""), self.bookmark_url):
            self.send("Page.reload", {"ignoreCache": False})
            return True

        # yang paling dekat dulu: mundur (Back) dulu, baru maju (Forward)
        candidates = list(reversed(entries[:max(current, 0)])) + entries[current + 1:]
        for entry in candidates:
            if _same_page(entry.get("url", ""), self.bookmark_url):
                self.send("Page.navigateToHistoryEntry", {"entryId": entry["id"]})
                return True
        return False


def _same_page(url_a, url_b):
    """Halaman GBF ditentukan host + bagian #hash; query (?...) dan / di ujung diabaikan."""
    def key(url):
        base, _, fragment = url.partition("#")
        host = base.split("?", 1)[0].rstrip("/").lower()
        return host, fragment.rstrip("/")
    return key(url_a) == key(url_b)
