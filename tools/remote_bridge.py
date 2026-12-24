# tools/remote_bridge.py
"""
Jembatan remote: jalankan perintah dari file ke tab game lewat CDP (mode background).

Dipakai buat riset (misalnya Solomonis): perintah ditulis ke debug/bridge/cmd.json,
hasilnya (screenshot + nilai JavaScript) ditulis ke debug/bridge/out_<id>.json / out_<id>.jpg.

    .\\.venv\\Scripts\\python.exe tools\\remote_bridge.py --port 9222

cmd.json:
    {"id": 3, "actions": [
        {"do": "click", "x": 120, "y": 340},
        {"do": "wait", "s": 1.5},
        {"do": "eval", "js": "location.href"},
        {"do": "eval", "js": "fetch(...).then(r => r.text())", "await": true},
        {"do": "inject", "file": "tools/sol_hook.js"},
        {"do": "scroll", "x": 200, "y": 400, "px": 300},
        {"do": "navigate", "url": "https://game.granbluefantasy.jp/#arcarum3"},
        {"do": "reload"},
        {"do": "screenshot"}
    ]}
Setiap perintah selesai → selalu ada screenshot terakhir di out_<id>.jpg.
Ctrl+C untuk berhenti.
"""
import argparse
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402

from gbf_tani.cdp import Browser, CdpError  # noqa: E402

BRIDGE_DIR = os.path.join(ROOT, "debug", "bridge")
CMD_FILE = os.path.join(BRIDGE_DIR, "cmd.json")
STATUS_FILE = os.path.join(BRIDGE_DIR, "status.json")
POLL = 0.3            # detik antar cek cmd.json
MAX_TEXT = 200_000    # batas panjang hasil eval yang ditulis
JPEG_QUALITY = 85


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9222)
    args = parser.parse_args()

    os.makedirs(BRIDGE_DIR, exist_ok=True)
    browser = Browser(args.port, "https://game.granbluefantasy.jp/")
    tab = browser.connect()
    print(f"✅ Tersambung ke port {args.port}: {tab.get('url')}")
    print(f"📂 Nunggu perintah di {CMD_FILE} (Ctrl+C untuk berhenti)")

    last_id = _read_last_id()
    last_beat = 0
    while True:
        now = time.time()
        if now - last_beat > 2:
            _write_json(STATUS_FILE, {"alive": now, "last_id": last_id, "port": args.port})
            last_beat = now
        command = _read_command()
        if command is None or command.get("id", 0) <= last_id:
            time.sleep(POLL)
            continue
        last_id = command["id"]
        print(f"▶️ Perintah {last_id}: {[a.get('do') for a in command.get('actions', [])]}")
        result = run(browser, command)
        _write_json(os.path.join(BRIDGE_DIR, f"out_{last_id}.json"), result)
        _write_json(STATUS_FILE, {"alive": time.time(), "last_id": last_id, "port": args.port})
        print(f"   ✔️ selesai ({result.get('error') or 'ok'})")


def run(browser, command):
    outputs = []
    error = None
    try:
        for action in command.get("actions", []):
            outputs.append(_do(browser, action))
    except (CdpError, KeyError, ValueError, TypeError) as e:
        error = f"{type(e).__name__}: {e}"
        traceback.print_exc()
    shot = None
    try:
        image = browser.screenshot()
        shot = f"out_{command['id']}.jpg"
        cv2.imwrite(os.path.join(BRIDGE_DIR, shot), image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        size = [int(image.shape[1]), int(image.shape[0])]
    except CdpError as e:
        error = error or f"screenshot: {e}"
        size = None
    return {"id": command["id"], "outputs": outputs, "error": error, "screenshot": shot, "size": size,
            "time": time.time()}


def _do(browser, action):
    kind = action["do"]
    if kind == "click":
        browser.click(float(action["x"]), float(action["y"]))
        time.sleep(float(action.get("after", 0.4)))
        return "clicked"
    if kind == "wait":
        time.sleep(min(float(action.get("s", 1)), 30))
        return "waited"
    if kind == "eval":
        if action.get("await"):
            result = browser.send("Runtime.evaluate", {"expression": action["js"], "returnByValue": True,
                                                       "awaitPromise": True})
            value = result.get("result", {}).get("value")
        else:
            value = browser.evaluate(action["js"])
        text = json.dumps(value, ensure_ascii=False, default=str)
        return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "...(truncated)"
    if kind == "scroll":
        browser.scroll(float(action["x"]), float(action["y"]), float(action["px"]))
        time.sleep(0.6)
        return "scrolled"
    if kind == "navigate":
        browser.send("Page.navigate", {"url": action["url"]})
        time.sleep(float(action.get("after", 3)))
        return "navigated"
    if kind == "reload":
        browser.send("Page.reload", {"ignoreCache": False})
        time.sleep(float(action.get("after", 3)))
        return "reloaded"
    if kind == "inject":
        # skrip jalan di setiap halaman baru sebelum skrip game (hook XHR tetap ada setelah reload / battle)
        path = os.path.join(ROOT, action["file"]) if "file" in action else None
        source = open(path, encoding="utf-8").read() if path else action["js"]
        browser.send("Page.addScriptToEvaluateOnNewDocument", {"source": source})
        browser.evaluate(source)
        return "injected"
    if kind == "screenshot":
        return "screenshot"
    raise ValueError(f"perintah tidak dikenal: {kind}")


def _read_command():
    try:
        with open(CMD_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None  # belum ada / masih ditulis


def _read_last_id():
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            return int(json.load(f).get("last_id", 0))
    except (OSError, ValueError, TypeError):
        return 0


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("⏹️ Bridge berhenti.")
