# gbf_tani/gui/checks.py
"""
Cek setup sebelum bot dijalankan. Tiap cek return daftar (level, pesan):
  level: "ok" ✅  /  "warn" ⚠️  /  "err" ❌  /  "info" ℹ️
Tidak ada yang diklik — cuma lihat layar / tanya browser.
"""
import json
import os
import urllib.error
import urllib.request

from gbf_tani.gui.model import load_raids, path, validate

BASE_PORT = 9222
GAME_HOST = "granbluefantasy.jp"
BOOKMARK_TEMPLATE = os.path.join("assets", "button", "bookmark.png")

GUIDE_NORMAL = """NORMAL MODE (uses your mouse & screen)

1. Game: Window Size = Medium.
2. Browser: dark theme, bookmarks bar visible.
3. Bookmark named  R  → the page the bot works from:
   • Backup Requests = finder
   • quest summon page = solo
4. Game tab active, window not covered.
5. Several accounts: one window each, side by side.
6. Don't touch the mouse while it runs.
   Emergency stop: move the mouse to a screen corner."""

GUIDE_BACKGROUND = """BACKGROUND MODE (you can keep using your PC)

1. Accounts tab → pick a browser per account → Open.
   Your own shortcuts with --remote-debugging-port are used automatically.
2. First time with a bot profile: log in to GBF, set Window Size = Medium.
3. Open the account's page (Backup Requests = finder, summon page = solo).
4. Windows may be covered, but not minimized.
5. Chromium browsers only (Chrome, Edge, Brave, Iron). No Firefox."""


def check_files():
    out = []
    for name in ("data.json", "config.json"):
        if os.path.isfile(path(name)):
            out.append(("ok", f"{name} found"))
        else:
            out.append(("err", f"{name} missing in {path('')}"))
    if os.path.isdir(path("assets")):
        out.append(("ok", "assets folder found"))
    else:
        out.append(("err", "assets folder missing"))
    return out


def check_config(state):
    errors = validate(state, load_raids())
    if not errors:
        return [("ok", "Config is valid")]
    return [("err", e) for e in errors]


def check_background(state):
    out = []
    try:
        import websocket  # noqa: F401
    except ImportError:
        out.append(("err", "websocket-client not installed (pip install -r requirements.txt)"))
    for index, on in enumerate(state.enabled, start=1):
        if not on:
            continue
        port = BASE_PORT + index - 1
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as resp:
                tabs = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, OSError, ValueError):
            out.append(("err", f"Account {index}: no browser on port {port}. Click Open."))
            continue
        game = [t for t in tabs if t.get("type") == "page" and GAME_HOST in t.get("url", "")]
        if game:
            out.append(("ok", f"Account {index}: connected (port {port})"))
        else:
            out.append(("warn", f"Account {index}: browser open, but no GBF tab (port {port})"))
    return out


def check_normal(state):
    out = []
    try:
        import cv2
        import numpy as np
        import pyautogui
        from gbf_tani.windows import find_game_windows
    except Exception as e:  # noqa: BLE001 — selain Windows / library kurang
        return [("warn", f"Window check not available here: {e}")]

    windows = find_game_windows()
    want = state.account_count
    if len(windows) == want:
        out.append(("ok", f"Found {len(windows)} game windows (need {want})"))
    else:
        out.append(("err", f"Found {len(windows)} game windows, need {want}. "
                           "Game tab active, not minimized."))

    template = cv2.imread(path(BOOKMARK_TEMPLATE), cv2.IMREAD_GRAYSCALE)
    for index, win in enumerate(windows, start=1):
        left, top, width, height = win.region()
        out.append(("info", f"Account {index}: window {width}×{height} at x={left}, y={top}"))
        if template is None:
            continue
        shot = pyautogui.screenshot(region=(left, top, width, height))
        gray = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2GRAY)
        if gray.shape[0] < template.shape[0] or gray.shape[1] < template.shape[1]:
            out.append(("warn", f"Account {index}: window too small"))
            continue
        score = cv2.minMaxLoc(cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED))[1]
        if score >= 0.7:
            out.append(("ok", f"Account {index}: bookmark R visible"))
        else:
            out.append(("warn", f"Account {index}: bookmark R not visible (score {score:.2f}). "
                                "Check name, bookmarks bar and dark theme."))
    if windows:
        out.append(("info", "Game size can't be checked — make sure it's Medium"))
    return out


def run_all(state):
    results = check_files() + check_config(state)
    results += check_background(state) if state.background else check_normal(state)
    return results
