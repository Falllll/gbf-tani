# gbf_tani/gui/wiki_images.py
"""Square icons from gbf.wiki for the Solomonis tab (characters, weapons, summons).

Files live where tools/wiki_scrape.py --images puts them: docs/solomonis/data/wiki/images/<kind>/<id>.jpg.
An icon that isn't there yet is downloaded from gbf.wiki in the background — only the ones the tab shows,
one request per second, same User-Agent as the scraper — and shown as soon as it arrives.
Images are loaded with OpenCV and handed to Tk as PNG, so no extra library is needed.
"""
import base64
import os
import queue
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request

import cv2
import numpy as np

IMAGE_DIR = os.path.join("docs", "solomonis", "data", "wiki", "images")
FILE_REDIRECT = "https://gbf.wiki/Special:Redirect/file/"
USER_AGENT = "gbf-tani-data/1.0 (personal bot research; low rate)"
PATTERNS = {"characters": "Npc_s_{id}_01.jpg", "weapons": "Weapon_s_{id}.jpg", "summons": "Summon_s_{id}.jpg"}
DELAY = 1.0   # seconds between downloads (polite)


class WikiImages:
    def __init__(self):
        self.cache = {}                   # (kind, id, w, h) -> PhotoImage
        self.failed = set()               # (kind, id) not on the wiki
        self.waiting = {}                 # (kind, id) -> [callbacks]
        self.jobs = queue.Queue()
        self.results = queue.Queue()      # filled by the download thread, emptied on the Tk thread by pump()
        threading.Thread(target=self._download_loop, daemon=True).start()

    def path(self, kind, game_id):
        return os.path.join(IMAGE_DIR, kind, f"{game_id}.jpg")

    def is_missing(self, kind, game_id):
        """True when the wiki has no icon for it (or the id is unusable)."""
        game_id = str(game_id or "")
        return not game_id.isdigit() or (kind, game_id) in self.failed

    def get(self, kind, game_id, size, on_ready=None, on_fail=None):
        """PhotoImage of the icon fitted into size=(w, h), or None (then on_ready(photo) is called later,
        or on_fail() when the wiki has no such icon)."""
        game_id = str(game_id or "")
        if not game_id.isdigit():
            return None
        key = (kind, game_id, size[0], size[1])
        if key in self.cache:
            return self.cache[key]
        path = self.path(kind, game_id)
        if os.path.exists(path):
            photo = self._load(path, size)
            if photo is not None:
                self.cache[key] = photo
            return photo
        if (kind, game_id) in self.failed:
            return None
        if on_ready is not None:
            first = (kind, game_id) not in self.waiting
            self.waiting.setdefault((kind, game_id), []).append((size, on_ready, on_fail))
            if first:
                self.jobs.put((kind, game_id))
        return None

    def _load(self, path, size):
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return None
        w, h = size
        scale = min(w / img.shape[1], h / img.shape[0])
        img = cv2.resize(img, (max(1, int(img.shape[1] * scale)), max(1, int(img.shape[0] * scale))),
                         interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".png", img)
        if not ok:
            return None
        return tk.PhotoImage(data=base64.b64encode(png.tobytes()).decode("ascii"))

    def _download_loop(self):
        while True:
            kind, game_id = self.jobs.get()
            path = self.path(kind, game_id)
            ok = os.path.exists(path)
            if not ok:
                url = FILE_REDIRECT + urllib.parse.quote(PATTERNS[kind].format(id=game_id))
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        data = resp.read()
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(data)
                    ok = True
                except (urllib.error.URLError, OSError, ValueError):
                    ok = False
                time.sleep(DELAY)
            self.results.put((kind, game_id, ok))

    def pump(self):
        """Call from the Tk thread (the tab's poll loop): hands finished downloads to their widgets."""
        while True:
            try:
                kind, game_id, ok = self.results.get_nowait()
            except queue.Empty:
                return
            self._done(kind, game_id, ok)

    def _done(self, kind, game_id, ok):
        callbacks = self.waiting.pop((kind, game_id), [])
        if not ok:
            self.failed.add((kind, game_id))
            for _size, _callback, on_fail in callbacks:
                if on_fail is not None:
                    try:
                        on_fail()
                    except tk.TclError:   # the widget was rebuilt meanwhile
                        pass
            return
        for size, callback, _on_fail in callbacks:
            photo = self.get(kind, game_id, size)
            if photo is not None:
                try:
                    callback(photo)
                except tk.TclError:   # the widget was rebuilt meanwhile
                    pass
