"""Passive recorder: saves the game's own server responses (XHR/fetch JSON) from the browser.

Reads through the browser's DevTools port (CDP Network domain) only:
- no JavaScript is run in the game page (no Runtime.evaluate, no Runtime.enable),
- no request is sent, changed or blocked,
- no click, no navigation.
It only copies responses the game already received while you play normally.

Usage (from the repo root, browser opened with --remote-debugging-port):
    .\\.venv\\Scripts\\python.exe tools\\net_recorder.py            # port 9222
    .\\.venv\\Scripts\\python.exe tools\\net_recorder.py --port 9223
Stop with Ctrl+C.

Output: debug/netlog/<start time>/NNNN_<HHMMSS>_<path>.json  (+ index.tsv)
Query strings are dropped from saved URLs (they carry account/session ids).
"""
import argparse
import base64
import itertools
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime

import websocket

GAME_HOST = "game.granbluefantasy.jp"
KEEP_TYPES = {"XHR", "Fetch"}
OUT_ROOT = os.path.join("debug", "netlog")
RECONNECT_WAIT = 3


def find_game_tab(port):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as resp:
        targets = json.load(resp)
    for t in targets:
        if t.get("type") == "page" and GAME_HOST in t.get("url", ""):
            return t
    return None


def safe_name(path):
    name = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_")
    return name[:80] or "root"


class Recorder:
    def __init__(self, port, out_dir):
        self.port = port
        self.out_dir = out_dir
        self.ids = itertools.count(1)
        self.seq = itertools.count(1)
        self.requests = {}   # requestId -> {path, method, body, type, status, mime}
        self.pending = {}    # CDP message id -> requestId (waiting for getResponseBody)
        self.saved = 0
        os.makedirs(out_dir, exist_ok=True)
        self.index = open(os.path.join(out_dir, "index.tsv"), "a", encoding="utf-8")

    def send(self, ws, method, params=None):
        msg_id = next(self.ids)
        ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        return msg_id

    def run_once(self):
        tab = find_game_tab(self.port)
        if tab is None:
            print(f"no {GAME_HOST} tab on port {self.port}, waiting...")
            time.sleep(RECONNECT_WAIT)
            return
        # timeout pendek: di Windows Ctrl+C tidak bisa memotong recv() yang menunggu tanpa batas
        ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=1, suppress_origin=True)
        # Keep response bodies in the browser long enough to copy them.
        self.send(ws, "Network.enable", {"maxTotalBufferSize": 100_000_000,
                                         "maxResourceBufferSize": 20_000_000})
        print(f"recording {tab.get('title', '')!r} on port {self.port} -> {self.out_dir}")
        try:
            while True:
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue  # tidak ada event 1 detik → cek lagi (memberi kesempatan Ctrl+C)
                self.handle(ws, json.loads(raw))
        finally:
            ws.close()

    def handle(self, ws, msg):
        method = msg.get("method")
        params = msg.get("params", {})
        if method == "Network.requestWillBeSent":
            req = params["request"]
            url = req.get("url", "")
            if GAME_HOST not in url:
                return
            path = url.split(GAME_HOST, 1)[1].split("?", 1)[0]
            self.requests[params["requestId"]] = {
                "path": path, "method": req.get("method"), "body": req.get("postData"),
                "type": params.get("type"),
            }
        elif method == "Network.responseReceived":
            info = self.requests.get(params["requestId"])
            if info is not None:
                info["type"] = params.get("type") or info.get("type")
                info["status"] = params["response"].get("status")
                info["mime"] = params["response"].get("mimeType")
        elif method == "Network.loadingFinished":
            info = self.requests.get(params["requestId"])
            if info is None or info.get("type") not in KEEP_TYPES:
                self.requests.pop(params["requestId"], None)
                return
            msg_id = self.send(ws, "Network.getResponseBody", {"requestId": params["requestId"]})
            self.pending[msg_id] = params["requestId"]
        elif method == "Network.loadingFailed":
            self.requests.pop(params["requestId"], None)
        elif "id" in msg and msg["id"] in self.pending:
            info = self.requests.pop(self.pending.pop(msg["id"]), None)
            if info is not None and "result" in msg:
                self.save(info, msg["result"])

    def save(self, info, result):
        text = result.get("body", "")
        if result.get("base64Encoded"):
            text = base64.b64decode(text).decode("utf-8", errors="replace")
        try:
            body = json.loads(text)
        except ValueError:
            body = text
        request_body = info.get("body")
        try:
            request_body = json.loads(request_body) if request_body else None
        except ValueError:
            pass
        n = next(self.seq)
        stamp = datetime.now().strftime("%H%M%S")
        name = f"{n:04d}_{stamp}_{safe_name(info['path'])}.json"
        record = {"path": info["path"], "method": info["method"], "status": info.get("status"),
                  "request": request_body, "response": body}
        with open(os.path.join(self.out_dir, name), "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=1)
        self.index.write(f"{n}\t{stamp}\t{info['method']}\t{info.get('status')}\t{info['path']}\n")
        self.index.flush()
        self.saved += 1
        print(f"  {n:04d} {info['method']} {info['path']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9222)
    args = ap.parse_args()
    out_dir = os.path.join(OUT_ROOT, datetime.now().strftime("%Y%m%d_%H%M%S"))
    rec = Recorder(args.port, out_dir)
    try:
        while True:
            try:
                rec.run_once()
            except (OSError, websocket.WebSocketException) as e:
                print(f"connection lost ({e}), retrying in {RECONNECT_WAIT}s...")
                time.sleep(RECONNECT_WAIT)
    except KeyboardInterrupt:
        print(f"\nstopped, {rec.saved} responses saved in {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
