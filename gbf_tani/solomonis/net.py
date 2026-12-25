"""Read the game's server responses (JSON) from the browser, passively.

Uses only the CDP Network domain on its own DevTools connection:
- no JavaScript in the game page (no Runtime.evaluate / Runtime.enable),
- no request is sent to the game server, changed or blocked.
"""
import base64
import glob
import itertools
import json
import os
import threading
import time
import urllib.request

import websocket

GAME_HOST = "game.granbluefantasy.jp"
KEEP_TYPES = {"XHR", "Fetch"}
RECONNECT_WAIT = 3


class NetWatcher:
    """Yields (path, request_json, response_json) for every XHR/fetch the game page receives."""

    def __init__(self, port=9222, record_dir=None):
        self.port = port
        self.record_dir = record_dir
        self._ids = itertools.count(1)
        self._seq = itertools.count(1)
        self._requests = {}   # requestId -> info
        self.stop = threading.Event()   # set → events() ends within ~1 s
        self._pending = {}    # CDP message id -> requestId
        if record_dir:
            os.makedirs(record_dir, exist_ok=True)

    # --- public -------------------------------------------------------------

    def events(self):
        """Endless generator; reconnects when the tab is reloaded/replaced or the browser restarts."""
        while not self.stop.is_set():
            try:
                yield from self._run_once()
            except (OSError, websocket.WebSocketException) as e:
                print(f"⚠️ Sambungan baca data putus ({e}), coba lagi {RECONNECT_WAIT} detik...")
                time.sleep(RECONNECT_WAIT)

    # --- internals ----------------------------------------------------------

    def _find_tab(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json", timeout=5) as resp:
            targets = json.load(resp)
        for t in targets:
            if t.get("type") == "page" and GAME_HOST in t.get("url", ""):
                return t
        return None

    def _send(self, ws, method, params=None):
        msg_id = next(self._ids)
        ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        return msg_id

    def _run_once(self):
        tab = self._find_tab()
        if tab is None:
            print(f"⏳ Belum ada tab {GAME_HOST} di port {self.port}...")
            time.sleep(RECONNECT_WAIT)
            return
        # timeout 1 s: lets Ctrl+C through on Windows
        ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=1, suppress_origin=True)
        self._send(ws, "Network.enable", {"maxTotalBufferSize": 100_000_000, "maxResourceBufferSize": 20_000_000})
        print(f"📡 Membaca data game di port {self.port}")
        try:
            while not self.stop.is_set():
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                item = self._handle(ws, json.loads(raw))
                if item is not None:
                    yield item
        finally:
            ws.close()

    def _handle(self, ws, msg):
        method = msg.get("method")
        params = msg.get("params", {})
        if method == "Network.requestWillBeSent":
            req = params["request"]
            url = req.get("url", "")
            if GAME_HOST in url:
                path = url.split(GAME_HOST, 1)[1].split("?", 1)[0]
                self._requests[params["requestId"]] = {"path": path, "body": req.get("postData"),
                                                       "type": params.get("type")}
        elif method == "Network.responseReceived":
            info = self._requests.get(params["requestId"])
            if info is not None:
                info["type"] = params.get("type") or info.get("type")
        elif method == "Network.loadingFinished":
            info = self._requests.get(params["requestId"])
            if info is None or info.get("type") not in KEEP_TYPES:
                self._requests.pop(params["requestId"], None)
                return None
            self._pending[self._send(ws, "Network.getResponseBody", {"requestId": params["requestId"]})] = \
                params["requestId"]
        elif method == "Network.loadingFailed":
            self._requests.pop(params["requestId"], None)
        elif "id" in msg and msg["id"] in self._pending:
            info = self._requests.pop(self._pending.pop(msg["id"]), None)
            if info is not None and "result" in msg:
                return self._decode(info, msg["result"])
        return None

    def _decode(self, info, result):
        text = result.get("body", "")
        if result.get("base64Encoded"):
            text = base64.b64decode(text).decode("utf-8", errors="replace")
        response = _json_or_text(text)
        request = _json_or_text(info.get("body")) if info.get("body") else None
        if self.record_dir:
            n = next(self._seq)
            name = f"{n:04d}_{time.strftime('%H%M%S')}_{_safe(info['path'])}.json"
            with open(os.path.join(self.record_dir, name), "w", encoding="utf-8") as f:
                json.dump({"path": info["path"], "request": request, "response": response}, f, ensure_ascii=False)
        return info["path"], request, response


def replay(folder):
    """Yields the same (path, request, response) tuples from a net_recorder folder, in order."""
    for f in sorted(glob.glob(os.path.join(folder, "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                rec = json.load(fh)
        except (OSError, ValueError):
            continue
        yield rec.get("path", ""), rec.get("request"), rec.get("response")


def _json_or_text(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def _safe(path):
    return "".join(c if c.isalnum() else "_" for c in path).strip("_")[:80] or "root"
